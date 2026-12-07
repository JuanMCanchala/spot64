"""Replay archived depth-12 SF11 lines. Only the optional census needs the dataset."""

import csv
import json
import os
import sqlite3
from collections import defaultdict
from pathlib import Path

import chess
import pytest

from spot64.explanations.reviewed_attack import GROUPS, find

CASES = json.loads((Path(__file__).parents[1] / "fixtures" / "reviewed_attack.json").read_text())
POSITIVES = [case for case in CASES if case["expected"]]
GROUP_IDS = {2, 6, 7, 9, 20, 32, 37, 38, 40, 44, 51, 52}


def snapshots(root, moves):
    boards = [root]
    for uci in moves:
        board = boards[-1].copy()
        board.push(board.parse_uci(uci))
        boards.append(board)
    return boards


def test_each_group_has_a_real_line_and_a_real_miss():
    assert GROUPS == GROUP_IDS
    assert {case["group"] for case in POSITIVES} == GROUP_IDS
    assert {case["group"] for case in CASES if not case["expected"]} == GROUP_IDS


@pytest.mark.parametrize("case", CASES, ids=[str(c["position"]) for c in CASES])
def test_archive_line(case):
    boards = snapshots(chess.Board(case["fen"]), case["pv"].split())
    state = [(board.fen(), list(board.move_stack)) for board in boards]
    expected = case["expected"]
    assert find(case["group"], boards, case["cp_white"]) == (tuple(expected) if expected else None)
    assert [(board.fen(), board.move_stack) for board in boards] == state


@pytest.mark.parametrize("case", POSITIVES, ids=[str(c["position"]) for c in POSITIVES])
def test_requires_the_evidence_and_the_right_side(case):
    ply = case["expected"][0]
    boards = snapshots(chess.Board(case["fen"]), case["pv"].split()[:ply])
    group, cp = case["group"], case["cp_white"]
    assert find(group, boards[:-1], cp) is None
    assert find(group, boards, -cp) is None
    assert find(group, boards, 0) is None

    # Swap the colours, including the scores, castling rights and every displayed move.
    mirror = chess.square_mirror
    moves = [
        chess.Move(mirror(m.from_square), mirror(m.to_square), m.promotion).uci()
        for m in boards[-1].move_stack
    ]
    result = find(group, snapshots(boards[0].mirror(), moves), -cp)
    assert result is not None and result[0] == ply


def test_ordinary_opening_and_other_groups():
    quiet = snapshots(chess.Board(), "g1f3 g8f6 b1c3 b8c6".split())
    for group in GROUPS:
        assert find(group, quiet, 75) is None
        assert find(group, [], 75) is None
    case = POSITIVES[0]
    assert (
        find(25, snapshots(chess.Board(case["fen"]), case["pv"].split()), case["cp_white"]) is None
    )


def test_a_pinned_rook_cannot_chase_the_queen():
    board = chess.Board("4r1k1/8/8/1q6/8/1P6/4R3/4K3 b - - 0 1")
    moves = "b5b3 e2e3 b3a4".split()
    assert find(2, snapshots(board, moves), 100) is None
    board.remove_piece_at(chess.E8)
    assert find(2, snapshots(board, moves), 100) is not None


def test_pawn_clearance_requires_the_path_to_stay_open():
    board = chess.Board("4k3/p7/2n4r/8/8/8/3P4/1NB3K1 w - - 0 1")
    assert find(44, snapshots(board, "d2d4 a7a6 c1h6".split()), 100) is not None
    blocked_again = "d2d4 c6e5 b1d2 a7a6 d2b1 a6a5 c1h6".split()
    assert find(44, snapshots(board, blocked_again), 100) is None


def test_ply_thirteen_is_outside_the_display():
    # Back up one real move before the Judd–Burn fixture. The g7 capture is now ply 13.
    case = next(c for c in POSITIVES if c["position"] == 40074)
    board = chess.Board("r1bq1rk1/ppp1nppp/1n1p4/4p1B1/4P2N/1BPP4/P1P2PPP/1R1Q1RK1 w - - 7 12")
    boards = snapshots(board, ["h4f5", *case["pv"].split()])
    assert boards[1].fen() == case["fen"]
    assert find(6, boards, case["cp_white"]) is None
    assert find(6, boards[1:], case["cp_white"]) == tuple(case["expected"])


@pytest.mark.skipif(not os.getenv("SPOT64_ATTACK_ARCHIVE"), reason="requires the original archive")
def test_archive_census():
    """SPOT64_ATTACK_ARCHIVE=<dataset root> pytest -s -k archive_census prints the counts."""
    root = Path(os.environ["SPOT64_ATTACK_ARCHIVE"])
    assignments = root / (
        "factor-clusters-v1/signed-score-patterns/half-pawn/big-cluster/"
        "four-tests/explore-56/assignments.csv"
    )
    with (root / "coach-experiment-v1/game_split.csv").open() as stream:
        families = {int(r["game_id"]): int(r["group"]) for r in csv.DictReader(stream)}
    fixtures = {case["position"]: case for case in CASES}
    hits = defaultdict(list)
    misses = defaultdict(list)
    games = defaultdict(set)
    with sqlite3.connect(f"file:{root}/registry.sqlite?mode=ro&immutable=1", uri=True) as db:
        for game, position in db.execute(
            "select game_id,before_id from notes union select game_id,after_id from notes"
        ):
            games[position].add(game)
        with assignments.open() as stream:
            for row in csv.DictReader(stream):
                group = int(row["component"])
                if group not in GROUPS:
                    continue
                position = int(row["position_id"])
                depth, cp, pv, fen = db.execute(
                    "select depth,cp_white,pv_uci,fen from engine join positions "
                    "on positions.id=engine.position_id where position_id=?",
                    (position,),
                ).fetchone()
                assert depth == 12 and fen == row["fen"] and games[position]
                position_families = {families[game] for game in games[position]}
                moves = pv.split()[:12]
                result = find(group, snapshots(chess.Board(fen), moves), cp)
                (hits if result else misses)[group].append(position_families)
                if case := fixtures.pop(position, None):
                    assert (group, cp, moves, fen, sorted(position_families)) == (
                        case["group"],
                        case["cp_white"],
                        case["pv"].split(),
                        case["fen"],
                        case["families"],
                    )
    assert not fixtures
    for group in sorted(GROUPS):
        assert hits[group] and misses[group]
        all_rows = hits[group] + misses[group]
        print(
            f"Group {group}: {len(hits[group])}/{len(all_rows)} positions, "
            f"{len(set.union(*hits[group]))}/{len(set.union(*all_rows))} game families"
        )
