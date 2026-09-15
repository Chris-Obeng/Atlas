"""Model instance used by the agent — powered by Groq."""
from langchain_groq import ChatGroq

from app.core.config import settings

model = ChatGroq(
    model=settings.model_name,
    api_key=settings.groq_api_key,
    temperature=1.0,
    max_tokens=None,
    timeout=None,
    max_retries=2,
)
