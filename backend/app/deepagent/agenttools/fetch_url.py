"""URL fetch tool — retrieves text content from a URL."""
from typing import Annotated

import httpx
from langchain.tools import tool

# Full pages routinely exceed 100KB; unbounded content both floods the
# model's context and streams a giant payload over SSE to the client.
MAX_FETCH_CHARS = 30_000


@tool
def fetch_url(
    url: Annotated[str, "The full URL to fetch content from"],
) -> str:
    """Fetch the text content from a given URL.

    Use this to retrieve the full content of a web page after finding it
    through internet_search, or when the user provides a specific URL.
    Returns the raw HTML/text content of the page, truncated to a safe size.
    """
    try:
        with httpx.Client(timeout=15.0, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            text = response.text
            if len(text) > MAX_FETCH_CHARS:
                return (
                    text[:MAX_FETCH_CHARS]
                    + f"\n\n[Truncated {len(text) - MAX_FETCH_CHARS} characters]"
                )
            return text
    except httpx.HTTPStatusError as e:
        return f"HTTP error {e.response.status_code} fetching {url}: {e}"
    except httpx.RequestError as e:
        return f"Request error fetching {url}: {e}"
    except Exception as e:
        return f"Unexpected error fetching {url}: {e}"
