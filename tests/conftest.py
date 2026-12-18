import pytest

from tools import http_cache


@pytest.fixture(autouse=True)
def no_http_cache(monkeypatch):
    """Tests always see the live (mocked) tools, even if the eval cache is set in .env."""
    monkeypatch.delenv(http_cache.ENV_VAR, raising=False)
