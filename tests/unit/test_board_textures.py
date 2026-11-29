"""The committed board texture notice matches the texture build script."""

from __future__ import annotations

import importlib.util
import re
import sys
import tomllib
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "build-board-textures.py"
CONFIG = REPO / "scripts" / "board-textures.toml"


@pytest.fixture
def builder(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    # The script brings its own NumPy and Pillow (inline script metadata). The notice needs
    # neither, and the test environment does not install them.
    for name in ("numpy", "numpy.typing", "PIL"):
        monkeypatch.setitem(sys.modules, name, MagicMock())
    spec = importlib.util.spec_from_file_location("build_board_textures", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "build_board_textures", module)
    spec.loader.exec_module(module)
    return module


def test_committed_notice_matches_the_build_script(builder: ModuleType) -> None:
    config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    committed = REPO / config["output"]["dir"] / "NOTICE.txt"
    generated = builder.notice_for(config["sources"], config["boards"])
    assert generated == committed.read_text(encoding="utf-8"), (
        "Run: uv run scripts/build-board-textures.py"
    )


def test_notice_credits_exactly_the_derived_pictures(builder: ModuleType) -> None:
    config = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    notice = builder.notice_for(config["sources"], config["boards"])
    textures = REPO / "apps" / "spot64-web" / "public" / "textures"
    pictures = sorted(path.name for path in textures.glob("*.webp"))
    assert sorted(re.findall(r"/textures/([\w-]+\.webp)", notice)) == pictures
