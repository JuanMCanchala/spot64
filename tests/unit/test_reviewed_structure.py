"""Real group members and look-alikes for the board-checked structure readings."""

import json
from pathlib import Path
from typing import TypedDict

import chess
import pytest

from spot64.explanations.reviewed_structure import GROUPS, find


class Example(TypedDict):
    group: int
    position_id: int
    game_family: int
    game: str
    fen: str
    cp_white: int
    pv: str
    expected: list[int | str] | None


CASES: list[Example] = json.loads(
    (Path(__file__).parents[1] / "fixtures/reviewed_structure.json").read_text()
)


def snapshots(fen: str, pv: str) -> list[chess.Board]:
    board = chess.Board(fen)
    boards = [board.copy()]
    for uci in pv.split():
        move = board.parse_uci(uci)
        assert move in board.legal_moves
        board.push(move)
        boards.append(board.copy())
    return boards


def test_fixture_covers_each_assigned_group_with_distinct_games() -> None:
    assert GROUPS == {8, 10, 12, 17, 18, 19, 22, 23, 24, 26, 29, 31, 39, 46, 47, 48, 50, 55}
    for group in GROUPS:
        families = {
            supported: {
                row["game_family"]
                for row in CASES
                if row["group"] == group and bool(row["expected"]) == supported
            }
            for supported in (True, False)
        }
        assert families[True] and families[False]
        assert families[True].isdisjoint(families[False])


@pytest.mark.parametrize("case", CASES, ids=[f"{r['group']}-{r['position_id']}" for r in CASES])
def test_archived_stockfish_line(case: Example) -> None:
    boards = snapshots(case["fen"], case["pv"])
    original = [(b.fen(), tuple(b.move_stack)) for b in boards]
    group, cp = case["group"], case["cp_white"]
    result = find(group, boards, cp)
    assert (list(result) if result else None) == case["expected"]
    if result:
        last, observation, consequence = result
        assert 1 <= last <= 12
        assert observation.endswith(".") and consequence.endswith(".")
        assert find(group, boards[: last + 1], cp) == result
        assert find(group, boards[:last], cp) != result
    assert [(b.fen(), tuple(b.move_stack)) for b in boards] == original


def test_quiet_moves_and_unassigned_group_have_no_lead() -> None:
    quiet = snapshots(chess.STARTING_FEN, "g1f3 g8f6")
    for group in GROUPS:
        assert find(group, quiet, 80) is None
    real = next(row for row in CASES if row["group"] == 47 and row["expected"])
    boards = snapshots(real["fen"], real["pv"])
    assert find(25, boards, real["cp_white"]) is None
    assert find(47, boards, 49) is None
    assert find(47, boards, -real["cp_white"]) is None


def test_same_blockade_for_either_colour_only_on_a_passed_pawn() -> None:
    fen = "7k/8/6B1/8/3p4/8/8/K7 w - - 0 1"
    white = snapshots(fen, "g6d3")
    black = snapshots(chess.Board(fen).mirror().fen(), "g3d6")
    assert find(8, white, 50) == (
        1,
        "With 1. Bd3, White’s bishop steps in front of Black’s passed pawn on d4.",
        "The pawn needs d3 to advance, and a pawn can only capture diagonally.",
    )
    assert find(8, black, -50) == (
        1,
        "With 1...Bd6, Black’s bishop steps in front of White’s passed pawn on d5.",
        "The pawn needs d6 to advance, and a pawn can only capture diagonally.",
    )
    assert find(8, white, -50) is None
    neighbour = snapshots("7k/8/6B1/8/3p4/2P5/8/K7 w - - 0 1", "g6d3")
    assert find(8, neighbour, 50) is None


def test_only_the_first_twelve_plies_are_displayed() -> None:
    boards = snapshots(
        "7k/8/6B1/8/3p4/8/8/K7 w - - 0 1",
        "a1a2 h8g8 a2a1 g8h8 " * 3 + "g6d3",
    )
    assert find(8, boards, 100) is None
    assert find(8, boards[1:], 100) is not None


def test_seventh_rank_capture_with_queens_is_not_a_rook_ending() -> None:
    case = next(r for r in CASES if r["group"] == 12 and r["expected"])
    boards = snapshots(case["fen"], case["pv"])[:6]
    assert boards[-1].queens
    assert find(12, boards, case["cp_white"]) is not None
    assert find(22, boards, case["cp_white"]) is None
