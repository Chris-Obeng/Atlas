"""Model instance used by the agent — OpenAI-compatible endpoint via ChatOpenAI.

`base_url` points at our OpenAI-compatible gateway (seekai.cc), and the
credential is passed explicitly as `settings.model_api_key` (env
`MODEL_API_KEY`). Passing it explicitly is required: langchain-openai would
otherwise fall back to the OpenAI SDK's own env lookup, where an unrelated
`OPENAI_API_KEY` in the process environment is used and the gateway answers
401 "Invalid token".
"""
from langchain_openai import ChatOpenAI

from app.core.config import settings

model = ChatOpenAI(
    model=settings.model_name,
    api_key=settings.model_api_key,
    base_url=settings.model_base_url,
    temperature=1.0,
    max_retries=2,
)
