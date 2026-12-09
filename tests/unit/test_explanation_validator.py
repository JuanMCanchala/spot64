from __future__ import annotations

from dataclasses import replace
from typing import Literal

import chess.variant
import pytest
from chess_lesson_spec import Diagnosis, ExplanationClaim, LessonSpec

from spot64.explanations.citations import LineCitation, supports_lesson_replay
from spot64.explanations.move_text import DisplayedLine
from spot64.explanations.validator import (
    GroundedExplanationContext,
    GroundedExplanationValidationError,
    attach_validated_explanation,
    validate_generated_explanation,
)
from spot64.learning.evidence.models import Evidence
from spot64.learning.exercises.exact_replay import generate_exact_replay_exercise
from spot64.providers.llm.contracts import (
    ExplanationRequest,
    GeneratedExplanation,
    LLMMessage,
)

_STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def test_ordered_pawn_list_matches_each_displayed_move() -> None:
    board = chess.Board("4k3/8/8/3p4/8/8/2P5/4K3 w - - 0 1")
    line = DisplayedLine.replay(board, ("c2c4", "d5d4", "e1f2"))
    assert line.supports_moves("First, c4 and d4 are the first two moves.")
    assert line.supports_moves("First, c4 and d4 are played before White plays Kf2.")
    assert line.supports_moves("First, c4 is then followed by d4.")
    assert line.supports_moves("First, c4 goes first. White plays Kf2.")
    assert not line.supports_moves("First, d4 is then followed by c4.")
    assert not line.supports_moves("First, c4 and e4 are the first two moves.")
    assert not line.supports_moves("First, d4 and c4 are the first two moves.")
    assert not line.supports_moves("First, c4 is the square Black plays before White plays Kf2.")
    assert not line.supports_moves("First, c4 is played by Black. White plays Kf2.")


@pytest.mark.parametrize("modifier,forward", [("afterwards", True), ("previously", False)])
def test_time_modifiers_follow_the_board_order(modifier: str, forward: bool) -> None:
    line = DisplayedLine.replay(chess.Board(), ("e2e4", "e7e5", "g1f3"))
    for first, side, second, increasing in [
        ("White plays e4", "Black", "e5", True),
        ("Black plays e5", "White", "e4", False),
        ("White plays e4", "White", "Nf3", True),
    ]:
        for step in (
            f"{modifier}, {side} plays {second}",
            f"{side} {modifier} plays {second}",
            f"{side} plays {second} {modifier}",
        ):
            assert line.supports_moves(f"{first}. {step}.") == (increasing == forward)


def _evidence() -> Evidence:
    return Evidence(
        evidence_id="ev_1",
        kind="engine_line",
        position_id="position_1",
        engine_analysis_id="analysis_1",
        claim="e4 is a verified candidate move",
    )


class ControlledLLMProvider:
    """Returns a predetermined LLM response for validator boundary tests."""

    def __init__(self, response: GeneratedExplanation) -> None:
        self._response = response

    async def generate(self, request: ExplanationRequest) -> GeneratedExplanation:
        return self._response


def _context(
    *,
    requested_hint_level: int = 1,
    maximum_certainty: Literal["observed", "likely", "certain"] = "observed",
) -> GroundedExplanationContext:
    return GroundedExplanationContext(
        fen=_STARTING_FEN,
        evidence=(_evidence(),),
        verified_lines={"ev_1": (("e2e4", "e7e5"),)},
        citations={"ev_1": (LineCitation(_STARTING_FEN, "analysis_1", ("e2e4", "e7e5")),)},
        requested_hint_level=requested_hint_level,
        maximum_certainty=maximum_certainty,
    )


def _request() -> ExplanationRequest:
    return ExplanationRequest(
        messages=(LLMMessage(role="user", content="Explain verified evidence."),)
    )


def _generated(
    *,
    evidence_ref: str = "ev_1",
    line: tuple[str, ...] = ("e2e4",),
    certainty: Literal["observed", "likely", "certain"] = "observed",
    disclosure_level: int = 1,
) -> GeneratedExplanation:
    return GeneratedExplanation(
        claims=(
            ExplanationClaim(
                text="The verified move develops central control.",
                evidence_ref=evidence_ref,
                line=line,
                certainty=certainty,
                disclosure_level=disclosure_level,
            ),
        ),
    )


async def _lesson() -> LessonSpec:
    return await generate_exact_replay_exercise(
        diagnosis=Diagnosis(
            primary="tactics.knight_fork",
            confidence=0.9,
            evidence_refs=["ev_1"],
        ),
        fen=_STARTING_FEN,
        lesson_id="les_validator_boundary",
        accepted_moves_san=["e4"],
    )


def test_validator_accepts_evidence_referenced_verified_claim() -> None:
    generated = GeneratedExplanation(
        claims=(
            ExplanationClaim(
                text="The verified move develops central control.",
                evidence_ref="ev_1",
                line=("e2e4",),
                certainty="observed",
                disclosure_level=1,
            ),
        ),
    )
    context = GroundedExplanationContext(
        fen=_STARTING_FEN,
        evidence=(_evidence(),),
        verified_lines={"ev_1": (("e2e4", "e7e5"),)},
        citations={"ev_1": (LineCitation(_STARTING_FEN, "analysis_1", ("e2e4", "e7e5")),)},
        requested_hint_level=1,
    )

    explanation = validate_generated_explanation(generated, context)

    assert explanation.text == "The verified move develops central control."
    assert explanation.claims[0].evidence_ref == "ev_1"


@pytest.mark.asyncio
async def test_illegal_mocked_move_is_rejected_before_lesson_attachment() -> None:
    lesson = await _lesson()
    provider = ControlledLLMProvider(_generated(line=("e2e5",)))

    with pytest.raises(GroundedExplanationValidationError, match="illegal move"):
        await attach_validated_explanation(lesson, provider, _request(), _context())

    assert lesson.explanation is None


@pytest.mark.asyncio
async def test_over_disclosing_mocked_response_is_rejected_before_lesson_attachment() -> None:
    lesson = await _lesson()
    provider = ControlledLLMProvider(_generated(disclosure_level=2))

    with pytest.raises(GroundedExplanationValidationError, match="requested hint level"):
        await attach_validated_explanation(lesson, provider, _request(), _context())

    assert lesson.explanation is None


@pytest.mark.asyncio
async def test_unsupported_certainty_is_rejected_before_lesson_attachment() -> None:
    lesson = await _lesson()
    provider = ControlledLLMProvider(_generated(certainty="certain"))

    with pytest.raises(GroundedExplanationValidationError, match="supported certainty"):
        await attach_validated_explanation(lesson, provider, _request(), _context())

    assert lesson.explanation is None


@pytest.mark.asyncio
async def test_valid_mocked_response_attaches_grounded_explanation() -> None:
    lesson = await _lesson()

    await attach_validated_explanation(
        lesson,
        ControlledLLMProvider(_generated()),
        _request(),
        _context(),
    )

    assert lesson.explanation is not None
    assert lesson.explanation.text == "The verified move develops central control."
    assert lesson.explanation.claims[0].evidence_ref == "ev_1"


@pytest.mark.asyncio
async def test_legal_but_unverified_mocked_line_is_rejected_before_lesson_attachment() -> None:
    lesson = await _lesson()
    provider = ControlledLLMProvider(_generated(line=("g1f3",)))

    with pytest.raises(GroundedExplanationValidationError, match="verified variation"):
        await attach_validated_explanation(lesson, provider, _request(), _context())

    assert lesson.explanation is None


def test_line_verified_by_different_evidence_is_rejected() -> None:
    other_evidence = Evidence(
        evidence_id="ev_2",
        kind="engine_line",
        position_id="position_1",
        engine_analysis_id="analysis_2",
        claim="Nf3 is a verified candidate move",
    )
    context = GroundedExplanationContext(
        fen=_STARTING_FEN,
        evidence=(_evidence(), other_evidence),
        verified_lines={
            "ev_1": (("e2e4", "e7e5"),),
            "ev_2": (("g1f3",),),
        },
        requested_hint_level=1,
    )

    with pytest.raises(GroundedExplanationValidationError, match="verified variation"):
        validate_generated_explanation(_generated(line=("g1f3",)), context)


def test_unknown_evidence_reference_is_rejected() -> None:
    with pytest.raises(GroundedExplanationValidationError, match="unknown evidence"):
        validate_generated_explanation(_generated(evidence_ref="ev_missing"), _context())


def test_crazyhouse_drop_replays_under_the_stored_variant() -> None:
    board = chess.variant.CrazyhouseBoard("4k3/8/8/8/8/8/8/4K3[N] w - - 0 1")
    moves = ("N@c3",)
    citation = LineCitation(board.fen(), "analysis_1", moves, variant="crazyhouse")
    context = replace(
        _context(),
        fen=board.fen(),
        variant="crazyhouse",
        verified_lines={"ev_1": (moves,)},
        citations={"ev_1": (citation,)},
    )
    assert validate_generated_explanation(_generated(line=moves), context).claims[0].line == moves
    wrong_rules = replace(context, citations={"ev_1": (replace(citation, variant="chess"),)})
    with pytest.raises(GroundedExplanationValidationError, match="position and search"):
        validate_generated_explanation(_generated(line=moves), wrong_rules)


def test_saved_draw_reports_the_outcome_of_the_displayed_moves() -> None:
    board = chess.Board("8/8/8/8/8/1Q6/2K5/k7 w - - 0 1")
    line = ("b3c4",)
    source = LineCitation(board.fen(), "analysis_1", line)
    for text, expected in (
        ("The variation finishes in a draw.", True),
        ("The final position is stalemate.", True),
        ("1/2-1/2.", True),
        ("Black wins.", False),
        ("The line ends in checkmate.", False),
    ):
        assert supports_lesson_replay((source,), board, _evidence(), line, text=text) is expected


def test_numbered_pawn_variation_checks_each_ply_and_preserves_square_prose() -> None:
    board = chess.Board()
    line = ("e2e4", "e7e5", "g1f3")
    source = LineCitation(board.fen(), "analysis_1", line)
    for text, expected in (
        ("The continuation is 1. e4 e5 2. Nf3.", True),
        ("The continuation is 1.e4 e5 2.Nf3.", True),
        ("The continuation is 1. e4 d5 2. Nf3.", False),
        ("The continuation is 1. e4 e5 2. Nc3.", False),
        ("The continuation is 1. e4 e5 9. Nf3.", False),
        ("The reply is 1... e5.", True),
        ("The reply is 1... e4.", False),
        ("White controls d5 and f5.", True),
        ("White wins space on the board.", True),
    ):
        assert supports_lesson_replay((source,), board, _evidence(), line, text=text) is expected


@pytest.mark.parametrize("white_mates", [False, True])
def test_result_object_and_winning_side_on_opposite_mating_boards(white_mates: bool) -> None:
    root = chess.Board("Q7/8/8/8/8/1qk5/8/KR6 w - - 0 1")
    board = root.mirror() if white_mates else root
    line = ("b8h8", "b6b7") if white_mates else ("b1h1", "b3b2")
    source = LineCitation(board.fen(), "analysis_1", line)
    for side in ("White", "Black"):
        for excerpt in (line[:1], line):
            wins = len(excerpt) == 2 and (side == "White") == white_mates
            for words, expected in (
                (f"{side} wins this game.", wins),
                (f"{side} has won that game.", wins),
                (f"{side} wins this hard-fought game.", wins),
                (f"{side} has already won.", wins),
                (f"{side} has already won the exchange.", True),
                (f"{side} wins a tempo.", True),
                (f"{side} wins the exchange in this game.", True),
                (f"It seems {side} wins this game easily.", False),
            ):
                assert (
                    supports_lesson_replay((source,), board, _evidence(), excerpt, text=words)
                    is expected
                )
