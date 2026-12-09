"""Saved lessons gain a nullable explanation digest; downgrade refuses while one is set (#230)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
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


def _insert_lesson_with_digest(engine: sa.Engine) -> None:
    table = sa.Table("persistedlessonopportunity", sa.MetaData(), autoload_with=engine)
    row: dict[str, object] = {}
    for column in table.columns:
        if column.nullable or column.server_default is not None:
            continue
        python_type = column.type.python_type
        if python_type in (datetime, date):
            row[column.name] = datetime(2026, 12, 9, tzinfo=UTC)
        elif python_type is bool:
            row[column.name] = False
        elif python_type in (int, float):
            row[column.name] = 0
        elif python_type is dict:
            row[column.name] = {}
        elif python_type is list:
            row[column.name] = []
        else:
            row[column.name] = f"probe-{column.name}"
    row["explanation_digest"] = "digest"
    with engine.begin() as connection:
        connection.execute(sa.text("PRAGMA foreign_keys=OFF"))
        connection.execute(table.insert().values(**row))


def test_downgrade_refuses_while_a_lesson_has_a_digest(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'digest.sqlite'}")
    config = _migration_config(engine)
    try:
        command.upgrade(config, "head")
        _insert_lesson_with_digest(engine)
        with pytest.raises(RuntimeError, match="accepted explanation"):
            command.downgrade(config, "20261202_27")
        assert "explanation_digest" in _columns(engine)
    finally:
        engine.dispose()
