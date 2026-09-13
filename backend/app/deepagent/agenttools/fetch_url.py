"""URL fetch tool — retrieves text content from a URL."""
from typing import Annotated

import httpx
from langchain.tools import tool


@tool
def fetch_url(
    url: Annotated[str, "The full URL to fetch content from"],
) -> str:
    """Fetch the text content from a given URL.

    Use this to retrieve the full content of a web page after finding it
    through internet_search, or when the user provides a specific URL.
    Returns the raw HTML/text content of the page.
    """
    try:
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.text
    except httpx.HTTPStatusError as e:
        return f"HTTP error {e.response.status_code} fetching {url}: {e}"
    except httpx.RequestError as e:
        return f"Request error fetching {url}: {e}"
    except Exception as e:
        return f"Unexpected error fetching {url}: {e}"
