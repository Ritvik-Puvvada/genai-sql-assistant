"""Measure the assistant on 15 questions with known correct SQL.

python -m evals.run --retrieval-only   free, no API key: is the right KPI in the top 3?
python -m evals.run                    needs GOOGLE_API_KEY: is the query result correct?
"""
import json
import sys
from datetime import date, datetime
from pathlib import Path

from app.agent import ask
from app.database import run_query
from app.retriever import retrieve

CASES = json.loads(Path(__file__).with_name("questions.json").read_text())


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
            result = ask(case["question"])
            ok = same_result(run_query(case["sql"]), result["rows"])
            correct += ok
            print("PASS" if ok else "FAIL", case["question"], "" if ok else f"\n     {result['sql']}")
        print(f"Correct answers: {correct}/{len(CASES)}")
