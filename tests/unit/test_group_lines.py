import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import chess
import pytest

from spot64.api.review_move import Branch, ReviewComparison, explain_review_comparison
from spot64.chess.analysis.models import EngineAnalysis
from spot64.explanations import (
    reviewed_activity,
    reviewed_attack,
    reviewed_defence,
    reviewed_structure,
    reviewed_theme,
)
from spot64.explanations.board_lines import (
    build_board_lines_facts,
    resolve_board_lines_explanation,
    scored_legal_lines,
)
from spot64.explanations.group_lines import idea_for_group
from spot64.explanations.reviewed_groups import Assessment, assessment

REPORT = json.loads(
    (
        Path(__file__).parents[2] / "benchmarks/factor_calibration/group-line-coverage.json"
    ).read_text()
)["groups"]


def test_every_group_has_a_replayable_example_and_the_counts_cover_the_fit() -> None:
    routed = [
        *reviewed_activity.GROUPS,
        *reviewed_attack.GROUPS,
        *reviewed_defence.GROUPS,
        *reviewed_structure.GROUPS,
        25,
    ]
    assert sorted(routed) == list(range(56))
    assert [row["group"] for row in REPORT] == list(range(56))
    assert sum(row["positions"] for row in REPORT) == 29_885
    assert all(0 < row["matched"] <= row["positions"] for row in REPORT)


@pytest.mark.parametrize("row", REPORT, ids=lambda row: f"group-{row['group']}")
@pytest.mark.asyncio
async def test_both_screens_show_the_verified_reason_for_each_group(
    row: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = row["example"]
    fen = case["fen"]
    board = chess.Board(fen)
    line = tuple(case["pv"])
    score = case["cp_white"] if board.turn else -case["cp_white"]
    monkeypatch.setenv("SPOT64_COACH_STOCKFISH_PATH", "/recorded/sf11")
    monkeypatch.delenv("SPOT64_LLM_CONFIG", raising=False)
    monkeypatch.setattr(
        reviewed_theme,
        "assessment",
        AsyncMock(return_value=Assessment("assigned", case["cp_white"], group=row["group"])),
    )
    analysis = EngineAnalysis.from_search(board, raw_result=[{"pv": list(line), "score_cp": score}])
    facts = build_board_lines_facts(board, scored_legal_lines(board, analysis))
    resolved = await resolve_board_lines_explanation(facts)
    lead = resolved.explanation.claims[0]
    assert lead.text == case["explanation"]
    assert lead.evidence_ref == facts.lines[0].line_id
    assert lead.line == tuple(case["evidence"]) == line[: len(lead.line)]

    branch = Branch(uuid4(), line, score)
    review = await explain_review_comparison(ReviewComparison(fen, uuid4(), branch, None), None)
    assert review.played.explanation.endswith(lead.text)
    assert review.played.analysis_id == branch.analysis_id
    assert tuple(step.uci for step in review.played.moves) == lead.line
    for step in review.played.moves:
        move = board.parse_uci(step.uci)
        assert board.san(move) == step.san
        board.push(move)


def test_no_idea_for_equal_score_and_invalid_tail_never_supports_an_idea() -> None:
    case = REPORT[0]["example"]
    board = chess.Board(case["fen"])
    assert idea_for_group(board, case["pv"], 0, 49) is None
    assert idea_for_group(board, case["pv"], None, case["cp_white"]) is None
    with pytest.raises(ValueError):
        idea_for_group(board, [*case["evidence"], "0000"], 0, case["cp_white"])


@pytest.mark.asyncio
async def test_live_stockfish_classifies_and_explains_a_real_case_in_each_group() -> None:
    binary = os.environ.get("SPOT64_COACH_STOCKFISH_PATH")
    if not binary:
        pytest.skip("Set SPOT64_COACH_STOCKFISH_PATH to check all groups against Stockfish 11")
    for row in REPORT:
        case = row["example"]
        board = chess.Board(case["fen"])
        result = await assessment(binary, board)
        assert result.group == row["group"], (row["group"], case["position"], result)
        assert result.score_cp_white is not None
        idea = idea_for_group(board, result.line, result.group, result.score_cp_white)
        assert idea is not None, (row["group"], case["position"], result.line)


@pytest.mark.asyncio
async def test_played_move_can_reverse_the_advantage_while_preferred_line_keeps_its_idea(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = REPORT[1]["example"]
    board = chess.Board(case["fen"])
    preferred_moves = tuple(case["pv"])
    alternative = next(move.uci() for move in board.legal_moves if move.uci() != preferred_moves[0])
    score = case["cp_white"] if board.turn else -case["cp_white"]
    recorded = AsyncMock(return_value=Assessment("assigned", case["cp_white"], group=1))
    monkeypatch.setenv("SPOT64_COACH_STOCKFISH_PATH", "/recorded/sf11")
    monkeypatch.delenv("SPOT64_LLM_CONFIG", raising=False)
    monkeypatch.setattr(reviewed_theme, "assessment", recorded)
    comparison = ReviewComparison(
        board.fen(),
        uuid4(),
        Branch(uuid4(), (alternative,), -score),
        Branch(uuid4(), preferred_moves, score),
    )
    review = await explain_review_comparison(comparison, None)
    recorded.assert_awaited_once()
    assert review.preferred is not None
    assert review.preferred.explanation.endswith(case["explanation"])
    assert case["explanation"] not in review.played.explanation
    assert [move.uci for move in review.played.moves] == [alternative]
