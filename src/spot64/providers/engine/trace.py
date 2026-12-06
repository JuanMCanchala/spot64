"""Evaluation traces: the breakdown a classical engine prints for ``eval``.

A profile declares its trace in a ``[trace]`` table (``format`` and optional
``options``). Without one, ``read_eval_trace`` raises
``EvalTraceUnavailableError``: Spot64 never assumes an engine has a trace.

The trace runs in its own short-lived process, not in the analysis pools: it
is a static evaluation with no search, and the format's options (``Use NNUE``
false) must not reach the analysis engine.

Formats and the engines that print them:

| Format | Engines | Units | Stream |
|---|---|---|---|
| ``stockfish`` | Stockfish 2.1 to 15.1, Fairy-Stockfish | pawns | stdout |
| ``rubichess`` | RubiChess with ``Use_NNUE`` false | pawns | stdout |
| ``vajolet`` | Vajolet2 | pawns | stdout |
| ``rodent`` | Rodent V | centipawns | stdout |
| ``laser`` | Laser | centipawns | stderr |

Stockfish 12 to 15.1 and Fairy-Stockfish print the classical table only with
``Use NNUE`` false; the runner sets it when the engine declares it.

Every value here is in pawns from White's point of view, as the engines print
their tables. Group names follow the factor module (``Material``, ``Pieces``,
``King`` and the others); rows with no factor group keep their own name only.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import chess

from spot64.providers.engine.config import (
    EngineConfigurationError,
    EngineProfile,
    TraceFormatName,
    UciOptionValue,
)
from spot64.providers.engine.uci import EngineCapabilityError

# A trace is one static evaluation: the handshake and ``eval`` together take
# milliseconds. The bound covers a slow engine start (Rodent V loads its data).
TRACE_TIMEOUT_S = 10.0
# The bound to kill and reap the engine afterwards.
CLEANUP_TIMEOUT_S = 2.0
# Bytes read from each output stream; a classical trace is about 4 KB.
MAX_TRACE_BYTES = 256 * 1024


class EvalTraceUnavailableError(EngineCapabilityError):
    """The engine profile declares no evaluation trace, or the engine printed none."""

    kind = "no_eval_trace"


@dataclass(frozen=True, slots=True)
class TraceRow:
    """One row of the printed table, in pawns; ``None`` where the engine prints dashes."""

    name: str
    white_mg: float | None
    white_eg: float | None
    black_mg: float | None
    black_eg: float | None
    total_mg: float
    total_eg: float | None


@dataclass(frozen=True, slots=True)
class EvalTrace:
    """An engine's evaluation breakdown of one position.

    ``source`` is the engine's ``id name`` (its name and version). The values
    are the engine's own and stay apart from the factor module's.
    ``evaluation`` is the final evaluation in pawns for White, when the engine
    prints it as such.
    """

    source: str
    format: TraceFormatName
    fen: str
    rows: tuple[TraceRow, ...]
    evaluation: float | None

    def groups(self) -> Mapping[str, tuple[float, float | None]]:
        """Net (White minus Black) middle-game and end-game value per factor group."""
        sums: dict[str, tuple[float, float | None]] = {}
        for row in self.rows:
            group = TRACE_GROUPS.get(_key(row.name))
            if group is None:
                continue
            mg, eg = sums.get(group, (0.0, 0.0))
            sums[group] = (
                mg + row.total_mg,
                None if eg is None or row.total_eg is None else eg + row.total_eg,
            )
        return MappingProxyType(sums)


# Printed row name (lower case, single spaces) -> factor module group. The
# trace's own ``Total`` rows map to none.
TRACE_GROUPS: Mapping[str, str] = MappingProxyType(
    {
        "material": "Material",
        "material, pst, tempo": "Material",
        "pst": "Material",
        "psqt": "Material",
        "imbalance": "Imbalance",
        "material imbalance": "Imbalance",
        "imbalancies": "Imbalance",
        "pawns": "Pawns",
        "knights": "Pieces",
        "bishop": "Pieces",
        "bishops": "Pieces",
        "rooks": "Pieces",
        "queens": "Pieces",
        "minors": "Pieces",
        "pieces": "Pieces",
        "mobility": "Mobility",
        "threats": "Threats",
        "threat": "Threats",
        "passed": "Passed pawns",
        "passed pawns": "Passed pawns",
        "passers": "Passed pawns",
        "space": "Space",
        "king safety": "King",
        "safety": "King",
        "king attacks": "King",
        "initiative": "Winnable",
        "winnable": "Winnable",
    }
)

# Options each format sets for the trace when the engine declares them: the
# classical table needs the hand-written evaluation.
FORMAT_OPTIONS: Mapping[TraceFormatName, Mapping[str, UciOptionValue]] = MappingProxyType(
    {
        "stockfish": {"Use NNUE": False},
        "rubichess": {"Use_NNUE": False},
        "vajolet": {},
        "rodent": {},
        "laser": {},
    }
)
# Laser prints its table to standard error.
STDERR_FORMATS = frozenset({"laser"})
# Divisor from the printed unit to pawns.
_UNIT: Mapping[TraceFormatName, float] = MappingProxyType(
    {"stockfish": 1.0, "rubichess": 1.0, "vajolet": 1.0, "rodent": 100.0, "laser": 100.0}
)


def _key(name: str) -> str:
    return " ".join(name.lower().split())


# Printed numbers: no ``inf``, ``nan`` or other text that ``float`` accepts. The
# exponent is Vajolet2's (``std::setprecision(3)`` prints ``1e-04``).
_NUMBER_TEXT = r"[+-]?(?:\d{1,9}(?:\.\d{0,9})?|\.\d{1,9})(?:e[+-]\d{1,2})?"
_NUMBER = re.compile(_NUMBER_TEXT, re.ASCII)
# No row of a real trace comes near this many pawns: a larger value is damage.
MAX_TRACE_PAWNS = 1000.0


class _Damaged(Exception):
    """A table that starts but is not a whole, readable table."""


def _number(token: str, unit: float) -> float | None:
    """A printed value in pawns; ``None`` for the dash placeholders."""
    if token and set(token) == {"-"}:
        return None
    if not _NUMBER.fullmatch(token):
        raise _Damaged(f"{token[:20]!r} is not a number")
    value = float(token) / unit
    if abs(value) > MAX_TRACE_PAWNS:
        raise _Damaged(f"the value {token[:20]} is out of range")
    return value


def _pair(cell: str, unit: float) -> tuple[float | None, float | None]:
    tokens = cell.split()
    if len(tokens) != 2:
        raise _Damaged(f"the cell {cell.strip()[:40]!r} does not hold two values")
    return _number(tokens[0], unit), _number(tokens[1], unit)


def _is_rule(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and set(stripped) <= {"-", "+"}


@dataclass(frozen=True, slots=True)
class _Layout:
    """The rows one table prints, in order, and those with dashes for both sides.

    ``source`` matches the ``id name`` of the versions that print this layout.
    """

    rows: tuple[str, ...]
    dashed: frozenset[str]
    source: re.Pattern[str] | None = None


def _layout(rows: str, source: str | None = None) -> _Layout:
    """``rows`` separated by ``|``; ``*`` marks a row with dashes for both sides."""
    names = rows.split("|")
    return _Layout(
        tuple(name.rstrip("*") for name in names),
        frozenset(name[:-1] for name in names if name.endswith("*")),
        None if source is None else re.compile(source),
    )


_PIECES = "knights|bishops|rooks|queens|mobility|king safety|threats"
_CLASSIC = f"material*|imbalance*|pawns|{_PIECES}|passed|space"
# Every layout, read from the source of the release tags (``sf_2.1`` to
# ``sf_15.1``, ``fairy_sf_10_2`` to ``fairy_sf_14``) and the recordings. Some
# layouts are another one less a row, so a release's name picks its own.
_LAYOUTS: Mapping[TraceFormatName, tuple[_Layout, ...]] = MappingProxyType(
    {
        "stockfish": (
            _layout(
                f"material, pst, tempo*|material imbalance*|pawns*|{_PIECES}"
                "|passed pawns|unstoppable pawns*|space|total",
                r"Stockfish (2(\.\d+)+|3|4)(\s|$)",
            ),
            _layout(
                f"material, pst, tempo*|material imbalance*|pawns*|{_PIECES}"
                "|passed pawns|space|total",
                r"Stockfish (DD|5)(\s|$)",
            ),
            _layout(
                f"material*|imbalance*|pawns*|{_PIECES}|passed pawns|space|total",
                r"Stockfish 6(\s|$)",
            ),
            _layout(
                f"material*|imbalance*|pawns*|{_PIECES}|passed pawns|space|total".replace(
                    "bishops", "bishop"
                ),
                r"Stockfish (7|8)(\s|$)",
            ),
            _layout(
                f"material*|imbalance*|pawns*|{_PIECES}|passed pawns|space|initiative*|total",
                r"Stockfish 9(\s|$)",
            ),
            _layout(
                f"material*|imbalance*|initiative*|pawns|{_PIECES}|passed|space|total",
                r"Stockfish 10(\s|$)",
            ),
            _layout(f"{_CLASSIC}|initiative*|total", r"Stockfish 11(\s|$)"),
            _layout(f"{_CLASSIC}|winnable*|total", r"Stockfish (1[2-5]|14\.1|15\.1)(\s|$)"),
            _layout(f"{_CLASSIC}|initiative*|variant|total", r"Fairy-Stockfish(\s|$)"),
            _layout(f"{_CLASSIC}|variant|winnable*|total", r"Fairy-Stockfish(\s|$)"),
        ),
        "rubichess": (
            _layout(
                "material|minors|rooks|pawns|passers|mobility|threats|king attacks"
                "|complexity|total|tempo|endgame|resulting"
            ),
        ),
        "vajolet": (
            _layout(
                "material, pst, tempo*|imbalancies*|pawns*|knights|bishops|rooks|queens"
                "|passed pawns|space|threat|king safety|result"
            ),
        ),
        "rodent": (_layout("material|pst|mobility|safety|pawns|passers|threats|other|total"),),
        "laser": (
            _layout("material*|imbalance*|psqt|mobility|king safety|pieces|threats|pawns|total"),
        ),
    }
)
# The total row, whose White and Black cells hold no values.
_TOTAL: Mapping[TraceFormatName, str] = MappingProxyType(
    {
        "stockfish": "total",
        "rubichess": "total",
        "vajolet": "result",
        "rodent": "total",
        "laser": "total",
    }
)
# What those cells hold. Laser's total row has the total cell only.
_TOTAL_CELLS: Mapping[TraceFormatName, tuple[re.Pattern[str], ...]] = MappingProxyType(
    {
        "stockfish": (re.compile(r"\s*-+\s+-+\s*"),) * 2,
        "rubichess": (
            re.compile(r"\s*Ph=\s*\d{1,4}/256\s*", re.ASCII),
            re.compile(r"\s*Sc=\s*\d{1,4}/128\s*", re.ASCII),
        ),
        "vajolet": (re.compile(r"\s*"),) * 2,
        "rodent": (),
        "laser": (),
    }
)
# The rows whose end-game value the engine prints as dashes.
_NO_END_GAME: Mapping[TraceFormatName, frozenset[str]] = MappingProxyType(
    {"laser": frozenset({"king safety"})}
)
# RubiChess adds the tapered total to its total row: ``-1.00 -1.16 => -1.11``.
_TAPERED = re.compile(rf"\s=>\s*{_NUMBER_TEXT}\s*$", re.ASCII)
# RubiChess ends with one-value lines after the total row.
_ONE_VALUE_ROWS: Mapping[TraceFormatName, frozenset[str]] = MappingProxyType(
    {"rubichess": frozenset({"endgame", "resulting"})}
)


def _check_layout(
    trace_format: TraceFormatName, names: list[str], dashed: set[str], source: str
) -> None:
    """Refuse a table that is not, row for row, one the format's engines print."""
    layouts = _LAYOUTS[trace_format]
    own = [layout for layout in layouts if layout.source and layout.source.match(source)]
    for layout in own or layouts:
        if tuple(names) == layout.rows:
            if dashed != layout.dashed:
                raise _Damaged("a row lacks its White and Black values, or has ones it never has")
            return
    raise _Damaged("its rows are not the rows that the engine prints")


def _row(trace_format: TraceFormatName, name: str, cells: list[str]) -> TraceRow:
    unit, key = _UNIT[trace_format], _key(name)
    is_total = key == _TOTAL[trace_format]
    placeholders = _TOTAL_CELLS[trace_format]
    if len(cells) != (len(placeholders) if is_total else 2) + 1:
        raise _Damaged(f"the row {name[:40]!r} is not whole")
    last = cells[-1]
    if trace_format == "rubichess" and is_total:
        last, count = _TAPERED.subn("", last)
        if not count:
            raise _Damaged("the total row is not whole")
    no_end_game = key in _NO_END_GAME.get(trace_format, ())
    total_mg, total_eg = _pair(last, unit)
    if total_mg is None or (total_eg is None) != no_end_game:
        raise _Damaged(f"the row {name[:40]!r} has no total")
    if is_total:
        if not all(p.fullmatch(c) for p, c in zip(placeholders, cells[:-1], strict=True)):
            raise _Damaged("the White and Black cells of the total row are not as printed")
        return TraceRow(name, None, None, None, None, total_mg, total_eg)
    white, black = _pair(cells[0], unit), _pair(cells[1], unit)
    # Both sides have values, or the row has no White and Black parts at all.
    missing = [value is None for value in (*white, *black)]
    if missing != [False, True] * 2 if no_end_game else len(set(missing)) != 1:
        raise _Damaged(f"the row {name[:40]!r} lacks a value")
    return TraceRow(name, *white, *black, total_mg, total_eg)


def _table_rows(trace_format: TraceFormatName, text: str, source: str) -> tuple[TraceRow, ...]:
    """Rows of the first ``|`` table whose header names White and Black; ``()`` without one.

    Raises ``_Damaged`` for a table that stops early, lacks a row of the format,
    or holds a line or value that is not part of such a table.
    """
    last_row = _LAYOUTS[trace_format][0].rows[-1]
    rows: list[TraceRow] = []
    names: list[str] = []
    started = False
    for line in text.splitlines(keepends=True):
        if not started:
            started = "|" in line and "White" in line and "Black" in line
            continue
        if _is_rule(line):
            continue
        cells = line.rstrip().split("|")
        # A ``|`` in the first column is a table border (Stockfish 12 and
        # later); Laser's total row starts with spaces and an empty name.
        if line.startswith("|"):
            cells = cells[1:]
            if cells and not cells[-1].strip():
                cells = cells[:-1]
        if not rows and [cell.split() for cell in cells[1:]] == [["MG", "EG"]] * 3:
            continue
        if not rows and len(cells) == 1:
            # Vajolet2 prints the header alone where a shortcut evaluates.
            return ()
        name = cells[0].strip()
        if trace_format == "laser" and not name and len(cells) == 2:
            name = "Total"
        key = _key(name)
        if key in _ONE_VALUE_ROWS.get(trace_format, ()):
            if len(cells) != 2 or _number(cells[1].strip(), 1.0) is None:
                raise _Damaged(f"the row {name!r} is not whole")
        else:
            rows.append(_row(trace_format, name, cells[1:]))
        names.append(key)
        if key == last_row:
            # Without its line end, the last line may have lost digits.
            if not line.endswith("\n"):
                break
            dashed = {
                _key(row.name)
                for row in rows
                if row.white_mg is None and _key(row.name) != _TOTAL[trace_format]
            }
            _check_layout(trace_format, names, dashed, source)
            return tuple(rows)
    if started:
        raise _Damaged("the output stops inside the table")
    return ()


_RODENT_ROW = re.compile(r"^(?P<name>[A-Za-z][A-Za-z ]*?)\s+(?P<v>\S+(?:\s+\S+){6})\s*$", re.ASCII)
_RODENT_TOTAL = re.compile(r"^TOTAL\s+(\S+)\s+(\S+)\s+(\S+)\s*$")


def _rodent_numbers(text: str) -> list[float]:
    values = [_number(token, _UNIT["rodent"]) for token in text.split()]
    found = [value for value in values if value is not None]
    if len(found) != len(values):
        raise _Damaged("a row lacks a value")
    return found


def _rodent_rows(text: str) -> tuple[TraceRow, ...]:
    """Rodent V's ``Evaluation breakdown``: MG W, MG B, MG diff, EG W, EG B, EG diff, Blend."""
    rows: list[TraceRow] = []
    started = False
    for line in text.splitlines(keepends=True):
        if not started:
            started = line.startswith("Evaluation breakdown")
            continue
        if _is_rule(line) or (not rows and line.startswith("Term ")):
            continue
        total = _RODENT_TOTAL.match(line)
        if total:
            mg, eg, _ = _rodent_numbers(" ".join(total.groups()))
            rows.append(TraceRow("TOTAL", None, None, None, None, mg, eg))
            if not line.endswith("\n"):
                break
            _check_layout("rodent", [_key(row.name) for row in rows], set(), "")
            return tuple(rows)
        match = _RODENT_ROW.match(line)
        if not match:
            raise _Damaged(f"{line.strip()[:40]!r} is not a row of the table")
        mgw, mgb, mgd, egw, egb, egd, _ = _rodent_numbers(match["v"])
        rows.append(TraceRow(match["name"].strip(), mgw, egw, mgb, egb, mgd, egd))
    if started:
        raise _Damaged("the output stops inside the table")
    return ()


_WHITE_SIDE = re.compile(r"^(Final|Total) [Ee]valuation:?\s+(\S+) \(white side\)")
_RODENT_WHITE = re.compile(r"^From White's point of view:\s*(\S+) cp")


def _evaluation(trace_format: TraceFormatName, text: str) -> float | None:
    """The final evaluation for White, where the engine labels it so."""
    found: dict[str, float | None] = {}
    for line in text.splitlines():
        if trace_format == "rodent":
            match = _RODENT_WHITE.match(line.strip())
            if match:
                return _number(match[1], _UNIT[trace_format])
        else:
            match = _WHITE_SIDE.match(line.strip())
            if match:
                found[match[1]] = _number(match[2], _UNIT[trace_format])
    return found.get("Final", found.get("Total"))


def parse_eval_trace(
    trace_format: TraceFormatName, text: str, *, source: str, fen: str
) -> EvalTrace:
    """Read one ``eval`` printout.

    Raise ``EvalTraceUnavailableError`` without a table, and for a table that is
    cut short, lacks a row of the format or holds a value that is not a finite
    number in range: part of a trace is never returned as a trace.
    """
    try:
        rows = (
            _rodent_rows(text)
            if trace_format == "rodent"
            else _table_rows(trace_format, text, source)
        )
        evaluation = _evaluation(trace_format, text)
    except _Damaged as error:
        raise EvalTraceUnavailableError(
            f"{source} printed a damaged {trace_format} evaluation table: {error}"
        ) from error
    if not rows:
        raise EvalTraceUnavailableError(
            f"{source} printed no {trace_format} evaluation table for the eval command"
        )
    return EvalTrace(source=source, format=trace_format, fen=fen, rows=rows, evaluation=evaluation)


def _option_value(value: UciOptionValue) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def trace_options(
    profile_name: str,
    trace_format: TraceFormatName,
    extra: Mapping[str, UciOptionValue],
    declared: frozenset[str],
) -> dict[str, UciOptionValue]:
    """The format's defaults the engine declares, then the profile's ``[trace.options]``."""
    options = {
        name: value for name, value in FORMAT_OPTIONS[trace_format].items() if name in declared
    }
    for name, value in extra.items():
        if name not in declared:
            raise EngineConfigurationError(
                f"Engine profile {profile_name!r} sets trace option {name!r}, "
                "which the engine does not declare"
            )
        options[name] = value
    return options


_OPTION_NAME = re.compile(r"^option name (.+?) type ")


class _Capture:
    """One output stream of the engine, kept up to ``MAX_TRACE_BYTES``."""

    def __init__(self) -> None:
        self.data = bytearray()
        # Set when ``uciok`` is in ``data``, or at the end of the stream.
        self.handshake = asyncio.Event()
        self.has_uciok = False

    async def drain(self, stream: asyncio.StreamReader) -> None:
        """Read to the end of the stream; refuse more than the byte budget."""
        while chunk := await stream.read(_READ_CHUNK):
            if len(self.data) + len(chunk) > MAX_TRACE_BYTES:
                raise EvalTraceUnavailableError(
                    f"The trace engine printed more than {MAX_TRACE_BYTES} bytes"
                )
            self.data += chunk
            if not self.has_uciok and _UCIOK.search(self.data):
                self.has_uciok = True
                self.handshake.set()
        self.handshake.set()

    def text(self) -> str:
        return self.data.decode("utf-8", "replace")


_UCIOK = re.compile(rb"^[ \t]*uciok[ \t]*\r?\n", re.MULTILINE)
_READ_CHUNK = 16 * 1024


async def _converse(
    process: asyncio.subprocess.Process, out: _Capture, profile: EngineProfile, fen: str
) -> str:
    """Send the trace's commands; return the engine's ``id name``."""
    settings, stdin = profile.trace, process.stdin
    assert settings is not None and stdin is not None

    async def send(commands: list[str]) -> None:
        # An engine that has exited ends its output; the capture decides.
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            stdin.write(("\n".join(commands) + "\n").encode())
            await stdin.drain()

    await send(["uci"])
    await out.handshake.wait()
    if not out.has_uciok:
        raise EvalTraceUnavailableError("The trace engine exited before uciok")
    handshake = out.text().splitlines()
    names = [line[len("id name ") :].strip() for line in handshake if line.startswith("id name ")]
    if not names or not names[-1]:
        # The profile's name is the user's alias, not an engine and version.
        raise EvalTraceUnavailableError(
            f"The trace engine of profile {profile.name!r} gives no id name, "
            "so its trace has no source"
        )
    declared = frozenset(match[1] for line in handshake if (match := _OPTION_NAME.match(line)))
    options = trace_options(profile.name, settings.format, settings.options, declared)
    commands = [f"setoption name {n} value {_option_value(v)}" for n, v in options.items()]
    await send([*commands, f"position fen {fen}", "eval", "quit"])
    stdin.close()
    return names[-1]


async def stop_trace_process(process: asyncio.subprocess.Process) -> None:
    """Kill and reap the engine, within ``CLEANUP_TIMEOUT_S``."""
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
    # Close our pipe ends first: ``wait`` waits for them too, and unread output
    # or a child of the engine can keep them open.
    process._transport.close()  # type: ignore[attr-defined]
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(CLEANUP_TIMEOUT_S):
            await process.wait()


def _cwd(binary_path: str) -> str | None:
    """Engines such as Rodent V read data files relative to their own folder."""
    if os.sep in binary_path or (os.altsep is not None and os.altsep in binary_path):
        return str(Path(binary_path).parent)
    return None


async def read_eval_trace(
    profile: EngineProfile, board: chess.Board, *, timeout_s: float = TRACE_TIMEOUT_S
) -> EvalTrace:
    """Start the profile's engine, send ``eval`` on ``board`` and read its trace.

    Raises ``EvalTraceUnavailableError`` when the profile declares no trace, for
    a position the trace does not cover (variants, a side in check), and when
    the engine prints no whole table, more than ``MAX_TRACE_BYTES``, or no
    ``id name``; ``EngineConfigurationError`` for a trace option
    the engine does not declare; ``TimeoutError`` past ``timeout_s``.
    """
    settings = profile.trace
    if settings is None:
        raise EvalTraceUnavailableError(
            f"Engine profile {profile.name!r} declares no evaluation trace. "
            "Add a [trace] table naming its format, for an engine that prints one."
        )
    if profile.protocol != "uci":
        raise EvalTraceUnavailableError("Evaluation traces are read over UCI only")
    if type(board) is not chess.Board:
        raise EvalTraceUnavailableError(
            f"Evaluation traces cover standard chess, not {type(board).uci_variant}"
        )
    if board.is_check():
        raise EvalTraceUnavailableError("Engines print no evaluation trace with a side in check")
    try:
        process = await asyncio.create_subprocess_exec(
            profile.binary_path,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=_cwd(profile.binary_path),
        )
    except OSError as error:
        # A missing folder fails on ``cwd`` and names the folder, not the binary.
        raise EngineConfigurationError(
            f"Engine profile {profile.name!r} cannot start its trace engine "
            f"{profile.binary_path}: {error.strerror or error}"
        ) from error
    assert process.stdout is not None and process.stderr is not None
    out, err = _Capture(), _Capture()
    talk = asyncio.create_task(_converse(process, out, profile, board.fen()))
    tasks: list[asyncio.Task[object]] = [
        talk,
        asyncio.create_task(out.drain(process.stdout)),
        asyncio.create_task(err.drain(process.stderr)),
    ]
    try:
        async with asyncio.timeout(timeout_s):
            # Both streams are read from the start, so a full pipe never blocks
            # the engine, and the byte budget holds while it prints.
            await asyncio.gather(*tasks)
            await process.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await stop_trace_process(process)
    raw = err if settings.format in STDERR_FORMATS else out
    return parse_eval_trace(settings.format, raw.text(), source=talk.result(), fen=board.fen())
