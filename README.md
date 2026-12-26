# GenAI SQL Assistant

Ask a question about video publishing data in plain English. The assistant writes the SQL, checks that it is safe,
runs it and explains the result.

This is a group project. It is a smaller, focused version of the assistant inside our
[MediaFlowAI](https://github.com/wildcraft958/MediaFlowAI) dashboard, built for the Frammer AI case.

## Results

| What was checked | Result |
|---|---|
| Correct answers from Gemini 3.5 Flash-Lite | **30 of 30** questions |
| Unsafe queries blocked (delete, update, reading files and more) | **16 of 16** |
| Right KPI definition found in the top 3 | **13 of 14** questions |
| Automated tests passed | **33 of 33** |

The Gemini score comes from one run of `python -m evals.run`. We wrote the questions ourselves, for one table, so it is a
quick check and not proof that every question will work. The other checks run without Gemini.

**Questions in the evaluation set and their correct answers**

| Question | Correct answer |
|---|---|
| What is the publish rate of each workspace? | Digital News 92.17%, Entertainment 82.01%, Tech Analysis 68.01%, Lifestyle 52.02%, Sports Live 37.97% |
| Which workspace has the most videos stuck without being published? | Sports Live, with 557 videos |
| Compare the engagement rate of Youtube and Instagram. | Instagram 9.28%, Youtube 5.36% |
| Which language has better average retention? | Hindi 51.49%, English 50.82% |

The data is synthetic, so these numbers show what the assistant can answer. They are not real business findings.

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
- **Evaluation:** 30 questions with known answers measure how often the assistant is right. Three of them
  cannot be answered from the data, to check that it says so instead of guessing.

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
  --memory 1Gi --max-instances 1 \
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
