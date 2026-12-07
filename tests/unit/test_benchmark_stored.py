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


@pytest.mark.parametrize(
    ("directory", "filename"),
    [("RESULTS", "SUMMARY.md"), ("reſultſ", "ſummary.md"), ("results", "ſummary.md")],
)
def test_case_variant_uses_the_underlying_file(repo: Path, directory: str, filename: str) -> None:
    folder = repo / "results"
    folder.mkdir()
    (folder / "summary.md").touch()
    subprocess.run(["git", "add", "results"], cwd=repo, check=True)
    variant = repo / directory / filename
    if variant.exists():
        with pytest.raises(SystemExit, match="stored record"):
            refuse_stored(variant)
    else:
        variant.parent.mkdir(exist_ok=True)
        variant.write_text("{}\n")
        refuse_stored(variant)


def test_unreadable_git_index_prevents_writes(repo: Path) -> None:
    (repo / ".git/index").write_bytes(b"invalid")
    with pytest.raises(SystemExit, match="Cannot check"):
        refuse_stored(repo / "stored.jsonl")


def test_different_directory_names_can_reach_the_same_indexed_file(repo: Path) -> None:
    original = repo / "results"
    original.mkdir()
    (original / "summary.md").touch()
    subprocess.run(["git", "add", "results"], cwd=repo, check=True)
    actual = original.rename(repo / "ſcratch")
    original.symlink_to(actual, target_is_directory=True)
    assert (actual / "summary.md").samefile(original / "summary.md")
    with pytest.raises(SystemExit, match="stored record"):
        refuse_stored(actual / "summary.md")


def test_git_pathspec_characters_in_filenames_are_literal(repo: Path) -> None:
    tracked = repo / "record[1].md"
    tracked.touch()
    subprocess.run(["git", "add", "--", tracked.name], cwd=repo, check=True)
    with pytest.raises(SystemExit, match="stored record"):
        refuse_stored(tracked)
