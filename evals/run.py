"""Measure the assistant on 30 questions: 27 with known correct SQL, and
3 that the data cannot answer, where the right reply is to say so.

The final "explain" step is skipped, because only the query result is scored.

python -m evals.run --retrieval-only   free, no API key: is the right KPI in the top 3?
python -m evals.run                    needs GOOGLE_API_KEY: is the query result correct?
"""
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

from app.agent import agent
from app.database import run_query
from app.llm import is_limit_error
from app.retriever import retrieve

CASES = json.loads(Path(__file__).with_name("questions.json").read_text())


def ask(question):
    """Run the agent, but stop before it spends a Gemini call on the explanation."""
    return agent.invoke({"question": question}, interrupt_before=["explain"])


def is_correct(case, result):
    if case["sql"] is None:
        return result["sql"] == "" and result.get("rows") is None
    return same_result(run_query(case["sql"]), result.get("rows"))


def ask_with_wait(question, tries=4):
    """Wait a minute and try again when the free Gemini limit is reached."""
    for attempt in range(tries):
        try:
            return ask(question)
        except Exception as error:
            if not is_limit_error(error) or attempt == tries - 1:
                raise
            print("Gemini limit reached, waiting 60 seconds...", flush=True)
            time.sleep(60)


def clean(value):
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value), 1)
    return str(value)


def same_result(expected, actual):
    """True if every expected row is found. Row order and extra columns are ignored."""
    if actual is None or len(expected) != len(actual):
        return False
    remaining = [[clean(v) for v in row.values()] for row in actual]
    for row in expected:
        wanted = [clean(v) for v in row.values()]
        match = next((r for r in remaining if all(v in r for v in wanted)), None)
        if match is None:
            return False
        remaining.remove(match)
    return True


def retrieval_score():
    cases = [c for c in CASES if "kpi" in c]
    hits = 0
    for case in cases:
        found = case["kpi"] in [k["name"] for k in retrieve(case["question"])]
        hits += found
        if not found:
            print("KPI not found:", case["question"])
    return hits, len(cases)


if __name__ == "__main__":
    print("Retrieval, right KPI in top 3: %d/%d" % retrieval_score())
    if "--retrieval-only" not in sys.argv:
        correct = 0
        for case in CASES:
            result = ask_with_wait(case["question"])
            ok = is_correct(case, result)
            correct += ok
            print("PASS" if ok else "FAIL", case["question"], "" if ok else f"\n     {result['sql']}", flush=True)
        print(f"Correct answers: {correct}/{len(CASES)}")
