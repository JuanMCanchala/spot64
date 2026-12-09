"""Read a lesson stored on a lesson opportunity row."""

from __future__ import annotations

from chess_lesson_spec import LessonSpec
from pydantic import ValidationError
from sqlmodel import Session

from spot64.chess.analysis.models import PersistedLessonOpportunity


def read_stored_lesson(
    opportunity: PersistedLessonOpportunity, session: Session, *, mark_invalid: bool = True
) -> LessonSpec | None:
    """Parse the stored lesson, or mark the row invalid and return None.

    A hand-edited or foreign row must not break every reader of the player's
    lessons; it is skipped. The caller's commit saves the "invalid" mark.
    With mark_invalid=False the row stays clean: the analysis job reads lessons
    before its engine calls, where a dirty row would autoflush and hold the
    SQLite write lock (guardrail 9). The job marks the row in its write phase.
    """
    try:
        return LessonSpec.model_validate(opportunity.lesson_spec)
    except ValidationError as error:
        if not mark_invalid:
            return None
        opportunity.verification_status = "invalid"
        opportunity.verification_error = str(error)
        session.add(opportunity)
        return None
