import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import chess
import pytest

from spot64.api.review_move import Branch, ReviewComparison, explain_review_comparison
from spot64.chess.analysis.models import EngineAnalysis
from spot64.explanations import reviewed_tactics, reviewed_theme
from spot64.explanations.board_lines import (
    build_board_lines_facts,
    resolve_board_lines_explanation,
    scored_legal_lines,
)
from spot64.explanations.group_lines import idea_for_group
from spot64.explanations.reviewed_groups import Assessment, assessment

ROOT = Path(__file__).parents[2] / "benchmarks/factor_calibration"
CASES = json.loads((ROOT / "group-tactic-cases.json").read_text())["cases"]
BEFORE = json.loads((ROOT / "group-line-coverage.json").read_text())["groups"]
AFTER = json.loads((ROOT / "group-line-coverage-228.json").read_text())["groups"]


def _boards(fen: str, line: list[str]) -> list[chess.Board]:
    board = chess.Board(fen)
    boards = [board.copy()]
    for uci in line:
        board.push_uci(uci)
        boards.append(board.copy())
    return boards


def test_replay_keeps_every_earlier_explanation_and_only_tactic_groups_change() -> None:
    assert [g["positions"] for g in BEFORE] == [g["positions"] for g in AFTER]
    for before, after in zip(BEFORE, AFTER, strict=True):
        assert set(before["matched_position_ids"]) <= set(after["matched_position_ids"])
        if before["group"] not in reviewed_tactics.GROUPS:
            assert before == after
    assert sum(g["matched"] for g in AFTER) == 2_307
    assert sum(g["separate_family_matches"] for g in AFTER) == 336


def test_cases_come_from_several_games_and_include_a_defence_that_works() -> None:
    games = {(n["white"], n["black"], n["date"]) for c in CASES for n in c["book_notes"]}
    assert len(games) >= 4
    assert {c["outcome"] for c in CASES} == {"works", "fails"}
    for case in CASES:
        idea = idea_for_group(chess.Board(case["fen"]), case["pv"], case["group"], case["cp_white"])
        assert idea is not None
        assert idea.explanation() == case["explanation"]
        assert list(idea.line) == case["evidence"] == case["pv"][: len(case["evidence"])]


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"position-{case['position']}")
@pytest.mark.asyncio
async def test_board_and_review_show_the_tactic_with_playable_moves(
    case: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    fen = case["fen"]
    board = chess.Board(fen)
    line = tuple(case["pv"])
    score = case["cp_white"] if board.turn else -case["cp_white"]
    monkeypatch.setenv("SPOT64_COACH_STOCKFISH_PATH", "/recorded/sf11")
    monkeypatch.delenv("SPOT64_LLM_CONFIG", raising=False)
    monkeypatch.setattr(
        reviewed_theme,
        "assessment",
        AsyncMock(return_value=Assessment("assigned", case["cp_white"], group=case["group"])),
    )
    analysis = EngineAnalysis.from_search(board, raw_result=[{"pv": list(line), "score_cp": score}])
    facts = build_board_lines_facts(board, scored_legal_lines(board, analysis))
    lead = (await resolve_board_lines_explanation(facts)).explanation.claims[0]
    assert lead.text == case["explanation"]
    assert lead.line == tuple(case["evidence"])

    branch = Branch(uuid4(), line, score)
    review = await explain_review_comparison(ReviewComparison(fen, uuid4(), branch, None), None)
    assert review.played.explanation.endswith(lead.text)
    assert tuple(step.uci for step in review.played.moves) == lead.line
    for step in review.played.moves:
        move = board.parse_uci(step.uci)
        assert board.san(move) == step.san
        board.push(move)


def test_fork_names_both_targets_and_the_capture_that_follows() -> None:
    # Greco: 15...Ne2+ 16. Kh1 Nxc3 17. Nxc3
    fen = "r3kb2/ppp2r2/4b1p1/3Np3/2Pnp1q1/2Q4N/PP1P1PPP/R1B2RK1 b q - 4 15"
    boards = _boards(fen, ["d4e2", "g1h1", "e2c3", "d5c3"])
    evidence = reviewed_tactics.double_attack(boards, chess.BLACK)
    assert evidence is not None
    ply, observation, consequence = evidence
    assert ply == 4
    assert "attacks the king and the queen on c3" in observation
    assert consequence.endswith("16...Nxc3. White takes back with 17. Nxc3.")


def test_fork_is_not_a_gain_when_the_line_gives_the_material_back() -> None:
    fen = "r3kb2/ppp2r2/4b1p1/3Np3/2Pnp1q1/2Q4N/PP1P1PPP/R1B2RK1 b q - 4 15"
    kept = _boards(fen, ["d4e2", "g1h1", "e2c3", "d5c3", "e6c4"])
    assert reviewed_tactics.double_attack(kept, chess.BLACK) is not None
    # 17...Qxg2+ 18. Kxg2 hands the queen back on a displayed ply.
    returned = _boards(fen, ["d4e2", "g1h1", "e2c3", "d5c3", "g4g2", "h1g2"])
    assert reviewed_tactics.double_attack(returned, chess.BLACK) is None


def test_exchange_and_trade_are_not_failed_double_attacks() -> None:
    # 26. Qe6+ checks and attacks the queen, which simply takes back: a trade.
    fen = "r5k1/p3q1pp/1p1p1rb1/2pPp1P1/4P1QP/2PB1P2/P1P3K1/1R2R3 w - - 1 26"
    boards = _boards(fen, ["g4e6", "e7e6"])
    assert reviewed_tactics.double_attack(boards, chess.BLACK) is None


def test_loose_piece_is_not_a_recapture() -> None:
    # After 1...Nxe4 2. Bxe4 White only takes back, so no loose-piece reading.
    fen = "rnbqkb1r/pppp1ppp/5n2/4p3/2B1P3/3P4/PPP2PPP/RNBQK1NR b KQkq - 0 3"
    boards = _boards(fen, ["f6e4", "d3e4"])
    assert reviewed_tactics.loose_piece(boards, chess.WHITE) is None


def test_ordinary_explanation_stays_for_groups_without_tactics_and_for_small_scores() -> None:
    case = CASES[0]
    board = chess.Board(case["fen"])
    assert reviewed_tactics.find(17, _boards(case["fen"], case["pv"]), case["cp_white"]) is None
    assert idea_for_group(board, case["pv"], case["group"], 40) is None


@pytest.mark.asyncio
async def test_live_stockfish_assigns_each_case_to_its_group_and_keeps_the_reading() -> None:
    binary = os.environ.get("SPOT64_COACH_STOCKFISH_PATH")
    if not binary:
        pytest.skip("Set SPOT64_COACH_STOCKFISH_PATH to check the cases against Stockfish 11")
    for case in CASES:
        board = chess.Board(case["fen"])
        result = await assessment(binary, board)
        assert result.group == case["group"], (case["position"], result)
        assert result.score_cp_white is not None
        idea = idea_for_group(board, result.line, result.group, result.score_cp_white)
        assert idea is not None, (case["position"], result.line)
