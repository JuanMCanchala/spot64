import asyncio
import json
import os
import sys
from functools import partial
from pathlib import Path

import chess
import pytest

from spot64.explanations.reviewed_groups import assessment, classify, main

RECORDINGS = Path(__file__).resolve().parents[1] / "fixtures/reviewed_groups"
TERMS = (
    "Material",
    "Imbalance",
    "Pawns",
    "Knights",
    "Bishops",
    "Rooks",
    "Queens",
    "Mobility",
    "King safety",
    "Threats",
    "Passed",
    "Space",
    "Initiative",
)
WHITE = "r1bq1rk1/1p1nbpp1/p1p1pn1p/3p4/2PP3B/2N1PN2/PPQ2PPP/2R1KB1R w K - 0 10"
BLACK_ROOT = "r2q1rk1/1p1bbpp1/p3pn1p/8/Pn1P3B/2N2N2/1P2QPPP/1BR2RK1 b - - 8 17"
HISTORY = "d7c6 f1d1 f6d5 h4g3 a8c8 f3e5"
BLACK = "2rq1rk1/1p2bpp1/p1b1p2p/3nN3/Pn1P4/2N3B1/1P2QPPP/1BRR2K1 b - - 14 20"
OUTSIDE = "3q1rk1/1p3pp1/p1r1p2p/3N4/Pn1P1P1b/6B1/1P2Q1PP/1BRR2K1 b - - 0 23"


@pytest.fixture
def replay(monkeypatch):
    # Run the same subprocess dialogue on every OS with this interpreter.
    launch = partial(asyncio.create_subprocess_exec, sys.executable, str(RECORDINGS / "replay.py"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)


def test_all_zero_trace_keeps_original_assignment():
    assert classify([0.0] * 13) == 1


@pytest.mark.parametrize("live", [False, True], ids=["recorded", "live"])
@pytest.mark.parametrize(
    ("position_id", "fen", "history", "cp", "group", "factors", "pv"),
    [
        (
            3,
            WHITE,
            "",
            72,
            53,
            [-0.42, 0, -0.14, 0.12, 0.07, -0.21, 0, -0.11, 0.08, -0.08, 0, 0.13, 0],
            "c4d5 c6d5 f1d3 b7b5 e1g1 c8b7 c3e2 a8c8 c2b3 d8a5 a2a3 c8c1 f1c1 a5a4 b3a4",
        ),
        (
            12,
            BLACK_ROOT,
            HISTORY,
            -54,
            53,
            [0.16, 0, -0.46, -0.28, -0.24, 0.03, 0, 0.04, 0.76, 0.04, 0, 0.1, 0],
            "d8e8 e5c6 c8c6 a4a5 e7g5 c3d5 b4d5 c1c6 e8c6 b2b3",
        ),
        (
            17,
            OUTSIDE,
            "",
            -78,
            None,
            [
                4.240625,
                0.68,
                -0.4990625,
                -0.1096875,
                -0.17625,
                0.03,
                0,
                0.5503125,
                1.1971875,
                -1.184375,
                0,
                0.2446875,
                -0.0046875,
            ],
            "c6c1 d1c1 b4d5 g3h4 d8h4 e2f2 h4f4 f2f4 d5f4 c1c7 f4e2 g1f2 e2d4 c7b7",
        ),
    ],
)
def test_registry_assessment(request, live, position_id, fen, history, cp, group, factors, pv):
    if live:
        binary = os.environ.get("SPOT64_COACH_STOCKFISH_PATH")
        if not binary:
            pytest.skip("Set SPOT64_COACH_STOCKFISH_PATH to run the Stockfish 11 comparison")
    else:
        request.getfixturevalue("replay")
        binary = str(RECORDINGS / f"position-{position_id}.txt")
    board = chess.Board(fen)
    for move in history.split():
        board.push_uci(move)
    result = asyncio.run(assessment(binary, board))
    assert board.fen() == (BLACK if history else fen)
    assert [m.uci() for m in board.move_stack] == history.split()
    assert result.score_cp_white == cp
    assert result.group == group
    assert result.reason == (
        "assigned" if group is not None else "outside the reviewed parent group"
    )
    assert result.factors == pytest.approx(dict(zip(TERMS, factors, strict=True)))
    assert result.line == tuple(pv.split())
    for move in result.line:
        board.push_uci(move)


def test_cli_replays_history(replay, monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "reviewed_groups",
            BLACK_ROOT,
            "--moves",
            *HISTORY.split(),
            "--engine",
            str(RECORDINGS / "position-12.txt"),
        ],
    )
    main()
    result = json.loads(capsys.readouterr().out)
    assert (result["score_cp_white"], result["group"]) == (-54, 53)


@pytest.mark.parametrize(
    ("original", "changed", "reason", "cp"),
    [
        ("score cp 72", "score cp 49", "within half a pawn of equality", 49),
        ("score cp 72", "score cp -49", "within half a pawn of equality", -49),
        ("score cp 72", "score cp 0", "within half a pawn of equality", 0),
        ("score cp 72", "score cp 50", "assigned", 50),
        ("score cp 72", "score cp -50", "assigned", -50),
        ("score cp 72", "score mate 8", "forced mate", None),
        ("score cp 72", "score cp 72 lowerbound", "no complete depth-12 line", None),
        ("info depth 12 ", "info depth 11 ", "no complete depth-12 line", None),
        ("a5a4 b3a4", "a5a4 a1a8", "invalid engine line", None),
        ("a5a4 b3a4", "a5a4 0000", "invalid engine line", None),
        ("bestmove c4d5", "bestmove h4g3", "engine line disagrees with bestmove", None),
        ("   Imbalance |", "     Missing |", "incomplete factor table", 72),
        ("id name Stockfish 11", "id name Stockfish 18", "engine is not Stockfish 11", None),
    ],
)
def test_changed_engine_output(replay, tmp_path, original, changed, reason, cp):
    transcript = (RECORDINGS / "position-3.txt").read_text()
    assert original in transcript
    path = tmp_path / "changed.txt"
    path.write_text(transcript.replace(original, changed))
    result = asyncio.run(assessment(str(path), chess.Board(WHITE)))
    assert result.reason == reason
    assert result.score_cp_white == cp
    if reason == "assigned":
        assert result.group is not None
    else:
        assert result.group is None
    if reason in {"assigned", "within half a pawn of equality", "forced mate"}:
        assert len(result.factors) == 13
        assert len(result.line) == 15
    elif reason == "incomplete factor table":
        assert result.factors is None
        assert len(result.line) == 15
    else:
        assert not result.line


@pytest.mark.parametrize(
    ("board", "reason"),
    [
        (chess.Board.empty(), "invalid or unsupported position"),
        (chess.Board(chess960=True), "invalid or unsupported position"),
        (
            chess.Board("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1"),
            "Stockfish has no factor table while the king is in check",
        ),
        (chess.Board(), "Stockfish 11 unavailable"),
    ],
)
def test_unavailable_position_or_engine(tmp_path, board, reason):
    result = asyncio.run(assessment(str(tmp_path / "absent-engine"), board))
    assert (result.reason, result.group, result.factors, result.score_cp_white, result.line) == (
        reason,
        None,
        None,
        None,
        (),
    )


def test_automatic_draw_depends_on_game_history(tmp_path):
    board = chess.Board()
    for move in ["g1f3", "g8f6", "f3g1", "f6g8"] * 4:
        board.push_uci(move)
    assert not chess.Board(board.fen()).is_game_over()
    result = asyncio.run(assessment(str(tmp_path / "absent-engine"), board))
    assert result.reason == "game over"
    assert result.group is None

    board.push_uci("g2g4")
    assert not board.is_game_over()
    result = asyncio.run(assessment(str(tmp_path / "absent-engine"), board))
    assert result.reason == "game history continues after game over"
    assert result.group is None
    assert result.score_cp_white is None


@pytest.mark.parametrize(
    ("original", "changed", "reason"),
    [
        ("option name Contempt type", "option name Other type", "engine cannot set Contempt to 0"),
        ("spin default 24 min -100", "spin default 24 min 1", "engine cannot set Contempt to 0"),
        ("UCI_AnalyseMode type check", "Other type check", "engine cannot enable UCI_AnalyseMode"),
        (
            "MultiPV type spin default 1 ",
            "MultiPV type spin default 2 ",
            "engine does not default to MultiPV 1",
        ),
        (
            "> ucinewgame",
            "No such option: Contempt\n> ucinewgame",
            "engine rejected the required Stockfish 11 settings",
        ),
    ],
)
def test_cannot_apply_fit_settings(replay, tmp_path, original, changed, reason):
    transcript = (RECORDINGS / "position-12.txt").read_text()
    assert original in transcript
    path = tmp_path / "incompatible.txt"
    path.write_text(transcript.replace(original, changed))
    board = chess.Board(BLACK_ROOT)
    for move in HISTORY.split():
        board.push_uci(move)
    result = asyncio.run(assessment(str(path), board))
    assert result.reason == reason
    assert (result.score_cp_white, result.factors, result.group, result.line) == (
        None,
        None,
        None,
        (),
    )
