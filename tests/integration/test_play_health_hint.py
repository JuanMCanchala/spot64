"""Health meters during play count as a hint only when the learner asks."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import chess
import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient, Response
from sqlmodel import Session, select

import spot64.persistence.database as db_module
from spot64.api.app import app
from spot64.chess.analysis.models import EngineAnalysis
from spot64.chess.games.assistance import PlaySnapshot, SessionHintReveal, claim_snapshot
from spot64.chess.games.models import Game, PlaySession
from spot64.chess.opponents.protocols import MoveDecision
from spot64.chess.opponents.stockfish_opponent import StockfishOpponentProvider
from tests.integration.test_play_assistance import OWNER, _register, _request, _source, _witness


def test_a_counted_reading_is_the_first_hint_level(client: TestClient, db_session: Session) -> None:
    headers = _register(db_session)
    play, _, board = _source(db_session)
    response = client.post(
        f"/v1/play-sessions/{play.id}/health-hint",
        headers=headers,
        json={"player_id": OWNER, "fen": board.fen()},
    )
    assert response.status_code == 200
    assert response.json()["assistance_modes"] == ["hint"]
    reveal = db_session.exec(select(SessionHintReveal)).one()
    assert (reveal.highest_step, reveal.candidate_used, reveal.guard_used) == (1, False, False)


def test_a_stale_or_foreign_position_records_nothing(
    client: TestClient, db_session: Session
) -> None:
    headers = _register(db_session)
    other = _register(db_session, "health-hint-other")
    play, _, _ = _source(db_session)
    after_e4 = chess.Board()
    after_e4.push_uci("e2e4")
    stale = client.post(
        f"/v1/play-sessions/{play.id}/health-hint",
        headers=headers,
        json={"player_id": OWNER, "fen": after_e4.fen()},
    )
    foreign = client.post(
        f"/v1/play-sessions/{play.id}/health-hint",
        headers=other,
        json={"player_id": OWNER, "fen": chess.STARTING_FEN},
    )
    assert stale.status_code == 409
    assert foreign.status_code == 404
    assert db_session.exec(select(SessionHintReveal)).all() == []


def _count(client: TestClient, play: PlaySession, headers: dict[str, str]) -> Response:
    return client.post(
        f"/v1/play-sessions/{play.id}/health-hint",
        headers=headers,
        json={"player_id": OWNER, "fen": chess.STARTING_FEN},
    )


def _play_e4(
    client: TestClient, play: PlaySession, headers: dict[str, str], generation: int
) -> Response:
    return client.post(
        f"/v1/play-sessions/{play.id}/moves",
        headers=headers,
        json={"move": "e2e4", "expected_generation": generation},
    )


@pytest.mark.parametrize("mode", ["candidates", "guard"])
def test_a_counted_reading_keeps_an_open_result_playable(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """The learner turns on counting while a graded result is open, then plays it."""
    headers = _register(db_session)
    play, game, _ = _source(db_session)
    monkeypatch.setattr(
        app.state.engine_pool_manager, "analyze_hint", AsyncMock(side_effect=_witness)
    )
    monkeypatch.setattr(
        StockfishOpponentProvider, "choose_move", AsyncMock(return_value=MoveDecision("e7e5"))
    )
    graded = _request(client, play, headers, mode=mode)
    assert graded.status_code == 200, graded.text
    counted = _count(client, play, headers)
    assert counted.status_code == 200, counted.text
    assert counted.json()["assistance_modes"] == ["hint", mode]
    played = _play_e4(client, play, headers, graded.json()["generation"])
    assert played.status_code == 200, played.text
    db_session.expire_all()
    stored = db_session.get(Game, game.id)
    assert stored is not None and stored.moves == ["e2e4", "e7e5"]


def test_a_counted_reading_does_not_stop_a_running_grade(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _register(db_session)
    play, _, _ = _source(db_session)
    session_id = play.id
    counted: list[Response] = []

    async def grade(position: str | chess.Board, *args: Any, **kwargs: Any) -> EngineAnalysis:
        # The reading commits after the grade read its snapshot and before it records it.
        # It uses its own database session, as a second request does.
        if not counted:
            shared = app.dependency_overrides[db_module.get_session]
            with Session(db_module.engine) as own:
                app.dependency_overrides[db_module.get_session] = lambda: own
                try:
                    async with AsyncClient(
                        transport=ASGITransport(app=app), base_url="http://testserver"
                    ) as second:
                        counted.append(
                            await second.post(
                                f"/v1/play-sessions/{session_id}/health-hint",
                                headers=headers,
                                json={"player_id": OWNER, "fen": chess.STARTING_FEN},
                            )
                        )
                finally:
                    app.dependency_overrides[db_module.get_session] = shared
        return _witness(position)

    monkeypatch.setattr(app.state.engine_pool_manager, "analyze_hint", grade)
    graded = _request(client, play, headers)
    assert [reply.status_code for reply in counted] == [200]
    assert graded.status_code == 200, graded.text
    assert graded.json()["assistance_modes"] == ["hint", "candidates"]
    db_session.expire_all()
    reveal = db_session.exec(select(SessionHintReveal)).one()
    assert (reveal.highest_step, reveal.candidate_used) == (1, True)


def test_a_counted_reading_does_not_revive_a_result_from_before_a_game_change(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _register(db_session)
    play, game, _ = _source(db_session)
    monkeypatch.setattr(
        app.state.engine_pool_manager, "analyze_hint", AsyncMock(side_effect=_witness)
    )
    graded = _request(client, play, headers)
    assert graded.status_code == 200, graded.text
    # A takeback and replay end on the same position with a newer generation.
    db_session.expire_all()
    claim_snapshot(db_session, PlaySnapshot.capture(play, game))
    db_session.commit()
    assert _count(client, play, headers).status_code == 200
    assert _play_e4(client, play, headers, graded.json()["generation"]).status_code == 409
