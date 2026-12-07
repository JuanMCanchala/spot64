"""Stored records are measurements: the benchmark tools never change a file that git tracks."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def _disk_path(root: Path, target: Path) -> Path:
    """Resolve case and other aliases using the names and identities on this volume."""
    parent = root
    for name in target.relative_to(root).parts:
        child = parent / name
        if child.exists() and name not in (names := os.listdir(parent)):
            for spelling in names:
                entry = parent / spelling
                if entry.exists() and entry.samefile(child):
                    child = entry
                    break
            else:
                # Some volumes open aliases but report different inode numbers for them.
                raise SystemExit(
                    f"Cannot distinguish {target} from a stored record. Work on a copy."
                )
        parent = child
    return parent


def _is_indexed(root: Path, target: Path, names: list[str]) -> bool:
    relative = target.relative_to(root).as_posix()
    if relative in names:
        return True
    if not target.exists():
        # A tracked file may have been removed from the working tree.
        return any(
            name.casefold() == relative.casefold() and not (root / name).exists() for name in names
        )
    identity = target.stat()
    for name in names:
        try:
            indexed = (root / name).lstat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        if os.path.samestat(indexed, identity):
            return True
    return False


def refuse_stored(*paths: Path) -> None:
    """Stop when a file a tool would write or append to is tracked by git."""
    for path in paths:
        real = path.resolve()
        if real.is_file() and real.stat().st_nlink > 1:
            raise SystemExit(f"{path} has multiple hard links. Work on a copy.")
        root = next((parent for parent in real.parents if (parent / ".git").exists()), None)
        if root is None:
            continue
        real = _disk_path(root, real)
        result = subprocess.run(
            ["git", "ls-files", "-z", "--cached"],
            cwd=root,
            capture_output=True,
            check=False,
        )
        if result.returncode:
            raise SystemExit(
                f"Cannot check whether {path} is tracked: {os.fsdecode(result.stderr).strip()}"
            )
        names = os.fsdecode(result.stdout).split("\0")[:-1]
        if _is_indexed(root, real, names):
            raise SystemExit(f"{path} is a stored record (tracked by git). Work on a copy.")
