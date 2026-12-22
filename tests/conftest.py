import os

# Before anything imports llm.py: load_dotenv() never overrides a set variable, so the
# LANGSMITH_TRACING=true in .env doesn't send every stub run to LangSmith.
os.environ["LANGSMITH_TRACING"] = "false"

import pytest

from tools import http_cache


@pytest.fixture(autouse=True)
def no_http_cache(monkeypatch):
    """Tests always see the live (mocked) tools, even if the eval cache is set in .env."""
    monkeypatch.delenv(http_cache.ENV_VAR, raising=False)
