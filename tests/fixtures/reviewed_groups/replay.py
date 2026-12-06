"""Serve a recorded Stockfish conversation only for the original input commands."""

import sys
from pathlib import Path

for line in Path(sys.argv[1]).read_text().splitlines():
    if line.startswith("> "):
        if sys.stdin.readline().rstrip() != line[2:]:
            sys.exit("unexpected UCI command")
    else:
        print(line, flush=True)
