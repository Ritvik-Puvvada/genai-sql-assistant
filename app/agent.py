"""The assistant as a LangGraph workflow.

retrieve KPI definitions -> write SQL -> check SQL -> run SQL -> explain result
                               ^             |           |
                               +-- on error, try again (3 attempts in total)
"""
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app import llm
from app.database import MAX_ROWS, SCHEMA, run_query
from app.guardrails import check_sql
from app.retriever import retrieve

MAX_ATTEMPTS = 3
CANNOT_ANSWER = "CANNOT_ANSWER"

SQL_PROMPT = """Write one DuckDB SELECT query that answers the question.

{schema}

KPI definitions (use these formulas when they fit the question):
{definitions}

Rules:
- Use only the videos table and the columns above.
- Show percentages from 0 to 100, rounded to 2 decimals.
- Return only the SQL, with no explanation.
- If this table cannot answer the question, return only {cannot}.
{feedback}
Question: {question}"""

ANSWER_PROMPT = """Answer the question in one to three short sentences for a business user.
Use only the numbers in the result. If the result is empty, say no data was found.

Question: {question}
Result (at most {max_rows} rows): {rows}"""


class State(TypedDict, total=False):
    question: str
    definitions: list
    sql: str
    error: str | None
    attempts: int
    rows: list
    answer: str


def retrieve_node(state):
    return {"definitions": retrieve(state["question"]), "attempts": 0, "error": None}


def write_sql_node(state):
    feedback = ""
    if state["error"]:
        feedback = f"\nYour last query failed. Fix it.\nQuery: {state['sql']}\nError: {state['error']}\n"
    reply = llm.ask_llm(SQL_PROMPT.format(
        schema=SCHEMA,
        definitions="\n".join(f"- {d['name']}: {d['meaning']} SQL: {d['sql']}" for d in state["definitions"]),
        cannot=CANNOT_ANSWER, feedback=feedback, question=state["question"]))
    sql = re.sub(r"^```(?:sql)?\s*|\s*```$", "", reply.strip())
    return {"sql": sql, "attempts": state["attempts"] + 1, "error": None}


def check_sql_node(state):
    return {"error": check_sql(state["sql"])}


def run_sql_node(state):
    try:
        return {"rows": run_query(state["sql"])}
    except Exception as error:  # the message goes back to the model so it can fix the query
        return {"error": str(error)}


def explain_node(state):
    return {"answer": llm.ask_llm(ANSWER_PROMPT.format(
        question=state["question"], rows=state["rows"], max_rows=MAX_ROWS))}


def give_up_node(state):
    if state["sql"] == CANNOT_ANSWER:
        return {"sql": "", "error": None, "answer": "The available data cannot answer this question."}
    return {"answer": "I could not write a safe, working query for this question. Please rephrase it."}


def after_write(state):
    return "give_up" if state["sql"] == CANNOT_ANSWER else "check_sql"


def next_step(success):
    def choose(state):
        if not state["error"]:
            return success
        return "write_sql" if state["attempts"] < MAX_ATTEMPTS else "give_up"
    return choose


def build_agent():
    graph = StateGraph(State)
    for name, node in [("retrieve", retrieve_node), ("write_sql", write_sql_node),
                       ("check_sql", check_sql_node), ("run_sql", run_sql_node),
                       ("explain", explain_node), ("give_up", give_up_node)]:
        graph.add_node(name, node)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "write_sql")
    graph.add_conditional_edges("write_sql", after_write, ["check_sql", "give_up"])
    graph.add_conditional_edges("check_sql", next_step("run_sql"), ["run_sql", "write_sql", "give_up"])
    graph.add_conditional_edges("run_sql", next_step("explain"), ["explain", "write_sql", "give_up"])
    graph.add_edge("explain", END)
    graph.add_edge("give_up", END)
    return graph.compile()


agent = build_agent()


def ask(question):
    result = agent.invoke({"question": question})
    return {key: result.get(key) for key in ("answer", "sql", "rows", "attempts", "error")}
