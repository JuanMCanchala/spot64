"""Record which explanation text the server accepted for each saved lesson.

Rows saved before this revision have no digest. Their replays keep the strict
text check. Downgrade refuses while any lesson has a digest, because dropping it would
remove the replay of those lessons for good (guardrail 4). Restore the
pre-migration backup instead.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261209_28"
down_revision: str | Sequence[str] | None = "20261202_27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "persistedlessonopportunity"
_COLUMN = "explanation_digest"


def _columns() -> set[str] | None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(_TABLE):
        return None
    return {column["name"] for column in inspector.get_columns(_TABLE)}


def upgrade() -> None:
    columns = _columns()
    if columns is not None and _COLUMN not in columns:
        with op.batch_alter_table(_TABLE) as batch:
            batch.add_column(sa.Column(_COLUMN, sa.String(), nullable=True))


def downgrade() -> None:
    columns = _columns()
    if columns is not None and _COLUMN in columns:
        lessons = sa.table(_TABLE, sa.column(_COLUMN, sa.String()))
        digest = op.get_bind().execute(
            sa.select(lessons.c[_COLUMN]).where(lessons.c[_COLUMN].is_not(None)).limit(1)
        )
        if digest.first() is not None:
            raise RuntimeError(
                "Cannot downgrade while saved lessons record their accepted explanation; "
                "restore the pre-migration backup instead of dropping it."
            )
        with op.batch_alter_table(_TABLE) as batch:
            batch.drop_column(_COLUMN)
