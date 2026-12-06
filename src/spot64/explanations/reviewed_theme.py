"""Attach a reviewed theme to the engine evidence a player can replay."""

from collections.abc import Mapping, Sequence
from threading import Lock

import chess
import httpx
from chess_lesson_spec import Explanation, ExplanationClaim

from spot64.explanations.reviewed_groups import assessment
from spot64.explanations.reviewed_voice import voice_reviewed_idea
from spot64.explanations.voice import NarratorVoice
from spot64.explanations.weak_squares import WeakSquare, find_weak_square
from spot64.providers.engine.sf11 import engine_path
from spot64.providers.llm import LLMExplanationProvider

# Board and Review share one optional SF11 search. A busy sidecar leaves
# factual explanations available without queuing behind another player.
_assessment_slot = Lock()


async def reviewed_idea_for_line(
    fen: str,
    line: Sequence[str],
    score_cp_from_turn: int,
    environment: Mapping[str, str] | None = None,
) -> WeakSquare | None:
    binary = engine_path(environment)
    if not binary:
        return None
    board = chess.Board(fen)
    cp_white = score_cp_from_turn if board.turn else -score_cp_from_turn
    # The first release teaches one theme. Only run a second search when the
    # actual displayed line offers a concrete example to check against the fit.
    example = find_weak_square(fen, line, 25, cp_white)
    if example is None or not _assessment_slot.acquire(blocking=False):
        return None
    try:
        result = await assessment(binary, board)
    finally:
        _assessment_slot.release()
    if result.group != 25 or result.score_cp_white is None or result.score_cp_white * cp_white <= 0:
        return None
    return example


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
