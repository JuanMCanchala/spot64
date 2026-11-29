"""Evaluation traces: parsers, the profile declaration, the runner and the cross-check."""

from __future__ import annotations

import asyncio
import sys
import time
from dataclasses import replace
from pathlib import Path

import chess
import chess.variant
import pytest

from spot64.explanations.factors import GROUPS, evaluate_factors
from spot64.explanations.trace_check import (
    FactorSources,
    Skipped,
    collect,
    main,
    render_report,
    sign_disagreements,
)
from spot64.providers.engine import EngineCapabilityError, EngineConfigurationError
from spot64.providers.engine.config import (
    TraceFormatName,
    active_engine_profile,
    load_engine_profile,
)
from spot64.providers.engine.trace import (
    CLEANUP_TIMEOUT_S,
    MAX_TRACE_BYTES,
    EvalTrace,
    EvalTraceUnavailableError,
    TraceRow,
    parse_eval_trace,
    read_eval_trace,
)
from tests.support.engines import fake_trace_uci_launcher

TRACES = Path(__file__).resolve().parents[1] / "fixtures" / "engine_traces"
P1 = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
P2 = "2r3k1/5ppp/p3p3/1p1n4/3P4/P4N2/1P2RPPP/6K1 b - - 0 25"

# (fixture, format, row count, (row, total_mg, total_eg), evaluation for White)
CASES: list[tuple[Path, TraceFormatName, int, tuple[str, float, float | None], float | None]] = [
    (TRACES / "stockfish11-1.txt", "stockfish", 14, ("Threats", -0.33, -0.05), -0.44),
    (TRACES / "stockfish11-2.txt", "stockfish", 14, ("Pawns", -0.28, -0.23), -0.95),
    (TRACES / "fairy-stockfish14-1.txt", "stockfish", 15, ("King safety", 0.03, 0.05), -0.74),
    (TRACES / "fairy-stockfish14-2.txt", "stockfish", 15, ("Winnable", 0.0, 0.04), -0.77),
    (TRACES / "rodent-v1.2-1.txt", "rodent", 9, ("Threats", -0.31, -0.39), -0.28),
    (TRACES / "rodent-v1.2-2.txt", "rodent", 9, ("PST", -0.18, -0.54), -1.09),
    (TRACES / "stockfish2.1-1.txt", "stockfish", 14, ("Material, PST, Tempo", -0.23, -0.16), None),
    (TRACES / "stockfish2.1-2.txt", "stockfish", 14, ("Pawns", -0.35, -0.20), None),
    (TRACES / "stockfish8-1.txt", "stockfish", 13, ("Mobility", -0.08, -0.24), -0.35),
    (TRACES / "stockfish8-2.txt", "stockfish", 13, ("Knights", -0.33, -0.08), -0.77),
    (TRACES / "stockfish15.1-1.txt", "stockfish", 14, ("Winnable", 0.0, -0.11), -0.40),
    (TRACES / "stockfish15.1-2.txt", "stockfish", 14, ("Pawns", -0.14, -0.12), -0.37),
    (TRACES / "rubichess-1.txt", "rubichess", 11, ("King attacks", 0.06, 0.07), None),
    (TRACES / "rubichess-2.txt", "rubichess", 11, ("Pawns", -0.44, -0.22), None),
    (TRACES / "vajolet2-1.txt", "vajolet", 12, ("result", -0.249, -0.0308), None),
    (TRACES / "vajolet2-2.txt", "vajolet", 12, ("rooks", -0.284, -0.131), None),
    (TRACES / "laser-1.stderr.txt", "laser", 9, ("King Safety", 0.02, None), None),
    (TRACES / "laser-2.stderr.txt", "laser", 9, ("Pieces", -0.50, -0.32), None),
]


@pytest.mark.parametrize(
    ("path", "fmt", "count", "row", "evaluation"), CASES, ids=[case[0].name for case in CASES]
)
def test_parser_reads_each_fixture(
    path: Path,
    fmt: TraceFormatName,
    count: int,
    row: tuple[str, float, float | None],
    evaluation: float | None,
) -> None:
    trace = parse_eval_trace(fmt, path.read_text(), source="engine 1", fen=P1)
    assert len(trace.rows) == count
    found = next(r for r in trace.rows if r.name == row[0])
    assert found.total_mg == pytest.approx(row[1])
    if row[2] is None:
        assert found.total_eg is None
    else:
        assert found.total_eg == pytest.approx(row[2])
    assert trace.evaluation == (None if evaluation is None else pytest.approx(evaluation))
    assert set(trace.groups()) <= set(GROUPS)
    # Vajolet2 counts mobility inside each piece row: it has no Mobility row.
    assert {"Material", "King", "Threats"} <= set(trace.groups())


def test_stockfish11_rows_keep_both_sides_and_map_pieces() -> None:
    trace = parse_eval_trace(
        "stockfish", (TRACES / "stockfish11-1.txt").read_text(), source="sf", fen=P1
    )
    bishops = next(r for r in trace.rows if r.name == "Bishops")
    assert (bishops.white_mg, bishops.white_eg, bishops.black_mg, bishops.black_eg) == (
        -0.42,
        -0.96,
        -0.38,
        -1.14,
    )
    material = trace.rows[0]
    assert (material.white_mg, material.black_mg) == (None, None)
    pieces = trace.groups()["Pieces"]
    # Knights + Bishops + Rooks + Queens.
    assert pieces[0] == pytest.approx(0.05 - 0.04 + 0.0 + 0.0)
    assert pieces[1] == pytest.approx(-0.02 + 0.17 + 0.0 + 0.0)
    assert trace.groups()["Winnable"] == pytest.approx((0.0, -0.16))


def test_stockfish8_singular_bishop_row_joins_pieces() -> None:
    # Stockfish 8 prints "Bishop", not "Bishops".
    trace = parse_eval_trace(
        "stockfish", (TRACES / "stockfish8-1.txt").read_text(), source="sf", fen=P1
    )
    bishop = next(r for r in trace.rows if r.name == "Bishop")
    assert (bishop.total_mg, bishop.total_eg) == (-0.06, 0.0)
    # Knights 0.06 + Bishop -0.06 + Rooks 0 + Queens 0.
    assert trace.groups()["Pieces"] == pytest.approx((0.0, 0.0))


def test_rodent_values_are_converted_to_pawns() -> None:
    trace = parse_eval_trace(
        "rodent", (TRACES / "rodent-v1.2-1.txt").read_text(), source="r", fen=P1
    )
    pst = next(r for r in trace.rows if r.name == "PST")
    assert (pst.white_mg, pst.black_mg, pst.total_mg, pst.total_eg) == (-0.32, -0.06, -0.26, -0.45)
    # Material and PST both join the factor module's Material group.
    assert trace.groups()["Material"] == pytest.approx((-0.26, -0.45))


def test_output_without_a_table_is_a_capability_error() -> None:
    nnue_only = "id name Stockfish 16\nuciok\nNNUE evaluation        +0.25 (white side)\n"
    with pytest.raises(EvalTraceUnavailableError, match="no stockfish evaluation table"):
        parse_eval_trace("stockfish", nnue_only, source="Stockfish 16", fen=P1)
    assert issubclass(EvalTraceUnavailableError, EngineCapabilityError)
    assert EvalTraceUnavailableError.kind == "no_eval_trace"


def _cut_after(text: str, row: str) -> str:
    """The recording, stopped after the first line that starts with ``row``."""
    lines = text.splitlines(keepends=True)
    return "".join(lines[: next(i for i, x in enumerate(lines) if x.strip().startswith(row)) + 1])


def _recorded(name: str) -> str:
    return (TRACES / name).read_text()


SF11, SF15 = _recorded("stockfish11-2.txt"), _recorded("stockfish15.1-2.txt")
RODENT, RUBI = _recorded("rodent-v1.2-2.txt"), _recorded("rubichess-2.txt")
VAJOLET, LASER = _recorded("vajolet2-2.txt"), _recorded("laser-2.stderr.txt")
SF11_MOBILITY = next(line for line in SF11.splitlines(keepends=True) if "Mobility |" in line)

SF8 = _recorded("stockfish8-2.txt")
BOGUS = "       Bogus |  0.25 -0.24 |  0.53 -0.00 | -0.28 -0.23\n"


def _without(text: str, row: str) -> str:
    return "".join(x for x in text.splitlines(keepends=True) if not x.strip().startswith(row))


def _swapped(text: str, one: str, two: str) -> str:
    return text.replace(one, "@").replace(two, one).replace("@", two)


# (id, format, output)
DAMAGED: list[tuple[str, TraceFormatName, str]] = [
    ("stockfish cut after Pawns", "stockfish", _cut_after(SF11, "Pawns")),
    ("stockfish cut after Initiative", "stockfish", _cut_after(SF11, "Initiative")),
    ("stockfish 15.1 cut after Winnable", "stockfish", _cut_after(SF15, "|   Winnable")),
    ("stockfish cut in the total row", "stockfish", _cut_after(SF11, "Total |")[:-2]),
    ("stockfish header only", "stockfish", _cut_after(SF11, "Term")),
    ("rubichess cut after Total", "rubichess", _cut_after(RUBI, "Total")),
    ("vajolet cut after king safety", "vajolet", _cut_after(VAJOLET, "king safety")),
    ("rodent cut after PST", "rodent", _cut_after(RODENT, "PST")),
    ("laser cut after Pawns", "laser", _cut_after(LASER, "Pawns")),
    ("row missing", "stockfish", SF11.replace(SF11_MOBILITY, "")),
    ("row twice", "stockfish", SF11.replace(SF11_MOBILITY, SF11_MOBILITY * 2)),
    ("foreign line", "stockfish", SF11.replace(SF11_MOBILITY, "oops\n" + SF11_MOBILITY)),
    ("row cut", "stockfish", SF11.replace(SF11_MOBILITY, SF11_MOBILITY[:30] + "\n")),
    ("total missing", "stockfish", SF11.replace(SF11_MOBILITY, " Mobility | 0 0 | 0 0 | - -\n")),
    ("sides missing", "stockfish", SF11.replace(SF11_MOBILITY, " Mobility|- -|- -|-0.1 -0.1\n")),
    ("foreign row", "stockfish", SF11.replace(SF11_MOBILITY, BOGUS + SF11_MOBILITY)),
    ("rodent foreign row", "rodent", RODENT.replace("Mobility ", "Bogus 1 1 0 1 1 0 0\nMobility ")),
    ("rubichess foreign row", "rubichess", RUBI.replace("     Mobility |", BOGUS + " Mobility |")),
    ("Initiative missing", "stockfish", _without(SF11, "Initiative")),
    ("Winnable missing", "stockfish", _without(SF15, "|   Winnable")),
    (
        "Variant missing",
        "stockfish",
        _without(_recorded("fairy-stockfish14-2.txt"), "|    Variant"),
    ),
    (
        "Initiative of Stockfish 9 missing",
        "stockfish",
        _without(SF8, "none")
        .replace("Stockfish 8", "Stockfish 9")
        .replace("Bishop |", "Bishops |"),
    ),
    (
        "Unstoppable pawns missing",
        "stockfish",
        _without(_recorded("stockfish2.1-2.txt"), "Unstoppable pawns"),
    ),
    ("rubichess Tempo missing", "rubichess", _without(RUBI, "Tempo")),
    ("rubichess Endgame missing", "rubichess", _without(RUBI, "Endgame")),
    ("rows swapped", "laser", _swapped(LASER, "PSQT", "Mobility")),
    *(
        (f"{fmt} total cells", fmt, text.replace(cell, junk))
        for fmt, text, cell, junk in (
            ("stockfish", SF11, "Total |  ----  ---- |", "Total | junk junk |"),
            ("stockfish", SF15, "|      Total |  ----  ---- |", "|      Total |  1.00  1.00 |"),
            ("rubichess", RUBI, "Ph=191/256", "Ph=junk/256"),
            ("vajolet", VAJOLET, "result |              |", "result | junk |"),
        )
    ),
    ("one side missing", "stockfish", SF11.replace(SF11_MOBILITY, "Mobility|1 1|- -|1 1\n")),
    ("rodent row cut", "rodent", RODENT.replace("      -23      -22\n", "      -23\n")),
    ("rodent row missing", "rodent", RODENT.replace("Mobility ", "Other2 ")),
    *(
        (
            f"stockfish {value[:8]}",
            "stockfish",
            SF11.replace(SF11_MOBILITY, f"Mobility | 0 0 | 0 0 | {value} {value}\n"),
        )
        for value in ("inf", "nan", "-Infinity", "1e99", "1_0", "9" * 400, "2000.0")
    ),
    *(
        (f"rodent {value[:8]}", "rodent", RODENT.replace("-18      -61", f"{value} -61"))
        for value in ("nan", "9" * 400, "9" * 5000, "200000", "-")
    ),
    (
        "evaluation out of range",
        "stockfish",
        SF11.replace("Total evaluation: -0.95", "Total evaluation: inf"),
    ),
]


@pytest.mark.parametrize(
    ("fmt", "text"), [case[1:] for case in DAMAGED], ids=[case[0] for case in DAMAGED]
)
def test_damaged_output_is_skipped_by_the_cross_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fmt: TraceFormatName, text: str
) -> None:
    assert text not in (SF11, SF15, RODENT, RUBI, VAJOLET, LASER)
    output = tmp_path / "output.txt"
    output.write_text(text)
    stdout, stderr = (TRACES / "laser-2.stdout.txt", output) if fmt == "laser" else (output, None)
    launcher, _ = fake_trace_uci_launcher(tmp_path, monkeypatch, stdout, stderr)
    profile = load_engine_profile(_profile(tmp_path, launcher, f"[trace]\nformat = '{fmt}'\n"))
    sources, skipped = asyncio.run(collect(profile, [P2]))
    assert sources == []
    assert [s.fen for s in skipped] == [P2]
    assert f"damaged {fmt} evaluation table" in skipped[0].reason


# The tables of the Stockfish and Fairy-Stockfish releases without a recording,
# as their source prints them: (id name, rows; ``*`` for dashes on both sides).
_MIDDLE = "Rooks,Queens,Mobility,King safety,Threats"
SOURCE_LAYOUTS = [
    ("Stockfish 4 64", "M*,I*,Pawns*,Knights,Bishops,{},Passed pawns,Unstoppable pawns*,Space"),
    ("Stockfish 5 64", "M*,I*,Pawns*,Knights,Bishops,{},Passed pawns,Space"),
    ("Stockfish 6 64", "Material*,Imbalance*,Pawns*,Knights,Bishops,{},Passed pawns,Space"),
    (
        "Stockfish 9 64",
        "Material*,Imbalance*,Pawns*,Knights,Bishops,{},Passed pawns,Space,Initiative*",
    ),
    (
        "Stockfish 10 64",
        "Material*,Imbalance*,Initiative*,Pawns,Knights,Bishops,{},Passed,Space",
    ),
    ("Stockfish 12", "Material*,Imbalance*,Pawns,Knights,Bishops,{},Passed,Space,Winnable*"),
    (
        "Fairy-Stockfish 11.1",
        "Material*,Imbalance*,Pawns,Knights,Bishops,{},Passed,Space,Initiative*,Variant",
    ),
]


@pytest.mark.parametrize(("source", "rows"), SOURCE_LAYOUTS)
def test_the_layouts_of_unrecorded_releases_are_read(source: str, rows: str) -> None:
    names = rows.format(_MIDDLE).split(",")
    lines = ["Term | White | Black | Total ", " | MG EG | MG EG | MG EG "]
    for name in [*names, "Total*"]:
        side = "---- ----" if name.endswith("*") else "0.10 0.20"
        label = {"M*": "Material, PST, Tempo", "I*": "Material imbalance"}.get(name)
        lines.append(f"{label or name.rstrip('*')} | {side} | {side} | 0.00 0.00 ")
    trace = parse_eval_trace("stockfish", "\n".join(lines) + "\n", source=source, fen=P2)
    assert len(trace.rows) == len(names) + 1


def test_vajolet_shortcut_evaluation_has_no_table() -> None:
    text = _cut_after(VAJOLET, "-----") + "Eval:1.55\n"
    with pytest.raises(EvalTraceUnavailableError, match="printed no vajolet evaluation table"):
        parse_eval_trace("vajolet", text, source="v", fen=P2)


def test_vajolet_exponents_are_numbers() -> None:
    text = VAJOLET.replace("0.043 -0.0062", "0.043 -1e-04")
    assert text != VAJOLET
    trace = parse_eval_trace("vajolet", text, source="v", fen=P2)
    assert trace.groups()["Space"] == pytest.approx((0.043, -0.0001))


def _profile(tmp_path: Path, binary: Path | str, trace: str) -> Path:
    path = tmp_path / "engine.toml"
    path.write_text(
        f"[engine]\nname = 'tracer'\nbinary_path = '{binary}'\n{trace}", encoding="utf-8"
    )
    return path


def test_profile_declares_the_trace_and_defaults_to_none(tmp_path: Path) -> None:
    profile = load_engine_profile(
        _profile(tmp_path, "x", "[trace]\nformat = 'rubichess'\noptions = { Threads = 1 }\n")
    )
    assert profile.trace is not None
    assert profile.trace.format == "rubichess"
    assert dict(profile.trace.options) == {"Threads": 1}
    assert load_engine_profile(_profile(tmp_path, "x", "")).trace is None
    assert active_engine_profile().trace is None


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("[trace]\nformat = 'nnue'\n", "trace.format must be one of"),
        ("[trace]\n", "trace.format must be one of"),
        ("[trace]\nformat = 'laser'\nstream = 'stderr'\n", r"Unknown keys in \[trace\]"),
        ("[trace]\nformat = 'laser'\noptions = { X = 1.5 }\n", "trace.options.X must be"),
    ],
)
def test_profile_rejects_a_bad_trace_table(tmp_path: Path, body: str, message: str) -> None:
    with pytest.raises(EngineConfigurationError, match=message):
        load_engine_profile(_profile(tmp_path, "x", body))


def test_profile_without_a_trace_raises_without_starting_an_engine(tmp_path: Path) -> None:
    profile = load_engine_profile(_profile(tmp_path, tmp_path / "missing-engine", ""))
    with pytest.raises(EvalTraceUnavailableError, match="declares no evaluation trace"):
        asyncio.run(read_eval_trace(profile, chess.Board(P1)))


@pytest.mark.parametrize(
    "board",
    [
        chess.Board("rnbqkbnr/ppppp1pp/8/5p1Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2"),
        chess.variant.CrazyhouseBoard(),
    ],
    ids=["in-check", "variant"],
)
def test_positions_without_a_trace_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, board: chess.Board
) -> None:
    launcher, log = fake_trace_uci_launcher(tmp_path, monkeypatch, TRACES / "stockfish11-1.txt")
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    with pytest.raises(EvalTraceUnavailableError):
        asyncio.run(read_eval_trace(profile, board))
    assert not log.exists()


def test_runner_switches_nnue_off_where_declared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher, log = fake_trace_uci_launcher(
        tmp_path, monkeypatch, TRACES / "fairy-stockfish14-1.txt"
    )
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    trace = asyncio.run(read_eval_trace(profile, chess.Board(P1)))
    assert trace.source == "Fairy-Stockfish 14"
    assert trace.fen == chess.Board(P1).fen()
    assert trace.evaluation == pytest.approx(-0.74)
    commands = log.read_text().splitlines()
    assert commands == [
        "uci",
        "setoption name Use NNUE value false",
        f"position fen {chess.Board(P1).fen()}",
        "eval",
        "quit",
    ]


def test_runner_sends_no_option_the_engine_lacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher, log = fake_trace_uci_launcher(tmp_path, monkeypatch, TRACES / "stockfish11-2.txt")
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    trace = asyncio.run(read_eval_trace(profile, chess.Board(P2)))
    assert trace.source == "Stockfish 11 64 POPCNT"
    assert not any(line.startswith("setoption") for line in log.read_text().splitlines())


@pytest.mark.parametrize("missing", ["engine", "folder/engine"])
def test_runner_names_a_missing_binary(tmp_path: Path, missing: str) -> None:
    binary = tmp_path / missing
    profile = load_engine_profile(_profile(tmp_path, binary, "[trace]\nformat = 'stockfish'\n"))
    with pytest.raises(EngineConfigurationError, match="cannot start its trace engine") as error:
        asyncio.run(read_eval_trace(profile, chess.Board(P1)))
    assert str(binary) in str(error.value)


def test_runner_rejects_an_undeclared_trace_option(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher, _ = fake_trace_uci_launcher(tmp_path, monkeypatch, TRACES / "stockfish11-1.txt")
    profile = load_engine_profile(
        _profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\noptions = { Foo = 1 }\n")
    )
    with pytest.raises(EngineConfigurationError, match="trace option 'Foo'"):
        asyncio.run(read_eval_trace(profile, chess.Board(P1)))


def test_runner_reads_laser_from_standard_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher, _ = fake_trace_uci_launcher(
        tmp_path, monkeypatch, TRACES / "laser-1.stdout.txt", TRACES / "laser-1.stderr.txt"
    )
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'laser'\n"))
    trace = asyncio.run(read_eval_trace(profile, chess.Board(P1)))
    assert trace.source == "Laser 1.8 beta"
    assert trace.rows[-1].name == "Total"
    assert (trace.rows[-1].total_mg, trace.rows[-1].total_eg) == (-0.01, -0.23)


def test_runner_reports_an_engine_that_prints_no_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Rodent's output read as a Stockfish table: the profile names the wrong format.
    launcher, _ = fake_trace_uci_launcher(tmp_path, monkeypatch, TRACES / "rodent-v1.2-1.txt")
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    with pytest.raises(EvalTraceUnavailableError, match="Rodent V 1.2 AVX2 printed no"):
        asyncio.run(read_eval_trace(profile, chess.Board(P1)))


def test_runner_times_out_and_stops_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher, _ = fake_trace_uci_launcher(
        tmp_path, monkeypatch, TRACES / "stockfish11-1.txt", hang=True
    )
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    with pytest.raises(TimeoutError):
        asyncio.run(read_eval_trace(profile, chess.Board(P1), timeout_s=2.0))


@pytest.mark.parametrize("flood", ["handshake", "stdout", "stderr"])
def test_runner_stops_reading_at_the_byte_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flood: str
) -> None:
    launcher, log = fake_trace_uci_launcher(
        tmp_path, monkeypatch, TRACES / "stockfish11-2.txt", flood=flood
    )
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    sources, skipped = asyncio.run(collect(profile, [P2]))
    assert sources == []
    assert f"more than {MAX_TRACE_BYTES} bytes" in skipped[0].reason
    # The engine could not write its 8 MB: nobody read them.
    assert "flood done" not in log.read_text()


def test_runner_drains_standard_error_during_the_handshake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 200 KB overfill the pipe: an engine whose standard error nobody reads blocks.
    launcher, _ = fake_trace_uci_launcher(
        tmp_path, monkeypatch, TRACES / "stockfish11-2.txt", heavy_stderr=True
    )
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    trace = asyncio.run(read_eval_trace(profile, chess.Board(P2)))
    assert trace.evaluation == pytest.approx(-0.95)


def test_runner_reports_an_engine_that_exits_in_the_handshake(tmp_path: Path) -> None:
    engine = tmp_path / "engine.py"
    engine.write_text(f"#!{sys.executable}\nprint('id name Half 1.0')\n")
    engine.chmod(0o755)
    profile = load_engine_profile(_profile(tmp_path, engine, "[trace]\nformat = 'stockfish'\n"))
    with pytest.raises(EvalTraceUnavailableError, match="exited before uciok"):
        asyncio.run(read_eval_trace(profile, chess.Board(P2)))


@pytest.mark.parametrize("name", ["", "id name \n"])
def test_runner_refuses_a_trace_without_an_engine_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    output = tmp_path / "output.txt"
    output.write_text(SF11.replace("id name Stockfish 11 64 POPCNT\n", name))
    launcher, log = fake_trace_uci_launcher(tmp_path, monkeypatch, output)
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    sources, skipped = asyncio.run(collect(profile, [P2]))
    assert sources == []
    assert "gives no id name" in skipped[0].reason
    assert "eval" not in log.read_text().splitlines()


def test_cross_check_skips_a_position_where_the_engine_hangs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher, _ = fake_trace_uci_launcher(
        tmp_path, monkeypatch, TRACES / "stockfish11-2.txt", hang=True
    )
    profile = load_engine_profile(_profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n"))
    sources, skipped = asyncio.run(collect(profile, [P2], timeout_s=2.0))
    assert sources == []
    assert skipped == [Skipped(P2, "The trace engine did not answer in time")]


def test_cleanup_is_bounded_when_a_child_of_the_engine_holds_the_pipes(tmp_path: Path) -> None:
    # The engine's own child inherits its pipes and outlives it.
    engine = tmp_path / "engine.py"
    engine.write_text(
        f"#!{sys.executable}\nimport subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\n"
        "time.sleep(20)\n"
    )
    engine.chmod(0o755)
    profile = load_engine_profile(_profile(tmp_path, engine, "[trace]\nformat = 'stockfish'\n"))
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        asyncio.run(read_eval_trace(profile, chess.Board(P2), timeout_s=1.0))
    assert time.monotonic() - started < 1.0 + CLEANUP_TIMEOUT_S + 5.0


def _trace(fen: str, groups: dict[str, tuple[float, float | None]]) -> EvalTrace:
    rows = tuple(
        TraceRow(name.lower(), None, None, None, None, mg, eg) for name, (mg, eg) in groups.items()
    )
    return EvalTrace(source="Engine 1.0", format="stockfish", fen=fen, rows=rows, evaluation=None)


def test_sign_disagreements_compare_each_group_and_phase() -> None:
    report = evaluate_factors(P2)
    mobility = report.groups["Mobility"]
    assert mobility.net_mg < 0 and mobility.net_eg < 0
    trace = _trace(
        report.fen,
        {
            # Opposite in the middle game only.
            "Mobility": (0.40, -0.20),
            # Below the epsilon: no sign, never a disagreement.
            "Space": (0.01, 0.01),
            # A missing end-game value is skipped.
            "King safety": (0.0, None),
        },
    )
    found = sign_disagreements(report, trace)
    assert [(d.group, d.phase, d.trace) for d in found] == [("Mobility", "middle game", 0.40)]
    assert found[0].source == "Engine 1.0"
    assert found[0].module == pytest.approx(mobility.net_mg / 206)


def test_winnable_row_is_compared_with_the_scale_factor() -> None:
    # The bonus is +0.28 pawns. Stockfish 15.1 prints Winnable -2.22 here, scale factor included.
    report = evaluate_factors("r3k1r1/pbpp1pbp/1p2p2p/2Q5/2P1P3/2P4N/PP3PPP/RN3RK1 b q - 0 13")
    winnable = report.groups["Winnable"].net_eg
    assert report.scale_factor < 64
    scaled = report.end_game * report.scale_factor / 64 - (report.end_game - winnable)
    assert winnable > 0.05 * 206 and scaled < -0.05 * 206

    # Stockfish 12 to 15.1 and Fairy-Stockfish: the row includes the scale factor.
    assert sign_disagreements(report, _trace(report.fen, {"Winnable": (0.0, -2.22)})) == []
    (found,) = sign_disagreements(report, _trace(report.fen, {"Winnable": (0.0, 0.5)}))
    assert (found.group, found.phase) == ("Winnable", "end game")
    assert found.module == pytest.approx(scaled / 206)

    # Stockfish 11: the row leaves the scale factor out.
    assert sign_disagreements(report, _trace(report.fen, {"Initiative": (0.0, 0.5)})) == []
    (found,) = sign_disagreements(report, _trace(report.fen, {"Initiative": (0.0, -0.5)}))
    assert found.module == pytest.approx(winnable / 206)


@pytest.mark.parametrize(
    ("source", "factor"),
    [
        # Printed in pawns of 361 units; the factor module's pawn is 206.
        ("Stockfish 15.1", 361 / 206),
        # Printed in the engine's own end-game pawn.
        ("Stockfish 15", 1.0),
        ("Stockfish 11 64 POPCNT", 1.0),
        ("Fairy-Stockfish 14", 1.0),
    ],
)
def test_stockfish_15_1_trace_is_converted_to_the_module_pawn(source: str, factor: float) -> None:
    report = evaluate_factors(P2)
    trace = replace(_trace(report.fen, {"Mobility": (0.04, 0.40)}), source=source)
    found = {d.phase: d.trace for d in sign_disagreements(report, trace)}
    # 0.04 printed pawns is 0.07 module pawns for 15.1: over the limit only there.
    expected = {"end game": pytest.approx(0.40 * factor)}
    if factor > 1:
        expected["middle game"] = pytest.approx(0.04 * factor)
    assert found == expected

    text = render_report([FactorSources(report, (trace,))])
    assert "- Unit of the factor module: pawns of 206 internal units\n" in text
    converted = "converted from printed pawns of 361 units to the factor module's pawns"
    unit = converted if factor > 1 else "the engine's own pawns, not converted"
    assert f"- Unit of {source}: {unit}\n" in text


def _winnable_check(fen: str, sign: int) -> list[float]:
    """Disagreeing module end games for a Winnable row of that sign (1 pawn)."""
    report = evaluate_factors(fen)
    found = sign_disagreements(report, _trace(report.fen, {"Winnable": (0.0, float(sign))}))
    return [d.module for d in found]


@pytest.mark.parametrize(
    ("fen", "scale", "scaled"),
    [
        # A middle game with the scale factor 43.
        ("r3k1r1/pbpp1pbp/1p2p2p/2Q5/2P1P3/2P4N/PP3PPP/RN3RK1 b q - 0 13", 43, -3.463),
        # An end game with opposite-colored bishops.
        ("4k3/7p/4b3/8/8/2B5/P1P5/4K3 w - - 0 1", 30, -0.613),
        # A bishop and no pawns: scale 0. The scaled end game is 0, and the
        # Winnable row is minus the end game before the bonus, not 0.
        ("4k3/8/8/8/8/2B5/8/4K3 w - - 0 1", 0, -4.723),
    ],
)
def test_scaled_winnable_changes_sign_with_the_colors(fen: str, scale: int, scaled: float) -> None:
    mirrored = chess.Board(fen).mirror().fen()
    for position, value in ((fen, scaled), (mirrored, -scaled)):
        assert evaluate_factors(position).scale_factor == scale
        sign = 1 if value > 0 else -1
        assert _winnable_check(position, sign) == []
        assert _winnable_check(position, -sign) == [pytest.approx(value, abs=0.001)]


def test_report_lists_disagreements_and_skips() -> None:
    report = evaluate_factors(P2)
    agreeing = evaluate_factors(P1)
    sources = [
        FactorSources(report, (_trace(report.fen, {"Mobility": (0.40, 0.40)}),)),
        FactorSources(agreeing, (_trace(agreeing.fen, {}),)),
    ]
    text = render_report(sources)
    assert "- Positions compared: 2" in text
    assert "- Positions with a disagreement: 1" in text
    assert f"| `{report.fen}` | Engine 1.0 | Mobility | middle game |" in text
    assert f"| `{report.fen}` | Engine 1.0 | Mobility | end game |" in text
    assert "No group disagrees" in render_report(sources[1:])


def test_report_names_the_groups_a_trace_does_not_print() -> None:
    trace = parse_eval_trace("laser", LASER, source="Laser 1.8 beta", fen=P2)
    text = render_report([FactorSources(evaluate_factors(P2), (trace,))])
    assert (
        "- Not in the trace of Laser 1.8 beta, so not compared: "
        "Passed pawns, Space, King (end game), Winnable\n"
    ) in text


def test_report_command_runs_the_engine_double(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    launcher, _ = fake_trace_uci_launcher(tmp_path, monkeypatch, TRACES / "stockfish11-1.txt")
    profile = _profile(tmp_path, launcher, "[trace]\nformat = 'stockfish'\n")
    fens = tmp_path / "fens.txt"
    check = "rnbqkbnr/ppppp1pp/8/5p1Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2"
    fens.write_text(f"# positions\n{P1}\n\n{check}\n", encoding="utf-8")
    assert main(["--profile", str(profile), "--fens", str(fens)]) == 0
    out = capsys.readouterr().out
    assert "- Trace sources: Stockfish 11 64 POPCNT" in out
    assert "- Positions compared: 1" in out
    assert f"- `{check}`: Engines print no evaluation trace with a side in check" in out
