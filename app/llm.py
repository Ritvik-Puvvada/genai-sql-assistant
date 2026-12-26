"""The only file that talks to Gemini. Change the model here or in .env."""
import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


@lru_cache
def _model():
    from langchain_google_genai import ChatGoogleGenerativeAI
    # Short thinking keeps answers quick. The limits stop a slow call from hanging the page.
    return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
                                  thinking_level="low", timeout=30, max_retries=2)


def is_limit_error(error):
    """True if Gemini refused because the free quota or rate limit was reached."""
    return "429" in str(error) or "RESOURCE_EXHAUSTED" in str(error)


def ask_llm(prompt):
    return _model().invoke(prompt).text
