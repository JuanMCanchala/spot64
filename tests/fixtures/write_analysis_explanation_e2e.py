"""Write the Playwright fixture of an Analysis Board explanation response.

Run from the repository root with:
    uv run python tests/fixtures/write_analysis_explanation_e2e.py

Builds the template response of ``POST /v1/analysis/position/explanation`` for
the recorded Stockfish 18 lines of the starting position
(``tests/fixtures/analysis_board_lines.json``) and their recorded per-move
searches (``analysis_board_line_evaluations.json``) with the endpoint's own code.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import chess

from spot64.api.analysis_explanation import explanation_read
from spot64.chess.analysis.models import EngineAnalysis
from spot64.explanations.board_lines import (
    board_line_positions,
    build_board_lines_facts,
    line_scores,
    resolve_board_lines_explanation,
    scored_legal_lines,
)

ROOT = Path(__file__).resolve().parents[2]
RECORDING = ROOT / "tests/fixtures/analysis_board_lines.json"
LINE_RECORDING = ROOT / "tests/fixtures/analysis_board_line_evaluations.json"
OUTPUT = ROOT / "apps/spot64-web/tests/e2e/fixtures/analysis-explanation-start.json"


async def main() -> None:
    entry = json.loads(RECORDING.read_text(encoding="utf-8"))["positions"]["start"]
    board = chess.Board(entry["fen"])
    analysis = EngineAnalysis.from_search(
        board, config=entry["config"], raw_result=entry["raw_result"]
    )
    lines = scored_legal_lines(board, analysis)[:3]
    # The recorded per-move searches along the lines, as the endpoint scores them.
    recorded = json.loads(LINE_RECORDING.read_text(encoding="utf-8"))
    by_moves = {tuple(item["moves"]): item["raw_result"] for item in recorded["positions"]["start"]}
    positions = board_line_positions(board, lines)
    searches: list[EngineAnalysis | None] = [
        EngineAnalysis.from_search(
            position,
            config=recorded["config"],
            raw_result=by_moves[tuple(move.uci() for move in position.move_stack)],
        )
        for position in positions
    ]
    facts = build_board_lines_facts(board, lines, line_scores(positions, searches))
    resolved = await resolve_board_lines_explanation(facts, environment={})
    read = explanation_read(board, lines, facts, resolved)
    OUTPUT.write_text(read.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    asyncio.run(main())
