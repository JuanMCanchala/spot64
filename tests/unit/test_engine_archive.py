"""Stored engine records keep their published bytes across checkout and CLI use."""

from __future__ import annotations

import hashlib
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from benchmarks.engines import compare_engines, compat, ladder_strength, variants_probe

ROOT = Path(__file__).resolve().parents[2]
ENGINES = ROOT / "benchmarks/engines"


def test_ported_digests_on_a_crlf_checkout(tmp_path: Path) -> None:
    digests = {}
    for row in (ENGINES / "PORTED.md").read_text(encoding="utf-8").splitlines():
        if row.startswith("| `benchmarks/engines/results/"):
            path, before, here = row.strip("| ").split(" | ")
            digests[path.strip("`")] = (before if here == "the same" else here).strip("`")
    assert digests
    subprocess.run(
        [
            "git",
            "-c",
            "core.autocrlf=true",
            "checkout-index",
            f"--prefix={tmp_path.as_posix()}/",
            "--",
            *digests,
        ],
        cwd=ROOT,
        check=True,
    )
    for path, digest in digests.items():
        assert hashlib.sha256((tmp_path / path).read_bytes()).hexdigest() == digest, path


@pytest.mark.parametrize(
    ("main", "args"),
    [
        (compare_engines.main, ["engines.toml", "--resume", "results_20261125_224843.jsonl"]),
        (compat.main, ["compat-linux.toml", "--resume", "compat_20261127_202247.jsonl"]),
        (
            ladder_strength.main,
            ["ladder_strength_linux.toml", "--resume", "ladder_strength_20261127_231952.jsonl"],
        ),
        (ladder_strength.main, ["--summarise", "ladder_strength_20261127_231952.jsonl"]),
        (variants_probe.main, ["--summarise", "variants_probe_20261128_002851.jsonl"]),
    ],
)
def test_archived_cli_outputs_are_protected(
    main: Callable[[list[str]], int], args: list[str], tmp_path: Path
) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    record = tmp_path / args[-1]
    record.touch()
    record.with_suffix(".md").touch()
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    arguments = [str(ENGINES / arg) if arg.endswith(".toml") else arg for arg in args[:-1]]
    with pytest.raises(SystemExit, match="stored record"):
        main([*arguments, str(record)])
