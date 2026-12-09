"""Saved lessons gain a nullable explanation digest; downgrade removes it (#230)."""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from sqlmodel import create_engine

from spot64.persistence.database import _migration_config


def _columns(engine: sa.Engine) -> set[str]:
    return {c["name"] for c in sa.inspect(engine).get_columns("persistedlessonopportunity")}


def test_digest_column_upgrades_and_downgrades(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'digest.sqlite'}")
    config = _migration_config(engine)
    try:
        command.upgrade(config, "head")
        assert "explanation_digest" in _columns(engine)
        command.downgrade(config, "20261202_27")
        assert "explanation_digest" not in _columns(engine)
        command.upgrade(config, "head")
        assert "explanation_digest" in _columns(engine)
    finally:
        engine.dispose()
