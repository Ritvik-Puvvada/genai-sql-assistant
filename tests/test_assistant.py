"""Gemini is replaced by scripted replies, so these tests are free and need no key."""
import duckdb
import pytest
from fastapi.testclient import TestClient

from app import database, llm
from app.agent import ask
from app.api import app
from app.guardrails import check_sql
from evals import run as evaluation
from evals.run import CASES, ask_with_wait, is_correct, retrieval_score, same_result

GOOD_SQL = "SELECT COUNT(*) AS total FROM videos"


@pytest.fixture
def script(monkeypatch):
    """Make the model return the given replies in order. Returns the prompts it received."""
    def start(*replies):
        prompts, queue = [], list(replies)

        def fake(prompt):
            prompts.append(prompt)
            return queue.pop(0)
        monkeypatch.setattr(llm, "ask_llm", fake)
        return prompts
    return start


@pytest.mark.parametrize("sql", [
    GOOD_SQL,
    "WITH t AS (SELECT workspace, COUNT(*) c FROM videos GROUP BY 1) SELECT * FROM t WHERE c > 500",
    "SELECT video_id FROM videos UNION SELECT workspace FROM videos",
    "SELECT 'please drop and delete' AS note FROM videos LIMIT 1",
])
def test_safe_sql_allowed(sql):
    assert check_sql(sql) is None


@pytest.mark.parametrize("sql", [
    "DROP TABLE videos",
    "DELETE FROM videos",
    "UPDATE videos SET likes = 0",
    "INSERT INTO videos SELECT * FROM videos",
    "SELECT 1; DROP TABLE videos",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM '/etc/passwd'",
    "SELECT * FROM videos WHERE video_id IN (SELECT content FROM read_text('/etc/passwd'))",
    "SELECT * FROM information_schema.tables",
    "COPY videos TO '/tmp/out.csv'",
    "ATTACH 'other.db'",
    "PRAGMA database_list",
    "INSTALL httpfs",
    "SET memory_limit = '10GB'",
    "not sql at all",
    "",
])
def test_unsafe_sql_blocked(sql):
    assert check_sql(sql) is not None


def test_database_itself_blocks_files():
    with pytest.raises(duckdb.Error):
        database.run_query("SELECT * FROM read_text('/etc/passwd')")
    with pytest.raises(duckdb.Error):
        database.run_query("SET enable_external_access = true")


def test_row_limit():
    assert len(database.run_query("SELECT * FROM videos")) == database.MAX_ROWS


def test_slow_query_is_stopped(monkeypatch):
    monkeypatch.setattr(database, "TIMEOUT_SECONDS", 0.3)
    with pytest.raises(duckdb.InterruptException):
        database.run_query("SELECT COUNT(*) FROM videos a, videos b, videos c WHERE a.likes + b.likes > c.likes")


def test_question_to_answer(script):
    prompts = script(f"```sql\n{GOOD_SQL}\n```", "There are 4,569 videos.")
    result = ask("How many videos are there?")
    assert result["rows"] == [{"total": 4569}] and result["attempts"] == 1
    assert result["answer"] == "There are 4,569 videos." and "4569" in prompts[1]


def test_kpi_definition_reaches_the_prompt(script):
    prompts = script(GOOD_SQL, "ok")
    ask("What is the publish rate of each workspace?")
    assert "Publish Conversion Rate" in prompts[0]


def test_agent_fixes_its_own_error(script):
    prompts = script("SELECT wrong_column FROM videos", GOOD_SQL, "Done.")
    result = ask("How many videos are there?")
    assert result["attempts"] == 2 and result["error"] is None
    assert "wrong_column" in prompts[1]


def test_unsafe_sql_never_runs(script, monkeypatch):
    monkeypatch.setattr("app.agent.run_query", lambda sql: pytest.fail("unsafe SQL was run"))
    script(*["DROP TABLE videos"] * 3)
    result = ask("Delete everything")
    assert result["attempts"] == 3 and result["rows"] is None and "rephrase" in result["answer"]


def test_question_outside_the_data(script):
    script("CANNOT_ANSWER")
    assert "cannot answer" in ask("What is the weather today?")["answer"]


def test_api(script):
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert "Ask your video data" in client.get("/").text
    script(GOOD_SQL, "There are 4,569 videos.")
    assert client.post("/ask", json={"question": "How many videos?"}).json()["rows"] == [{"total": 4569}]
    assert client.post("/ask", json={"question": ""}).status_code == 422
    script()  # the model fails
    assert client.post("/ask", json={"question": "How many videos?"}).status_code == 502


def test_limit_error_is_explained(monkeypatch):
    def limited(prompt):
        raise RuntimeError("429 RESOURCE_EXHAUSTED")
    monkeypatch.setattr(llm, "ask_llm", limited)
    response = TestClient(app).post("/ask", json={"question": "How many videos?"})
    assert response.status_code == 429 and "limit" in response.json()["detail"]


def test_evaluation_waits_when_limited(monkeypatch):
    waits, replies = [], [RuntimeError("429"), {"rows": []}]

    def flaky(question):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    monkeypatch.setattr("evals.run.ask", flaky)
    monkeypatch.setattr("evals.run.time.sleep", waits.append)
    assert ask_with_wait("How many videos?") == {"rows": []} and waits == [60]


def test_evaluation_scores_without_the_explain_step(script):
    prompts = script(GOOD_SQL)
    result = evaluation.ask("How many videos are there?")
    assert len(prompts) == 1 and is_correct({"sql": GOOD_SQL}, result)
    assert not is_correct({"sql": None}, result)
    script("CANNOT_ANSWER")
    assert is_correct({"sql": None}, evaluation.ask("Who is the prime minister?"))
    script(*["DROP TABLE videos"] * 3)
    assert not is_correct({"sql": None}, evaluation.ask("Who is the prime minister?"))


def test_evaluation_set():
    assert len(CASES) == 30
    for case in [c for c in CASES if c["sql"]]:
        assert check_sql(case["sql"]) is None
        rows = database.run_query(case["sql"])
        assert rows and same_result(rows, rows[::-1]), case["question"]
    assert not same_result([{"a": 1}], [{"a": 2}])
    hits, total = retrieval_score()
    assert hits / total >= 0.8
