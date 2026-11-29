from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from spot64.api.app import app
from spot64.providers.llm.config import MAX_CONCURRENT_CALLS_ENV, LLMConfigurationError


@pytest.mark.parametrize("value", ["0", "3", "abc"])
def test_app_does_not_start_with_an_invalid_llm_call_limit(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(MAX_CONCURRENT_CALLS_ENV, value)
    with pytest.raises(LLMConfigurationError, match=MAX_CONCURRENT_CALLS_ENV):
        with TestClient(app):
            pass


@pytest.mark.parametrize("value", [None, "1", "2"])
def test_app_starts_with_a_valid_llm_call_limit(
    db_session: Session, monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv(MAX_CONCURRENT_CALLS_ENV, raising=False)
    else:
        monkeypatch.setenv(MAX_CONCURRENT_CALLS_ENV, value)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
