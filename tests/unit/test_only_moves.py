"""Only-moves: the second-line search and the gap the review reads from it."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import chess
import pytest

from spot64.api.game_review import ONLY_MOVE_GAP, best_line_gap, only_move
from spot64.chess.analysis.models import EngineAnalysis
from spot64.chess.analysis.only_moves import (
    ONLY_MOVE_MULTIPV,
    search_second_lines,
    second_line_fens,
    second_line_searches,
)
from spot64.chess.analysis.review import REVIEW_NODES


def _analysis(
    *lines: dict[str, Any], multipv: int = 2, nodes: int = REVIEW_NODES
) -> EngineAnalysis:
    return EngineAnalysis(
        position_id=uuid4(),
        config={"multipv": multipv, "nodes": nodes},
        raw_result=list(lines),
    )


def test_second_line_fens_are_the_positions_before_each_unforced_move() -> None:
    # 1.e4 e5 2.Bc4 Nf6 3.d3 Bc5 4.Bg5 Bxf2+ 5.Kxf2
    moves = ["e2e4", "e7e5", "f1c4", "g8f6", "d2d3", "f8c5", "c1g5", "c5f2", "e1f2"]
    fens = second_line_fens(None, moves)
    board = chess.Board()
    expected = []
    for move in moves:
        if board.fen() not in expected:
            expected.append(board.fen())
        board.push_uci(move)
    assert fens == expected
    assert len(fens) == len(moves)
    # A position with one legal move is not searched.
    forced = "7k/8/6K1/8/8/8/8/R7 b - - 0 1"
    assert chess.Board(forced).legal_moves.count() == 1
    assert second_line_fens(forced, ["h8g8"]) == []


class _Adapter:
    def __init__(self, failing: set[str]) -> None:
        self.failing = failing
        self.calls: list[tuple[str, int | None, int]] = []

    async def analyze_position(
        self,
        fen: str,
        nodes: int | None = None,
        depth: int | None = None,
        time_ms: int | None = None,
        multipv: int = 1,
    ) -> EngineAnalysis:
        self.calls.append((fen, nodes, multipv))
        if fen in self.failing:
            raise TimeoutError
        return _analysis({"pv": ["e2e4"], "score_cp": 10}, {"pv": ["d2d4"], "score_cp": 5})


def test_second_line_search_is_multipv_2_at_the_fast_pass_budget_and_best_effort() -> None:
    adapter = _Adapter(failing={"b"})
    failures = asyncio.run(search_second_lines(adapter, ["a", "b", "c"], concurrency=2))
    assert failures == 1
    assert sorted(adapter.calls) == [(fen, REVIEW_NODES, ONLY_MOVE_MULTIPV) for fen in "abc"]


def test_second_line_searches_pick_the_earliest_multipv_2_fast_budget_row() -> None:
    position = uuid4()
    now = datetime.now(UTC)
    early = _analysis({"pv": ["e2e4"], "score_cp": 1}, {"pv": ["d2d4"], "score_cp": 0})
    late = _analysis({"pv": ["d2d4"], "score_cp": 1}, {"pv": ["e2e4"], "score_cp": 0})
    fast = _analysis({"pv": ["e2e4"], "score_cp": 1}, multipv=1)
    focused = _analysis({"pv": ["e2e4"], "score_cp": 1}, {"pv": ["d2d4"], "score_cp": 0}, nodes=1)
    for index, row in enumerate((late, early, fast, focused)):
        row.position_id = position
        row.created_at = now - timedelta(seconds=[1, 5, 9, 9][index])
    # A row read back from SQLite has a naive time; mixing them must not raise.
    late.created_at = late.created_at.replace(tzinfo=None)
    assert second_line_searches([late, fast, early, focused]) == {position: early}


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ([], None),
        ([{"pv": ["e2e4"], "score_cp": 0}], None),  # A MultiPV 1 search has no gap.
        ([{"pv": ["e2e4"]}, {"pv": ["d2d4"], "score_cp": 0}], None),  # An unscored line.
        ([{"pv": ["e2e4"], "score_mate": 2}, {"pv": ["d2d4"], "score_cp": 0}], (0.5, "e2e4")),
        ([{"pv": ["e2e4"], "score_cp": 0}, {"pv": ["d2d4"], "score_mate": -3}], (0.5, "e2e4")),
        # The engine can order equal lines either way; the gap is never negative.
        ([{"pv": ["e2e4"], "score_cp": 0}, {"pv": ["d2d4"], "score_cp": 30}], (0.0, "e2e4")),
    ],
)
def test_best_line_gap(lines: list[dict[str, Any]], expected: tuple[float, str] | None) -> None:
    gap = best_line_gap(_analysis(*lines))
    if expected is None:
        assert gap is None
    else:
        assert gap is not None
        assert gap[0] == pytest.approx(expected[0], abs=1e-3)
        assert gap[1] == expected[1]


def test_only_move_needs_the_best_move_and_a_gap_of_a_blunder() -> None:
    board = chess.Board()
    wide = _analysis({"pv": ["e2e4"], "score_mate": 3}, {"pv": ["d2d4"], "score_cp": 0})
    narrow = _analysis({"pv": ["e2e4"], "score_cp": 100}, {"pv": ["d2d4"], "score_cp": 60})
    assert ONLY_MOVE_GAP == 0.30
    assert only_move(board, "e2e4", wide) == (0.5, True)
    # Another move at a wide gap is not an only-move; the review bands it instead.
    assert only_move(board, "d2d4", wide) == (0.5, False)
    gap, found = only_move(board, "e2e4", narrow)
    assert found is False and gap is not None and 0 < gap < ONLY_MOVE_GAP


def test_only_move_is_unavailable_without_a_second_line_and_false_when_forced() -> None:
    board = chess.Board()
    assert only_move(board, "e2e4", None) == (None, None)
    assert only_move(board, "e2e4", _analysis({"pv": ["e2e4"], "score_cp": 0})) == (None, None)
    forced = chess.Board("7k/8/6K1/8/8/8/8/R7 b - - 0 1")
    assert only_move(forced, "h8g8", None) == (None, False)
