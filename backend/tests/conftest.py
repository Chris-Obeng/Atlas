import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault(
    "DATABASE_URL", "postgresql://user:pass@localhost:5432/atlas"
)
os.environ.setdefault("GOOGLE_API_KEY", "test-google-key")
os.environ.setdefault("MODEL_NAME", "gemini-test")
os.environ.setdefault("TAVILY_API_KEY", "test-tavily-key")
os.environ.setdefault("E2B_API_KEY", "test-e2b-key")
