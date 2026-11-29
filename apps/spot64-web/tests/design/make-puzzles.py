"""Write a small puzzle file for the screenshots: argv[1] is the output path.

The source is the CC0 sample in tests/fixtures/lichess_themes, which has no solutions. Only
mate-in-one rows are kept, because a legal mate is its own solution.
"""

import csv
import io
import sys
from pathlib import Path

import chess
import zstandard

ROOT = Path(__file__).resolve().parents[4]
COLUMNS = "PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags"

out = io.StringIO()
writer = csv.writer(out, lineterminator="\n")
writer.writerow(COLUMNS.split(","))
with (ROOT / "tests/fixtures/lichess_themes/puzzles.csv").open(newline="") as source:
    for row in csv.DictReader(source):
        if "mateIn1" not in row["Themes"].split():
            continue
        board = chess.Board(row["FEN"])
        board.push_uci(row["Blunder"])
        for move in board.legal_moves:
            board.push(move)
            mate = board.is_checkmate()
            board.pop()
            if mate:
                writer.writerow(
                    [row["PuzzleId"], row["FEN"], f"{row['Blunder']} {move.uci()}"]
                    + [row[name] for name in COLUMNS.split(",")[3:8]]
                    + [f"https://lichess.org/{row['PuzzleId']}", ""]
                )
                break
Path(sys.argv[1]).write_bytes(zstandard.ZstdCompressor().compress(out.getvalue().encode()))
