# GenAI SQL Assistant

Ask a question about video publishing data in plain English. The assistant writes the SQL, checks that it is safe,
runs it and explains the result.

This is a group project. It is a smaller, focused version of the assistant inside our
[MediaFlowAI](https://github.com/wildcraft958/MediaFlowAI) dashboard, built for the Frammer AI case.

## How it works

```
question -> find KPI definitions -> write SQL -> check SQL -> run SQL -> explain result
                                        ^            |           |
                                        +-- on error, try again (3 attempts in total)
```

- **Retrieval (RAG):** finds the KPI definitions that match the question and adds them to the prompt, so
  "publish rate" always means the same formula.
- **LangGraph:** controls the steps. If a query fails, the error goes back to Gemini so it can fix the query.
- **Guardrails:** the SQL is parsed, and only one `SELECT` on the `videos` table is allowed.
- **Database limits:** no file or internet access, at most 200 rows and 10 seconds per query.
- **Evaluation:** 15 questions with known correct SQL measure how often the assistant is right.

## Run it

Use Python 3.11. Get a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).

```bash
pip install -r requirements-dev.txt
cp .env.example .env                   # then paste your key into .env, which Git ignores
uvicorn app.api:app --port 8000        # then open http://localhost:8000
```

Tests need no key, because Gemini is replaced by scripted replies:

```bash
python -m pytest -q
```

Measure the assistant with real Gemini calls (needs the key):

```bash
python -m evals.run
```

With Docker:

```bash
docker build -t sql-assistant .
docker run -p 8080:8080 --env-file .env sql-assistant
```

Deploy to Google Cloud Run. Store the key in Secret Manager under the name `gemini-key` first:

```bash
gcloud run deploy sql-assistant --source . --port 8080 --region us-central1 \
  --set-secrets GOOGLE_API_KEY=gemini-key:latest
```

Keep the service private or set a budget alert, because every question uses your Gemini quota.

## Files

| File | Purpose |
|---|---|
| `app/agent.py` | The LangGraph workflow and prompts |
| `app/retriever.py` | Finds matching KPI definitions |
| `app/guardrails.py` | Checks the SQL |
| `app/database.py` | DuckDB and its limits |
| `app/llm.py` | The Gemini call |
| `app/api.py`, `app/index.html` | The API and a simple page |
| `evals/` | The evaluation questions and script |
| `tests/` | Tests, run on every push by GitHub Actions |

## Data

`data/videos.csv` has 4,569 rows of **synthetic** data, prepared for the case competition. It is not real client data.

## Limits

- Safe SQL can still be wrong SQL, so the page always shows the query it used.
- Retrieval uses TF-IDF, which suits a small glossary. A large one would need embeddings and a vector store.
- Each question is answered on its own. There is no chat memory.
