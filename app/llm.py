"""The only file that talks to Gemini. Change the model here or in .env."""
import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


@lru_cache
def _model():
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-3.7-flash"), temperature=0)


def ask_llm(prompt):
    return _model().invoke(prompt).text
