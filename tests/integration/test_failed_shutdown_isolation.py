"""One failed app shutdown must not break the later tests of its worker."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from spot64.api.app import admission_controller, app

from .conftest import restore_host_registry


async def _interrupted_stop() -> None:
    raise asyncio.CancelledError


def test_the_app_starts_again_after_an_interrupted_shutdown(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    with restore_host_registry():
        with monkeypatch.context() as patch:
            # As when the event loop ends while analysis work still runs: the
            # lifespan stops here and does not clear the registry.
            patch.setattr(admission_controller, "stop", _interrupted_stop)
            with pytest.raises(BaseException):  # noqa: B017, PT011
                with TestClient(app):
                    pass
        with pytest.raises(RuntimeError, match="already initialized"):
            with TestClient(app):
                pass
    for _ in range(2):
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
