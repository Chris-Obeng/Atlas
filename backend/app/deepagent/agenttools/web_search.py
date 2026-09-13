"""Web search tool using Tavily."""
from typing import Annotated, Literal

from langchain.tools import tool
from tavily import TavilyClient

from app.core.config import settings

_client = TavilyClient(api_key=settings.tavily_api_key)


@tool
def internet_search(
    query: Annotated[str, "The search query to run"],
    max_results: Annotated[int, "Maximum number of results to return"] = 5,
    topic: Annotated[
        Literal["general", "news", "finance"],
        "The topic category for the search",
    ] = "general",
    include_raw_content: Annotated[
        bool, "Whether to include raw page content in results"
    ] = False,
) -> dict:
    """Search the internet for up-to-date information using Tavily.

    Use this when you need current information that may not be in your
    training data, or when the user asks for recent news or facts.
    """
    return _client.search(
        query,
        max_results=max_results,
        include_raw_content=include_raw_content,
        topic=topic,
    )
