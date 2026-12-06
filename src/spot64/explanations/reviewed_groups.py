"""Assign new SF11 assessments to the original groups used in the chess review."""

import argparse
import asyncio
import json
import math
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path
from typing import TypedDict, cast

import chess

from spot64.explanations.factors import terms
from spot64.explanations.factors.board import positions_from_board
from spot64.providers.engine.sf11 import AssessmentUnavailable, engine_path, search
from spot64.providers.engine.trace import EvalTraceUnavailableError, parse_eval_trace


class Component(TypedDict):
    mean: list[float]
    precision: list[list[float]]
    bias: float


class Fit(TypedDict):
    terms: list[str]
    parent_centers: list[list[float]]
    parent: int
    components: list[Component]


@cache
def _fit() -> Fit:
    return cast(Fit, json.loads(Path(__file__).with_name("reviewed-fit.json").read_text()))


@dataclass(frozen=True)
class Assessment:
    reason: str
    score_cp_white: int | None = None
    factors: dict[str, float] | None = None
    group: int | None = None
    line: tuple[str, ...] = ()


def classify(values: list[float]) -> int | None:
    model = _fit()
    if len(values) != len(model["terms"]) or not all(map(math.isfinite, values)):
        return None
    distances = [math.dist(values, center) for center in model["parent_centers"]]
    if distances.index(min(distances)) != model["parent"]:
        return None
    likelihoods = []
    for component in model["components"]:
        delta = [a - b for a, b in zip(values, component["mean"], strict=True)]
        distance = sum(math.sumprod(delta, row) ** 2 for row in component["precision"])
        likelihoods.append(component["bias"] - distance / 2)
    return likelihoods.index(max(likelihoods))


async def assessment(binary: str, board: chess.Board) -> Assessment:
    """One fresh SF11 process, with the same settings and depth as the fitted positions."""
    if type(board) is not chess.Board or board.chess960 or not board.is_valid():
        return Assessment("invalid or unsupported position")
    replay = board.root()
    for move in board.move_stack:
        if replay.is_game_over():
            return Assessment("game history continues after game over")
        if not replay.is_legal(move):
            return Assessment("illegal move in game history")
        replay.push(move)
    if replay.fen(en_passant="fen") != board.fen(en_passant="fen"):
        return Assessment("game history does not reach the supplied position")
    board = replay
    if board.is_game_over():
        return Assessment("game over")
    if board.is_check():
        return Assessment("Stockfish has no factor table while the king is in check")
    try:
        name, table, cp, pv = await search(binary, board)
    except AssessmentUnavailable as error:
        return Assessment(str(error))
    try:
        trace = parse_eval_trace("stockfish", table, source=name, fen=board.fen())
    except EvalTraceUnavailableError:
        return Assessment("incomplete factor table", cp, line=pv)

    white, _ = positions_from_board(board)
    phase = terms.phase(white) / 128
    rows = {row.name: row for row in trace.rows}
    factors = {}
    for term in _fit()["terms"]:
        row = rows.get(term)
        if row is None or row.total_eg is None:
            return Assessment("incomplete factor table", cp, line=pv)
        factors[term] = row.total_mg * phase + row.total_eg * (1 - phase)
    if cp is None:
        return Assessment("forced mate", factors=factors, line=pv)
    if abs(cp) < 50:
        return Assessment("within half a pawn of equality", cp, factors, line=pv)
    group = classify([v / (cp / 100) for v in factors.values()])
    reason = "assigned" if group is not None else "outside the reviewed parent group"
    return Assessment(reason, cp, factors, group, pv)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fen", help="starting FEN")
    parser.add_argument("--moves", nargs="+", help="game history from that FEN in UCI notation")
    parser.add_argument("--engine", default=engine_path(None))
    args = parser.parse_args()
    if not args.engine:
        parser.error("Supply --engine or set SPOT64_COACH_STOCKFISH_PATH to Stockfish 11")
    try:
        board = chess.Board(args.fen)
        for move in args.moves or ():
            board.push_uci(move)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(asdict(asyncio.run(assessment(args.engine, board)))))


if __name__ == "__main__":
    main()
