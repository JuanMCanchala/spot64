"""Attach a reviewed theme to the engine evidence a player can replay."""

from collections.abc import Mapping, Sequence
from threading import Lock

import chess
import httpx
from chess_lesson_spec import Explanation, ExplanationClaim

from spot64.explanations.group_lines import MoveIdea, idea_for_group
from spot64.explanations.reviewed_groups import Assessment, assessment
from spot64.explanations.reviewed_voice import voice_reviewed_idea
from spot64.explanations.voice import NarratorVoice
from spot64.explanations.weak_squares import WeakSquare
from spot64.providers.engine.sf11 import engine_path
from spot64.providers.llm import LLMExplanationProvider

# Board and Review share one optional SF11 search. A busy sidecar leaves
# factual explanations available without queuing behind another player.
_assessment_slot = Lock()


async def assess_reviewed_position(
    board: chess.Board,
    environment: Mapping[str, str] | None = None,
) -> Assessment | None:
    binary = engine_path(environment)
    if not binary or not _assessment_slot.acquire(blocking=False):
        return None
    try:
        return await assessment(binary, board)
    finally:
        _assessment_slot.release()


def idea_for_assessed_line(
    board: chess.Board, line: Sequence[str], score_cp_from_turn: int, result: Assessment | None
) -> MoveIdea | WeakSquare | None:
    cp_white = score_cp_from_turn if board.turn else -score_cp_from_turn
    if result is None or result.score_cp_white is None or result.score_cp_white * cp_white <= 0:
        return None
    return idea_for_group(board, line, result.group, cp_white)


async def reviewed_idea_for_line(
    fen: str,
    line: Sequence[str],
    score_cp_from_turn: int,
    environment: Mapping[str, str] | None = None,
) -> MoveIdea | WeakSquare | None:
    if not line or abs(score_cp_from_turn) < 50:
        return None
    board = chess.Board(fen)
    result = await assess_reviewed_position(board, environment)
    return idea_for_assessed_line(board, line, score_cp_from_turn, result)


async def theme_for_line(
    fen: str,
    line: Sequence[str],
    score_cp_from_turn: int,
    evidence_ref: str,
    environment: Mapping[str, str] | None = None,
    *,
    local_provider: LLMExplanationProvider | None = None,
    client: httpx.AsyncClient | None = None,
    voice: NarratorVoice | None = None,
) -> ExplanationClaim | None:
    """Check and word a standalone line for Game Review."""
    idea = await reviewed_idea_for_line(fen, line, score_cp_from_turn, environment)
    if idea is None:
        return None
    return await voice_reviewed_idea(
        idea,
        evidence_ref,
        local_provider=local_provider,
        environment=environment,
        client=client,
        voice=voice,
    )


def with_theme(explanation: Explanation, claim: ExplanationClaim | None) -> Explanation:
    if claim is None:
        return explanation
    return explanation.model_copy(
        update={
            "text": f"{claim.text}\n\n{explanation.text}",
            "claims": [claim, *explanation.claims],
        }
    )
