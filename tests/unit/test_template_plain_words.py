"""Key-moment templates name moves as players write them and avoid engine jargon (#43)."""

from __future__ import annotations

import re
from typing import Any

import chess
import pytest
from chess_lesson_spec import Diagnosis

from spot64.chess.analysis.models import EngineAnalysis
from spot64.explanations.templates import provider
from spot64.learning.evidence.models import Evidence
from spot64.learning.exercises.sound_moves import sound_moves

# 1.e4 d5: White can take on d5.
BEFORE = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 2"
# 1.e4 d5 2.Nf3: Black can take on e4.
AFTER = "rnbqkbnr/ppp1pppp/8/3p4/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
UCI = re.compile(r"\b[a-h][1-8][a-h][1-8][qrbn]?\b")
JARGON = ("principal line", "net of exchanges", "incoming threat")


def _payload(**fields: Any) -> dict[str, Any]:
    return {"played_move": "Nf3", "before_fen": BEFORE, "after_fen": AFTER, **fields}


async def _explain(code: str, payload: dict[str, Any]) -> str:
    evidence = Evidence(
        evidence_id="e1",
        kind="motif",
        position_id="p1",
        engine_analysis_id="a1",
        claim="claim",
        payload=payload,
    )
    diagnosis = Diagnosis(primary=code, confidence=1, evidence_refs=["e1"])
    return (await provider.TemplateExplanationProvider().explain(diagnosis, [evidence])).text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("code", "fields", "expected"),
    [
        (
            "threat_processing.missed_capture",
            {"best_move": "e4d5", "captured_square": "d5", "captured_piece": "p"},
            "Instead of Nf3, exd5 captures the pawn on d5.",
        ),
        (
            "threat_processing.missed_check",
            {"best_move": "f1b5"},
            "You played Nf3. Look for Bb5+ instead",
        ),
        (
            "threat_processing.missed_direct_threat",
            {"threat_move": "d5e4", "threatened_square": "e4", "threatened_piece": "P"},
            "your opponent can play dxe4 to capture your pawn on e4.",
        ),
    ],
)
async def test_trusted_templates_name_moves_in_algebraic_notation(
    code: str, fields: dict[str, Any], expected: str
) -> None:
    text = await _explain(code, _payload(**fields))
    assert expected in text
    assert UCI.search(text) is None


@pytest.mark.asyncio
async def test_older_evidence_with_algebraic_moves_is_shown_as_stored() -> None:
    fields = {"best_move": "exd5", "captured_square": "d5", "captured_piece": "p"}
    text = await _explain("threat_processing.missed_capture", _payload(**fields))
    assert text == "Instead of Nf3, exd5 captures the pawn on d5."
    no_board = {k: v for k, v in _payload(**fields).items() if k != "before_fen"}
    assert "exd5" in await _explain("threat_processing.missed_capture", no_board)


@pytest.mark.parametrize(
    ("code", "fields", "expected"),
    [
        (
            "tactics.pin",
            {"pinning_move": "f1b5", "pinned_square": "d7", "pinned_piece": "p"},
            "Bb5",
        ),
        (
            "tactics.fork.knight",
            {"best_move": "g1f3", "fork_square": "f3", "targets": [{"piece": "p", "square": "d4"}]},
            "Playing Nf3 forks",
        ),
        (
            "tactics.overloaded_defender",
            {
                "defender_square": "d8",
                "defender_piece": "q",
                "defended_targets": [{"piece": "p", "square": "d5"}],
            },
            "Your queen on d8 has too much to defend: pawn on d5. After Nf3,",
        ),
        (
            "positional.king_safety_neglect",
            {"incoming_threat": "d5e4"},
            "After Nf3, your opponent's best line starts with dxe4, which exposes your king.",
        ),
    ],
)
def test_other_templates_avoid_engine_notation_and_jargon(
    code: str, fields: dict[str, Any], expected: str
) -> None:
    text = provider._TEMPLATES[code](_payload(**fields), code)
    assert expected in text
    assert UCI.search(text) is None
    assert not any(word in text for word in JARGON)


@pytest.mark.asyncio
async def test_a_won_piece_names_the_better_move_from_the_stored_engine_line() -> None:
    # #43: what the move loses, how, and what was better.
    fields = {"threat_move": "d5e4", "threatened_square": "e4", "threatened_piece": "P"}
    text = await _explain(
        "threat_processing.missed_direct_threat", _payload(fast_line=["e4d5", "d8d5"], **fields)
    )
    assert text.endswith("to capture your pawn on e4. A better move was exd5.")
    # No better move is named when the engine line is the played move, is not
    # legal before it, or is missing.
    for line in (["g1f3"], ["e2e4"], []):
        text = await _explain(
            "threat_processing.missed_direct_threat", _payload(fast_line=line, **fields)
        )
        assert "better move" not in text


def test_a_hanging_piece_names_the_better_move() -> None:
    # 1.e4 d5 2.Bc4?? dxc4 wins the bishop; the stored line starts with exd5.
    before = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 2"
    after = "rnbqkbnr/ppp1pppp/8/3p4/2B1P3/8/PPPP1PPP/RNBQK1NR b KQkq - 1 2"
    payload = {
        "played_move": "Bc4",
        "before_fen": before,
        "after_fen": after,
        "hanging_square": "c4",
        "hanging_piece": "B",
        "proving_line": ["d5c4"],
        "fast_line": ["e4d5"],
    }
    code = "board_awareness.hanging_piece"
    text = provider._TEMPLATES[code](payload, code)
    assert "your bishop on c4 and come out ahead after the captures. A better move was exd5." in (
        text
    )


@pytest.mark.asyncio
async def test_an_allowed_mate_names_a_move_that_avoids_it() -> None:
    from tests.unit.test_allowed_mate import CASES, CODE, evidence_for

    for case in CASES[:3]:
        board, evidence = evidence_for(case)
        proof = next(e for e in evidence if e.payload.get("blunder_type") == "allowed_mate")
        text = provider._TEMPLATES[CODE](proof.payload, CODE)
        better = board.san(chess.Move.from_uci(case["mate_source"][0]["pv"][0]))
        assert text.endswith(f"A better move was {better}.")
        assert "keeps your king safe" not in text
        # The named move does not allow the mate the played move allows.
        accepted = sound_moves(board, EngineAnalysis(raw_result=case["source"]), avoid_mate=True)
        assert better in {board.san(move) for move in accepted}
