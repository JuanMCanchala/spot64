"""Direct and pooled searches respect the MultiPV limit on the wire."""

from pathlib import Path

import chess
import pytest

from spot64.providers.engine import EngineCapabilityError
from spot64.providers.stockfish.adapter import StockfishAdapter, StockfishConfig
from spot64.providers.stockfish.pool import PooledStockfishAdapter
from tests.support.engines import fake_uci_launcher


@pytest.mark.asyncio
@pytest.mark.parametrize("adapter_type", [StockfishAdapter, PooledStockfishAdapter])
async def test_engine_line_limit_and_legal_move_count(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    adapter_type: type[StockfishAdapter] | type[PooledStockfishAdapter],
) -> None:
    monkeypatch.setenv("FAKE_UCI_MULTIPV", "1")
    monkeypatch.setenv("FAKE_UCI_MULTIPV_MAX", "2")
    launcher, log = fake_uci_launcher(tmp_path, monkeypatch)
    adapter = adapter_type(StockfishConfig(binary_path=str(launcher)))
    one_legal_move = "k7/8/1K6/8/8/8/8/7R b - - 0 1"
    try:
        # The profile's option must fit even when fewer moves can be played.
        for fen in (chess.STARTING_FEN, one_legal_move):
            with pytest.raises(EngineCapabilityError, match="requested 4 .* supports at most 2"):
                await adapter.analyze_position(fen, nodes=100, multipv=4)
        assert "go" not in log.read_text(encoding="utf-8").split()

        for fen, requested, expected in (
            (chess.STARTING_FEN, 1, 1),
            (chess.STARTING_FEN, 2, 2),
            (one_legal_move, 2, 1),
        ):
            result = await adapter.analyze_position(fen, nodes=100, multipv=requested)
            assert result.config["multipv"] == requested
            assert [line["multipv"] for line in result.raw_result] == list(range(1, expected + 1))
    finally:
        if isinstance(adapter, PooledStockfishAdapter):
            await adapter.quit()
