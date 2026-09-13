"""Gemini model instance used by the agent."""
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings

model = ChatGoogleGenerativeAI(
    model=settings.model_name,
    google_api_key=settings.google_api_key,
    temperature=1.0,
    max_tokens=None,
    timeout=None,
    max_retries=2,
)
