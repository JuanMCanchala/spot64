"""Engine evaluation traces next to the factor module, and where they disagree.

A trace (``spot64.providers.engine.trace``) is an extra factor source: the
engine's own breakdown, kept under its engine name and version. It is never
merged into the factor module's values; ``FactorSources`` holds both side by
side. ``sign_disagreements`` lists the groups where the two point opposite
ways, as a cross-check of the factor module.

Run the report on a profile that declares a ``[trace]`` table:

    uv run python -m spot64.explanations.trace_check --profile engine.toml \\
        --fens positions.txt

``positions.txt`` holds one FEN per line; blank lines and ``#`` lines are
skipped. The report is Markdown on standard output.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import chess

from spot64.explanations.factors import GROUPS, PAWN_VALUE_EG, FactorReport, evaluate_factors
from spot64.providers.engine.config import EngineProfile, load_engine_profile
from spot64.providers.engine.trace import (
    TRACE_TIMEOUT_S,
    EvalTrace,
    EvalTraceUnavailableError,
    read_eval_trace,
)

# A value smaller than this, in pawns, has no sign: rounding in the printed
# trace (two decimals) and small weight differences between Stockfish versions
# stay below it.
SIGN_EPSILON = 0.05

# Stockfish 15.1 prints value / 361 (``NormalizeToPawnValue`` in its ``uci.h``),
# not value / its end-game pawn (208) as Stockfish 12 to 15 do. The classical
# values inside are on the factor module's scale.
_SF15_1 = re.compile(r"Stockfish 15\.1(\s|$)")
_SF15_1_PAWN = 361

type GamePhase = Literal["middle game", "end game"]


@dataclass(frozen=True, slots=True)
class FactorSources:
    """The factor module's report and the engine traces of one position."""

    report: FactorReport
    traces: tuple[EvalTrace, ...]


@dataclass(frozen=True, slots=True)
class SignDisagreement:
    """One group and phase where the trace and the factor module differ in sign (pawns)."""

    fen: str
    source: str
    group: str
    phase: GamePhase
    module: float
    trace: float


def _sign(value: float, epsilon: float) -> int:
    if abs(value) < epsilon:
        return 0
    return 1 if value > 0 else -1


def _module_end_game(report: FactorReport, trace: EvalTrace, group: str) -> float:
    """The module's end-game value of ``group`` as the trace counts it, in internal units.

    Stockfish 12 to 15.1 and Fairy-Stockfish print a ``Winnable`` row whose
    end-game value is the scaled end game minus the end game before the bonus,
    so it includes the scale factor. Stockfish 11's ``Initiative`` row does not.
    """
    net_eg = report.groups[group].net_eg
    if group == "Winnable" and any(row.name.lower() == "winnable" for row in trace.rows):
        before_bonus = report.end_game - net_eg
        return report.end_game * report.scale_factor / 64 - before_bonus
    return net_eg


def _printed_pawn(trace: EvalTrace) -> int | None:
    """Internal units in one printed pawn, where the engine uses another pawn than its own.

    ``None``: the engine prints its own pawn, so the values stay as printed.
    """
    return _SF15_1_PAWN if _SF15_1.match(trace.source) else None


def _in_module_pawns(trace: EvalTrace, value: float) -> float:
    printed = _printed_pawn(trace)
    return value if printed is None else value * printed / PAWN_VALUE_EG


def sign_disagreements(
    report: FactorReport, trace: EvalTrace, *, epsilon: float = SIGN_EPSILON
) -> list[SignDisagreement]:
    """Groups where both sources have a sign and the signs are opposite.

    The trace's values are converted to the factor module's pawn first
    (``_in_module_pawns``), so the epsilon is one size for both.
    """
    found: list[SignDisagreement] = []
    for group, (trace_mg, trace_eg) in trace.groups().items():
        module = report.groups.get(group)
        if module is None:
            continue
        pairs: tuple[tuple[GamePhase, float, float | None], ...] = (
            ("middle game", module.net_mg / PAWN_VALUE_EG, trace_mg),
            ("end game", _module_end_game(report, trace, group) / PAWN_VALUE_EG, trace_eg),
        )
        for phase, module_value, printed in pairs:
            if printed is None:
                continue
            trace_value = _in_module_pawns(trace, printed)
            a, b = _sign(module_value, epsilon), _sign(trace_value, epsilon)
            if a and b and a != b:
                found.append(
                    SignDisagreement(
                        report.fen, trace.source, group, phase, module_value, trace_value
                    )
                )
    return found


@dataclass(frozen=True, slots=True)
class Skipped:
    fen: str
    reason: str


async def collect(
    profile: EngineProfile, fens: Sequence[str], *, timeout_s: float = TRACE_TIMEOUT_S
) -> tuple[list[FactorSources], list[Skipped]]:
    """The factor report and the profile's trace of each position."""
    sources: list[FactorSources] = []
    skipped: list[Skipped] = []
    for fen in fens:
        board = chess.Board(fen)
        try:
            trace = await read_eval_trace(profile, board, timeout_s=timeout_s)
        except EvalTraceUnavailableError as error:
            skipped.append(Skipped(board.fen(), str(error)))
            continue
        except TimeoutError:
            skipped.append(Skipped(board.fen(), "The trace engine did not answer in time"))
            continue
        sources.append(FactorSources(evaluate_factors(board), (trace,)))
    return sources, skipped


def _missing_groups(sources: Sequence[FactorSources]) -> list[str]:
    """One line per trace source that does not print every group of the module."""
    missing: dict[str, dict[str, None]] = {}
    for item in sources:
        for trace in item.traces:
            groups = trace.groups()
            for group in GROUPS:
                if group not in groups:
                    missing.setdefault(trace.source, {})[group] = None
                elif groups[group][1] is None:
                    missing.setdefault(trace.source, {})[f"{group} (end game)"] = None
    return [
        f"- Not in the trace of {source}, so not compared: {', '.join(groups)}"
        for source, groups in sorted(missing.items())
    ]


def _unit_lines(sources: Sequence[FactorSources]) -> list[str]:
    """One line per trace source: the pawn its values are in."""
    units: dict[str, str] = {}
    for item in sources:
        for trace in item.traces:
            printed = _printed_pawn(trace)
            units[trace.source] = (
                "the engine's own pawns, not converted"
                if printed is None
                else f"converted from printed pawns of {printed} units to the factor module's pawns"
            )
    return [f"- Unit of {source}: {unit}" for source, unit in sorted(units.items())]


def render_report(
    sources: Sequence[FactorSources],
    skipped: Sequence[Skipped] = (),
    *,
    epsilon: float = SIGN_EPSILON,
) -> str:
    """Markdown: every position and group where a trace and the module disagree in sign."""
    rows = [
        d
        for item in sources
        for trace in item.traces
        for d in sign_disagreements(item.report, trace, epsilon=epsilon)
    ]
    traced = sorted({trace.source for item in sources for trace in item.traces})
    lines = [
        "# Evaluation trace and factor module: sign disagreements",
        "",
        f"- Trace sources: {', '.join(traced) or 'none'}",
        f"- Positions compared: {len(sources)}",
        f"- Positions with a disagreement: {len({(d.fen, d.source) for d in rows})}",
        f"- Unit of the factor module: pawns of {PAWN_VALUE_EG} internal units",
        *_unit_lines(sources),
        f"- Values under {epsilon:.2f} pawns count as no sign.",
        *_missing_groups(sources),
        "",
    ]
    if rows:
        lines += [
            "| FEN | Source | Group | Phase | Factor module | Trace |",
            "|---|---|---|---|---:|---:|",
        ]
        lines += [
            f"| `{d.fen}` | {d.source} | {d.group} | {d.phase} | {d.module:+.2f} | {d.trace:+.2f} |"
            for d in rows
        ]
    else:
        lines.append("No group disagrees in sign.")
    if skipped:
        lines += ["", "## Skipped", ""]
        lines += [f"- `{s.fen}`: {s.reason}" for s in skipped]
    return "\n".join(lines) + "\n"


def _fens(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--profile", type=Path, required=True, help="engine TOML with [trace]")
    parser.add_argument("--fens", type=Path, required=True, help="one FEN per line")
    args = parser.parse_args(argv)
    profile = load_engine_profile(args.profile.resolve(), "--profile")
    sources, skipped = asyncio.run(collect(profile, _fens(args.fens)))
    sys.stdout.write(render_report(sources, skipped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
