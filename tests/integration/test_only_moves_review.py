"""Game analysis finds only-moves, and the review serves them.

Real Stockfish through the batch pool (rule 25), read through the real app's
review endpoint. The fast pass stays at MultiPV 1, so the review's scores and
bands do not change; a game analysed without the second-line search shows its
only-moves as unavailable, never as none.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import spot64.chess.analysis.jobs as jobs
from spot64.api.models import Player, PlayerCredential, issue_player_token
from spot64.chess.analysis.models import EngineAnalysis, GameMoveReview
from spot64.chess.analysis.review import REVIEW_NODES
from spot64.chess.games.models import Game
from spot64.learning.diagnosis.detectors.registration import register_seeded_detectors
from spot64.learning.plugins.registry import PluginRegistry
from spot64.providers.stockfish.adapter import StockfishConfig
from spot64.providers.stockfish.pool import EnginePoolManager

# 1.e4 e5 2.Bc4 Nf6 3.d3 Bc5 4.Bg5 Bxf2+ 5.Kxf2: only the king takes back the
# bishop (Stockfish 18 at 10,000 nodes: the second-best move is 0.39 worse).
MOVES = ["e2e4", "e7e5", "f1c4", "g8f6", "d2d3", "f8c5", "c1g5", "c5f2", "e1f2"]


async def _analyse(db_session: Session, manager: EnginePoolManager, player: str) -> Game:
    game = Game(pgn="", moves=MOVES, owner_color="white", owner_player_id=player)
    db_session.add(game)
    db_session.commit()
    registry = PluginRegistry()
    register_seeded_detectors(registry)
    await jobs.run_analysis_for_game(game, db_session, registry, pool_manager=manager)
    return game


@pytest.mark.asyncio
async def test_review_marks_only_moves_from_a_second_line(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    token, token_hash = issue_player_token()
    db_session.add(Player(id="only-player"))
    db_session.add(PlayerCredential(player_id="only-player", token_hash=token_hash))
    db_session.commit()
    headers = {"Authorization": f"Bearer {token}"}
    manager = EnginePoolManager(StockfishConfig(), interactive_concurrency=1, batch_concurrency=2)
    try:
        game = await _analyse(db_session, manager, "only-player")
        response = client.get(f"/v1/games/{game.id}/review", headers=headers)
        assert response.status_code == 200
        moves = response.json()["moves"]
        assert [move["only_move"] for move in moves] == [False] * 8 + [True]
        assert moves[8]["best_gap"] >= 0.30
        assert all(isinstance(move["best_gap"], float) for move in moves)

        # The fast pass is unchanged: every review row reads MultiPV 1 searches,
        # and each position before a move has one MultiPV 2 search.
        rows = db_session.exec(select(GameMoveReview).where(GameMoveReview.game_id == game.id))
        for row in rows:
            for analysis_id in (row.before_analysis_id, row.after_analysis_id):
                analysis = db_session.get(EngineAnalysis, analysis_id)
                assert analysis is not None and analysis.config["multipv"] == 1
        second = [
            analysis
            for analysis in db_session.exec(select(EngineAnalysis)).all()
            if analysis.config.get("multipv") == 2 and analysis.config.get("nodes") == REVIEW_NODES
        ]
        assert len(second) == len(MOVES)
        assert all(len(analysis.raw_result) == 2 for analysis in second)

        # A game analysed before only-moves existed: no second line, so every
        # move's only-move is unavailable, never false.
        async def skipped(*args: object, **kwargs: object) -> int:
            return 0

        monkeypatch.setattr(jobs, "search_second_lines", skipped)
        old = await _analyse(db_session, manager, "only-player")
        old_moves = client.get(f"/v1/games/{old.id}/review", headers=headers).json()["moves"]
        assert [move["only_move"] for move in old_moves] == [None] * len(MOVES)
        assert [move["best_gap"] for move in old_moves] == [None] * len(MOVES)
        # Same bands and scores with or without the second line.
        keys = ("before_probability", "after_probability", "band", "loss")
        assert [{k: m[k] for k in keys} for m in old_moves] == [
            {k: m[k] for k in keys} for m in moves
        ]

        # Export, Delete Data and import carry the second-line searches (rule 3).
        game_id, second_id = game.id, second[0].id
        archive = client.post("/v1/exports", json={"player_id": "only-player"}, headers=headers)
        assert archive.status_code == 200
        deleted = client.request(
            "DELETE",
            "/v1/players/only-player/data",
            json={"dry_run": False, "confirmation": "delete-only-player"},
            headers=headers,
        )
        assert deleted.status_code == 200
        assert db_session.get(EngineAnalysis, second_id) is None
        imported = client.post("/v1/imports", json=archive.json(), headers=headers)
        assert imported.status_code == 200, imported.text
        restored = client.get(f"/v1/games/{game_id}/review", headers=headers).json()["moves"]
        assert restored == moves
    finally:
        await manager.close()
