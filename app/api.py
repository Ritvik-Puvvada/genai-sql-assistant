"""Web service. Run: uvicorn app.api:app --port 8000, then open http://localhost:8000"""
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.agent import ask
from app.llm import is_limit_error

app = FastAPI(title="GenAI SQL Assistant")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask")
def ask_question(body: Question):
    try:
        return ask(body.question)
    except Exception as error:
        logging.exception("Question failed")
        if is_limit_error(error):
            raise HTTPException(429, "The free Gemini limit is reached. Wait a minute and try again.")
        raise HTTPException(502, "Gemini did not answer. Try again, or check GOOGLE_API_KEY and the server log.")
