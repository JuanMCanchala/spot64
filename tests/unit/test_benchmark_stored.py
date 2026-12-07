"""The benchmark tools refuse to write to files that git tracks."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from benchmarks.stored import refuse_stored


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "stored.jsonl").write_text("{}\n")
    subprocess.run(["git", "add", "stored.jsonl"], cwd=tmp_path, check=True)
    (tmp_path / "new.jsonl").write_text("{}\n")
    return tmp_path


def test_a_tracked_file_is_refused(repo: Path) -> None:
    with pytest.raises(SystemExit, match="stored record"):
        refuse_stored(repo / "new.jsonl", repo / "stored.jsonl")


def test_a_link_to_a_tracked_file_is_refused(repo: Path) -> None:
    (repo / "link.jsonl").symlink_to(repo / "stored.jsonl")
    with pytest.raises(SystemExit, match="stored record"):
        refuse_stored(repo / "link.jsonl")


def test_untracked_and_missing_files_pass(repo: Path, tmp_path: Path) -> None:
    refuse_stored(repo / "new.jsonl", repo / "missing.md", tmp_path / "no" / "folder.md")


def test_an_untracked_hard_link_cannot_modify_a_tracked_file(repo: Path) -> None:
    alias = repo / "scratch.jsonl"
    alias.hardlink_to(repo / "stored.jsonl")
    with pytest.raises(SystemExit, match="hard links"):
        refuse_stored(alias)


def test_case_variant_uses_the_underlying_file(repo: Path) -> None:
    variant = repo / "STORED.jsonl"
    if variant.exists():
        with pytest.raises(SystemExit, match="stored record"):
            refuse_stored(variant)
    else:
        variant.write_text("{}\n")
        refuse_stored(variant)


def test_git_pathspec_characters_in_filenames_are_literal(repo: Path) -> None:
    tracked = repo / "record[1].md"
    tracked.touch()
    subprocess.run(["git", "add", "--", tracked.name], cwd=repo, check=True)
    with pytest.raises(SystemExit, match="stored record"):
        refuse_stored(tracked)
