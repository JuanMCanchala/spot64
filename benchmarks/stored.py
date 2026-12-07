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
        if not real.parent.is_dir():
            continue
        entries = subprocess.run(
            ["git", "ls-files", "-z", "--", f":(icase,literal){real.name}"],
            cwd=real.parent,
            capture_output=True,
            check=False,
        ).stdout
        for name in os.fsdecode(entries).split("\0"):
            if not name:
                continue
            entry = real.parent / name
            if name == real.name or (entry.exists() and real.exists() and entry.samefile(real)):
                raise SystemExit(f"{path} is a stored record (tracked by git). Work on a copy.")
