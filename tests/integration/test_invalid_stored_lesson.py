"""A stored lesson that fails validation is skipped and marked invalid (#215)."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import chess
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

import spot64.chess.analysis.jobs as jobs
import spot64.persistence.database as db_module
from spot64.chess.analysis.models import (
    AnalysisJob,
    EngineAnalysis,
    PersistedLessonOpportunity,
)
from spot64.chess.analysis.orchestration import FastPassResult
from spot64.chess.analysis.review import stage_game_review
from spot64.chess.games.models import Game
from spot64.chess.positions.models import Position
from spot64.learning.evidence.composer import DIAGNOSIS_RULE_VERSION
from spot64.learning.evidence.models import Evidence
from spot64.learning.scheduling.spaced_repetition import ReviewSchedule

PLAYER = "invalid-lesson-owner"
SKILL = "threat_processing.missed_capture"


def _register(client: TestClient) -> None:
    response = client.post("/v1/players", json={"id": PLAYER})
    assert response.status_code == 200
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"


def _game(session: Session) -> tuple[Game, Position]:
    game = Game(pgn="", moves=["d2d4"], owner_player_id=PLAYER, owner_color="white")
    session.add(game)
    evaluations = [EngineAnalysis(raw_result=[{"score_cp": 200}]) for _ in range(2)]
    positions: dict[str, Position] = {}
    analyses: dict[UUID, EngineAnalysis] = {}
    rows = stage_game_review(game, evaluations, positions, analyses, set())
    session.add_all(positions.values())
    session.add_all(analyses.values())
    session.add_all(rows)
    source = next(p for p in positions.values() if p.id == rows[0].source_position_id)
    return game, source


def _lesson(
    session: Session, game: Game, source: Position, edit: Callable[[dict[str, Any]], None]
) -> PersistedLessonOpportunity:
    accepted = chess.Board(source.fen).san(chess.Move.from_uci("e2e4"))
    proof = EngineAnalysis(
        position_id=source.id,
        raw_result=[{"pv": ["e2e4"], "score_cp": 200}],
        config={"nodes": 100000},
    )
    evidence = Evidence(
        evidence_id=f"proof-{uuid4()}",
        kind="missed_opportunity",
        position_id=str(source.id),
        engine_analysis_id=str(proof.id),
        claim="The capture was missed",
        payload={"diagnosis_rule_version": DIAGNOSIS_RULE_VERSION},
    )
    spec: dict[str, Any] = {
        "schema_version": "0.2.0",
        "lesson_id": "stored-lesson",
        "source": {"kind": "player_game", "fen": source.fen},
        "diagnosis": {
            "primary": SKILL,
            "confidence": 1.0,
            "evidence_refs": [evidence.evidence_id],
        },
        "objective": {"type": "find_best_move", "instruction": "Find the best move."},
        "interaction": {
            "input": "move",
            "maximum_attempts": 3,
            "accepted_moves": [{"san": accepted}],
        },
        "verification": {"status": "verified", "engine": "recorded-fixture"},
        "hints": [{"level": 1, "kind": "focus", "text": "Look at the centre."}],
        "explanation": {"text": "The pawn takes the centre."},
    }
    edit(spec)
    lesson = PersistedLessonOpportunity(
        game_id=game.id,
        player_id=PLAYER,
        source_position_id=source.id,
        verification_analysis_id=proof.id,
        verification_status="verified",
        created_at=datetime.now(UTC),
        lesson_spec=spec,
    )
    session.add_all([proof, evidence, lesson])
    session.add(
        ReviewSchedule(
            player_id=PLAYER,
            item_id=str(lesson.id),
            skill_id=SKILL,
            next_review_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
    )
    return lesson


def _unchanged(spec: dict[str, Any]) -> None:
    del spec


def _unknown_field(spec: dict[str, Any]) -> None:
    spec["hand_edited"] = True


def _hint_level_out_of_range(spec: dict[str, Any]) -> None:
    spec["hints"][0]["level"] = 0


def _missing_objective(spec: dict[str, Any]) -> None:
    del spec["objective"]


@pytest.mark.parametrize("corrupt", [_unknown_field, _hint_level_out_of_range, _missing_objective])
@pytest.mark.parametrize(
    "path",
    ["/v1/learning/session", "/v1/games/{game_id}/learning-opportunities"],
)
def test_invalid_stored_lesson_is_skipped_and_marked_invalid(
    client: TestClient,
    db_session: Session,
    path: str,
    corrupt: Callable[[dict[str, Any]], None],
) -> None:
    _register(client)
    game, source = _game(db_session)
    valid = _lesson(db_session, game, source, _unchanged)
    broken = _lesson(db_session, game, source, corrupt)
    db_session.commit()
    valid_id, broken_id = str(valid.id), broken.id

    response = client.get(path.format(game_id=game.id), params={"player_id": PLAYER})

    assert response.status_code == 200, response.text
    assert {lesson["lesson_id"] for lesson in response.json()["lessons"]} == {valid_id}
    # A fresh connection proves the request committed the mark.
    with Session(db_module.engine) as fresh:
        stored = fresh.get(PersistedLessonOpportunity, broken_id)
        assert stored is not None
        assert stored.verification_status == "invalid"
        assert stored.verification_error is not None
        assert "validation error for LessonSpec" in stored.verification_error


def test_attempt_on_verified_lesson_that_fails_validation_is_refused(
    client: TestClient, db_session: Session
) -> None:
    _register(client)
    game, source = _game(db_session)
    lesson = _lesson(db_session, game, source, _unchanged)
    db_session.commit()
    lesson_id = lesson.id
    response = client.get("/v1/learning/session", params={"player_id": PLAYER})
    assert response.status_code == 200, response.text
    session_id = response.json()["session_id"]
    # Hand-edit the row after the session served it.
    stored = db_session.get(PersistedLessonOpportunity, lesson_id)
    assert stored is not None
    stored.lesson_spec = {**stored.lesson_spec, "hand_edited": True}
    db_session.add(stored)
    db_session.commit()

    response = client.post(
        "/v1/learning/lesson-attempts",
        json={
            "session_id": session_id,
            "lesson_id": str(lesson_id),
            "source_kind": "persisted_opportunity",
            "submitted_move": "e2e4",
            "elapsed_ms": 1000,
            "hints_used": 0,
        },
    )

    assert response.status_code == 409, response.text
    with Session(db_module.engine) as fresh:
        marked = fresh.get(PersistedLessonOpportunity, lesson_id)
        assert marked is not None
        assert marked.verification_status == "invalid"


def test_analysis_job_with_invalid_stored_lesson_keeps_writes_open(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _register(client)
    game, source = _game(db_session)
    broken = _lesson(db_session, game, source, _unknown_field)
    job = AnalysisJob(game_id=game.id)
    db_session.add(job)
    db_session.commit()
    job_id, broken_id = job.id, broken.id
    database = db_module.engine.url.database
    assert database is not None
    database_path: str = database
    writes: list[str] = []
    statuses: list[int] = []

    class _WritingFastPass:
        def __init__(self, *_: object) -> None:
            pass

        async def run_fast_pass(
            self, moves: list[str], initial_fen: str | None = None
        ) -> FastPassResult:
            # A player's move commits from another connection during the engine call.
            raw = sqlite3.connect(database_path, timeout=0.5)
            try:
                raw.execute("BEGIN IMMEDIATE")
                raw.execute("ROLLBACK")
                writes.append("write ok")
            except sqlite3.OperationalError as error:
                writes.append(str(error))
            finally:
                raw.close()
            statuses.append(client.post("/v1/players", json={"id": "second-writer"}).status_code)
            return FastPassResult(
                candidates=[],
                evaluations=[EngineAnalysis(raw_result=[{"score_cp": 0}]) for _ in moves + [""]],
            )

    class _NoFocusedPass:
        def __init__(self, *_: object) -> None:
            pass

        async def run_focused_pass(self, candidates: list[object]) -> list[EngineAnalysis]:
            assert candidates == []
            return []

    monkeypatch.setattr(jobs, "FastPassOrchestrator", _WritingFastPass)
    monkeypatch.setattr(jobs, "FocusedPassOrchestrator", _NoFocusedPass)

    asyncio.run(jobs.execute_analysis_job_async(job_id))

    assert writes == ["write ok"]
    assert statuses == [200]
    with Session(db_module.engine) as fresh:
        finished = fresh.get(AnalysisJob, job_id)
        assert finished is not None
        assert finished.status == "completed", finished.error
        stored = fresh.get(PersistedLessonOpportunity, broken_id)
        assert stored is not None
        assert stored.verification_status == "invalid"
        assert stored.verification_error is not None
        assert "validation error for LessonSpec" in stored.verification_error


def test_non_object_stored_lesson_does_not_break_game_review(
    client: TestClient, db_session: Session
) -> None:
    _register(client)
    bad_game, bad_source = _game(db_session)
    clean_game, _ = _game(db_session)
    broken = _lesson(db_session, bad_game, bad_source, _unchanged)
    broken.lesson_spec = ["hand-edited"]  # type: ignore[assignment]
    db_session.commit()

    for game in (clean_game, bad_game):
        response = client.get(f"/v1/games/{game.id}/review")
        assert response.status_code == 200, response.text
