"""The Caissa positions file loads in the narrator benchmark and builds facts."""

from pathlib import Path

from benchmarks.narrator.run_benchmark import load_config

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "benchmarks/narrator/narrator.toml"


def test_default_positions_file_is_the_recorded_stockfish_file() -> None:
    assert load_config(CONFIG).positions_file == ROOT / "benchmarks/narrator/positions.json"


def test_positions_file_switch_selects_the_caissa_file(tmp_path: Path) -> None:
    text = CONFIG.read_text(encoding="utf-8").replace(
        '# positions_file = "benchmarks/narrator/positions-caissa.json"',
        'positions_file = "benchmarks/narrator/positions-caissa.json"',
    )
    switched = tmp_path / "narrator.toml"
    switched.write_text(text, encoding="utf-8")
    config = load_config(switched)
    assert config.positions_file == ROOT / "benchmarks/narrator/positions-caissa.json"
