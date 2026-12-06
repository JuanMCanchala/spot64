"""Collect the static table and depth-12 search used for the reviewed Stockfish 11 fit."""

import asyncio
import os
import re
import shutil
from collections.abc import Mapping
from pathlib import Path

import chess

from spot64.providers.engine.trace import MAX_TRACE_BYTES, stop_trace_process


class AssessmentUnavailable(Exception):
    """The engine could not supply the reviewed assessment."""


def _fit_options(handshake: list[str]) -> list[str]:
    options = {
        match[1]: match[2]
        for line in handshake
        if (match := re.fullmatch(r"option name (.+?) type (.+)", line))
    }
    commands = []
    for name, value in (("Threads", 1), ("Hash", 16), ("Contempt", 0)):
        bounds = re.fullmatch(r"spin default -?\d+ min (-?\d+) max (-?\d+)", options.get(name, ""))
        if not bounds or not int(bounds[1]) <= value <= int(bounds[2]):
            raise AssessmentUnavailable(f"engine cannot set {name} to {value}")
        commands.append(f"setoption name {name} value {value}")
    if options.get("UCI_AnalyseMode") not in ("check default false", "check default true"):
        raise AssessmentUnavailable("engine cannot enable UCI_AnalyseMode")
    if not options.get("MultiPV", "").startswith("spin default 1 "):
        raise AssessmentUnavailable("engine does not default to MultiPV 1")
    commands.append("setoption name UCI_AnalyseMode value true")
    return commands


def engine_path(environment: Mapping[str, str] | None) -> str | None:
    env = os.environ if environment is None else environment
    configured = env.get("SPOT64_COACH_STOCKFISH_PATH")
    if configured:
        return configured
    bundled = env.get("SPOT64_STOCKFISH_PATH")
    if bundled:
        sibling = Path(bundled).with_name("stockfish11" + Path(bundled).suffix)
        if sibling.is_file():
            return str(sibling)
    return shutil.which("stockfish11", path=env.get("PATH", ""))


async def search(binary: str, board: chess.Board) -> tuple[str, str, int | None, tuple[str, ...]]:
    """One fresh SF11 process, with the same settings and depth as the fitted positions."""
    try:
        process = await asyncio.create_subprocess_exec(
            binary,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError as error:
        raise AssessmentUnavailable("Stockfish 11 unavailable") from error
    assert process.stdin is not None and process.stdout is not None
    writer, reader = process.stdin, process.stdout

    async def command(commands: str, end: str) -> list[str]:
        writer.write((commands + "\n").encode())
        await writer.drain()
        lines: list[str] = []
        size = 0
        while raw := await reader.readline():
            size += len(raw)
            if size > MAX_TRACE_BYTES:
                raise ValueError("Engine output too large")
            line = raw.decode(errors="replace").rstrip()
            lines.append(line)
            if line == end or line.startswith(end + " "):
                return lines
        raise EOFError("Stockfish stopped before completing the assessment")

    try:
        async with asyncio.timeout(5):
            handshake = await command("uci", "uciok")
            name = next((line[8:] for line in handshake if line.startswith("id name ")), "")
            if name.split()[:2] != ["Stockfish", "11"]:
                raise AssessmentUnavailable("engine is not Stockfish 11")
            setup = [*_fit_options(handshake), "ucinewgame", "isready"]
            reply = await command("\n".join(setup), "readyok")
            # SF11 accepts these commands silently and reports rejected options on stdout.
            if [line for line in reply if line] != ["readyok"]:
                raise AssessmentUnavailable("engine rejected the required Stockfish 11 settings")
            position = f"position fen {board.root().fen(en_passant='fen')}"
            if board.move_stack:
                position += " moves " + " ".join(move.uci() for move in board.move_stack)
            table = await command(f"{position}\neval\nisready", "readyok")
            lines = await command("go depth 12", "bestmove")
            cp, pv = _depth_12_result(board, lines)
            return name, "\n".join(table), cp, pv
    except TimeoutError as error:
        raise AssessmentUnavailable("Stockfish 11 timed out") from error
    except (EOFError, OSError, ValueError) as error:
        raise AssessmentUnavailable("no usable engine assessment") from error
    finally:
        await stop_trace_process(process)


def _depth_12_result(board: chess.Board, lines: list[str]) -> tuple[int | None, tuple[str, ...]]:
    for line in reversed(lines[:-1]):
        if not line.startswith("info depth 12 ") or "bound " in line:
            continue
        info, _, moves = line.partition(" pv ")
        score = re.search(r"\bscore (cp|mate) (-?\d+)\b", info)
        if not score or not moves:
            continue
        pv = tuple(moves.split())
        if lines[-1].split()[1:2] != [pv[0]]:
            raise AssessmentUnavailable("engine line disagrees with bestmove")
        continuation = board.copy()
        for uci in pv:
            if uci == "0000" or continuation.is_game_over():
                raise AssessmentUnavailable("invalid engine line")
            try:
                continuation.push_uci(uci)
            except ValueError as error:
                raise AssessmentUnavailable("invalid engine line") from error
        cp = int(score[2]) * (1 if board.turn else -1) if score[1] == "cp" else None
        return cp, pv
    raise AssessmentUnavailable("no complete depth-12 line")
