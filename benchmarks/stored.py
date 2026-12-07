"""Stored records are measurements: the benchmark tools never change a file that git tracks."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def refuse_stored(*paths: Path) -> None:
    """Stop when a file a tool would write or append to is tracked by git."""
    for path in paths:
        real = path.resolve()
        if real.is_file() and real.stat().st_nlink > 1:
            raise SystemExit(f"{path} has multiple hard links. Work on a copy.")
        root = next((parent for parent in real.parents if (parent / ".git").exists()), None)
        if root is None:
            continue
        relative = real.relative_to(root).as_posix()
        result = subprocess.run(
            [
                "git",
                "ls-files",
                "-z",
                "-t",
                "--cached",
                "--others",
                "--",
                f":(icase,literal){relative}",
            ],
            cwd=root,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise SystemExit(
                f"Cannot check whether {path} is tracked: {os.fsdecode(result.stderr).strip()}"
            )
        entries = os.fsdecode(result.stdout).split("\0")
        # On a case-sensitive volume Git can list a distinct, untracked copy.
        if f"? {relative}" in entries:
            continue
        for entry in entries:
            if entry and not entry.startswith("? "):
                tracked = root / entry[2:]
                if tracked != real and tracked.exists() and not real.exists():
                    continue
                raise SystemExit(f"{path} is a stored record (tracked by git). Work on a copy.")
