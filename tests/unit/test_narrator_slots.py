"""Slot narration: the model writes prose, code writes every chess token.

A claim on the slot path passes only if every slot names a fact listed for its
evidence item and the prose outside the slots holds no chess content. The
rendered text holds the code-rendered slot values.
"""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Mapping
from typing import Any

import chess
import pytest
from chess_lesson_spec import Diagnosis, ExplanationClaim

from spot64.explanations import assembly
from spot64.explanations.assembly import resolve_explanation
from spot64.explanations.board_lines import (
    COMPARISON_EVIDENCE_ID,
    board_slot_catalogue,
    board_slot_grounding,
)
from spot64.explanations.facts import build_narrator_facts
from spot64.explanations.slots import (
    CHESS_PROSE,
    Slot,
    SlotCatalogue,
    lesson_slot_catalogue,
    numbered_san,
    slot_names,
)
from spot64.explanations.validator import (
    REJECTION_REASONS,
    GroundedExplanationContext,
    GroundedExplanationValidationError,
    validate_generated_explanation,
)
from spot64.learning.evidence.models import Evidence
from spot64.providers.llm import ExplanationRequest, GeneratedExplanation
from tests.unit.test_board_lines import POSITIONS
from tests.unit.test_board_lines import _facts as _board_facts
from tests.unit.test_claim_text_grounding import ADVERSARIAL, CORRECT
from tests.unit.test_narrator_facts import _FEN, _missed_capture


def _context() -> tuple[GroundedExplanationContext, str]:
    diagnosis, evidence = _missed_capture()
    facts = build_narrator_facts(diagnosis, evidence, _FEN)
    return assembly._grounding_context(facts, evidence, _FEN), facts.evidence[0].evidence_id


def _claim(text: str, evidence_ref: str, line: tuple[str, ...] = ()) -> ExplanationClaim:
    return ExplanationClaim(text=text, evidence_ref=evidence_ref, line=line, disclosure_level=1)


def _render(text: str, line: tuple[str, ...] = ()) -> str:
    context, evidence_id = _context()
    explanation = validate_generated_explanation(
        GeneratedExplanation(claims=(_claim(text, evidence_id, line),)), context
    )
    return explanation.text


def _reason(text: str, context: GroundedExplanationContext | None = None) -> str:
    if context is None:
        context, evidence_id = _context()
    else:
        evidence_id = context.evidence[0].evidence_id
    with pytest.raises(GroundedExplanationValidationError) as raised:
        validate_generated_explanation(
            GeneratedExplanation(claims=(_claim(text, evidence_id),)), context
        )
    assert raised.value.reason in REJECTION_REASONS
    return raised.value.reason


@pytest.mark.parametrize("separator", [" ", ", then ", " followed by ", " → ", "; ", ". ", " / "])
def test_bare_ply_slots_cannot_recreate_a_variation_in_coaching_prose(separator: str) -> None:
    assert _reason(separator.join(("{move:L1:1}", "{move:L1:2}"))) == "unsupported_claim"


def test_bare_moves_in_separate_claims_still_form_a_variation() -> None:
    context, evidence_id = _context()
    generated = GeneratedExplanation(
        claims=tuple(_claim(f"{{move:L1:{ply}}}.", evidence_id) for ply in (1, 2))
    )
    with pytest.raises(GroundedExplanationValidationError, match="lists moves"):
        validate_generated_explanation(generated, context)


def test_a_fact_on_another_ply_does_not_explain_a_move_list() -> None:
    assert _reason("Consider {move:L1:1}, then {move:L1:2}. Later {capture:L1:3}.") == (
        "unsupported_claim"
    )


@pytest.mark.parametrize(
    "texts",
    [
        ["{move:line-1:1}; in reply {move:line-1:2}; and then {move:line-1:3}."],
        ["{first:line-1}, then {move:line-1:2}."],
        ["{line:line-1}.", "In reply, consider {move:line-1:2}."],
    ],
)
def test_board_move_lists_are_recognised_from_the_cited_plies(texts: list[str]) -> None:
    context = board_slot_grounding(_board_facts("king_pawn", 3))
    generated = GeneratedExplanation(claims=tuple(_claim(text, "line-1") for text in texts))
    with pytest.raises(GroundedExplanationValidationError, match="lists moves"):
        validate_generated_explanation(generated, context)


def test_an_illustrative_move_can_be_followed_by_an_explained_reply() -> None:
    context, evidence_id = _context()
    assert context.slots is not None
    slots = context.slots.slots_for(evidence_id)
    reply = next(name for name in slots if name.startswith("capture:L") and name.endswith(":2"))
    line_id = reply.split(":")[1]
    rendered = _render(f"Consider {{move:{line_id}:1}}. In reply, {{{reply}}}.")
    assert slots[reply].value in rendered
    named_reply = _render(f"In {{line:{line_id}}}, consider {{move:{line_id}:2}}: {{{reply}}}.")
    assert slots[reply].value in named_reply


def test_the_catalogue_renders_values_from_the_facts() -> None:
    context, evidence_id = _context()
    assert context.slots is not None
    values = {name: slot.value for name, slot in context.slots.slots_for(evidence_id).items()}
    assert values["played"] == "Nf3"
    assert values["best"] == "Bxg5"
    assert values["capture:best"] == "Bxg5 captures the black queen on g5"
    assert values["mistake"] == "Missed capture"
    assert values["eval_before"] == "+8.50 pawns"
    assert values["eval_after"] == "-0.40 pawns"
    assert values["eval_diff"] == "8.90 pawns"
    line_values = [value for name, value in values.items() if name.startswith("line:")]
    assert "the continuation after 3.Bxg5" in line_values
    assert "the continuation after 3.Nf3" in line_values


@pytest.mark.parametrize(
    ("text", "rendered"),
    [
        (
            "You played {played}, but {capture:best}.",
            "You played Nf3, but Bxg5 captures the black queen on g5.",
        ),
        (
            "The evaluation went from {eval_before} to {eval_after}.",
            "The evaluation went from +8.50 pawns to -0.40 pawns.",
        ),
        ("{played} cost you {eval_diff}.", "Nf3 cost you 8.90 pawns."),
        ("{mistake}: look for {best} next time.", "Missed capture: look for Bxg5 next time."),
        ("{piece:1} was there for you.", "The black queen on g5 was there for you."),
        ("Slow down and compare forcing moves.", "Slow down and compare forcing moves."),
    ],
)
def test_valid_slots_render(text: str, rendered: str) -> None:
    assert _render(text) == rendered


def test_rendered_claims_keep_their_contract_fields() -> None:
    context, evidence_id = _context()
    explanation = validate_generated_explanation(
        GeneratedExplanation(
            claims=(
                _claim("You played {played}.", evidence_id, ("g1f3",)),
                _claim("{best} was stronger.", evidence_id),
            )
        ),
        context,
    )
    assert explanation.text == "You played Nf3. Bxg5 was stronger."
    assert [claim.text for claim in explanation.claims] == ["You played Nf3.", "Bxg5 was stronger."]
    assert explanation.claims[0].line == ("g1f3",)
    assert explanation.claims[0].evidence_ref == evidence_id


@pytest.mark.parametrize(
    ("supplied", "expected"),
    [
        ((), ("g1f3", "g5g2")),
        (("g1f3",), ("g1f3", "g5g2")),
        (("g1f3", "g5g2"), ("g1f3", "g5g2")),
        (("g1f3", "g5g2", "h1g1"), ("g1f3", "g5g2", "h1g1")),
        (("g1f3", "g5g6"), ("g1f3", "g5g2")),
    ],
)
def test_citation_reaches_the_explained_reply(
    supplied: tuple[str, ...], expected: tuple[str, ...]
) -> None:
    context, evidence_id = _context()
    claim = _claim("After {move:L2:1}, {capture:L2:2}.", evidence_id, supplied)
    result = validate_generated_explanation(GeneratedExplanation(claims=(claim,)), context)
    assert result.claims[0].line == expected


@pytest.mark.parametrize(
    "text",
    [
        "{eval:line-1}. {first:line-2} scores {diff:line-2}.",
        "{first:line-2} scores {diff:line-2}. {eval:line-1}.",
        "{label:line-1}: {eval:line-1}. Consider {first:line-2}.",
        "{label:line-1} scores {eval:line-1}. Consider {first:line-2}.",
        "{label:line-2} scores {eval:line-2} and starts with {first:line-2}.",
        "{label:line-2} scores {eval:line-2}. Its first move is {first:line-2}.",
        "{label:line-1} scores {eval:line-1}; consider {first:line-2}.",
        "{label:line-1} scores {eval:line-1}. Another option is {first:line-2}.",
    ],
)
def test_comparison_keeps_the_supplied_candidate_when_both_are_cited(text: str) -> None:
    facts = _board_facts("start", 3)
    supplied = facts.lines[1].uci[:1]
    claim = _claim(text, COMPARISON_EVIDENCE_ID, supplied)
    result = validate_generated_explanation(
        GeneratedExplanation(claims=(claim,)), board_slot_grounding(facts)
    )
    assert result.claims[0].line == supplied


@pytest.mark.parametrize(
    "text",
    [
        "{label:line-1} scores {eval:line-1} and starts with {first:line-2}.",
        "{label:line-1} scores {eval:line-2}.",
        "{first:line-2} scores {eval:line-1}.",
        "{label:line-1} scores {eval:line-1}. Its first move is {first:line-2}.",
        "{label:line-1} scores {eval:line-1}; it starts with {first:line-2}.",
        "{label:line-1} scores {eval:line-1}. In that variation, consider {first:line-2}.",
        "{label:line-1} scores {eval:line-1}. Consider {first:line-2} as its first move.",
    ],
)
def test_score_and_move_with_a_shared_subject_need_the_same_candidate(text: str) -> None:
    facts = _board_facts("start", 3)
    claim = _claim(text, COMPARISON_EVIDENCE_ID, facts.lines[1].uci[:1])
    with pytest.raises(GroundedExplanationValidationError, match="different variations"):
        validate_generated_explanation(
            GeneratedExplanation(claims=(claim,)), board_slot_grounding(facts)
        )


@pytest.mark.parametrize("combined", [True, False])
@pytest.mark.parametrize("bridge", ["", " Look again."])
def test_candidate_subject_carries_across_claims(combined: bool, bridge: str) -> None:
    facts = _board_facts("start", 3)
    first, second = facts.lines[:2]
    ref = COMPARISON_EVIDENCE_ID if combined else first.line_id
    opening = _claim("{label:line-1} scores {eval:line-1}." + bridge, ref, first.uci[:1])
    context = board_slot_grounding(facts)
    for line, words, valid in (
        (second, "Its first move is {first:line-2}.", False),
        (first, "Its first move is {first:line-1}.", True),
        (second, "Another option is {first:line-2}.", True),
        (second, "{label:line-2} starts with {first:line-2} and scores {diff:line-2}.", True),
        (second, "{label:line-2} scores {eval:line-2} and starts with {first:line-2}.", True),
    ):
        ref = COMPARISON_EVIDENCE_ID if combined else line.line_id
        following = _claim(words, ref, line.uci[:1])
        pair = GeneratedExplanation(claims=(opening, following))
        if valid:
            result = validate_generated_explanation(pair, context)
            assert [claim.line for claim in result.claims] == [first.uci[:1], line.uci[:1]]
        else:
            with pytest.raises(GroundedExplanationValidationError, match="different variations"):
                validate_generated_explanation(pair, context)


@pytest.mark.parametrize("split", [True, False])
@pytest.mark.parametrize(
    "annotation", ["({eval:line-2})", "{eval:line-2}", "({diff:line-2})", "({eval:line-2} pawns)"]
)
def test_unlabelled_score_keeps_the_preceding_named_subject(split: bool, annotation: str) -> None:
    facts = _board_facts("start", 3)
    first, second = facts.lines[:2]
    score = "{label:line-1} scores {eval:line-1}. " + annotation + "."
    context = board_slot_grounding(facts)
    for line in (first, second):
        move = f"Its first move is {{first:{line.line_id}}}."
        if split:
            claims = (
                _claim(score, COMPARISON_EVIDENCE_ID, second.uci[:1]),
                _claim(move, COMPARISON_EVIDENCE_ID, line.uci[:1]),
            )
        else:
            claims = (_claim(f"{score} {move}", COMPARISON_EVIDENCE_ID, line.uci[:1]),)
        generated = GeneratedExplanation(claims=claims)
        if line is first:
            result = validate_generated_explanation(generated, context)
            assert all(claim.line == first.uci[:1] for claim in result.claims)
        else:
            with pytest.raises(GroundedExplanationValidationError, match="different variations"):
                validate_generated_explanation(generated, context)


@pytest.mark.parametrize(
    "text",
    [
        "{nonsense} was the best move.",
        "{best_move} was the best move.",
        "{line:L9} is the line.",
        "{move:L1:9} follows.",
        "{Played} was the mistake.",
        "You played {played.",
        "You played {played}} there.",
        "You played {} there.",
    ],
)
def test_an_unknown_or_malformed_slot_rejects(text: str) -> None:
    assert _reason(text) == "unknown_slot"


def test_a_slot_of_another_evidence_item_rejects() -> None:
    context, evidence_id = _context()
    assert context.slots is not None
    other = dict(context.slots.slots_for(evidence_id))
    foreign = {"material_gain": other.pop("material_gain")}
    slots = SlotCatalogue(by_evidence={evidence_id: other, "ev_other": foreign})
    assert _reason("That left {material_gain}.", dataclasses.replace(context, slots=slots)) == (
        "slot_not_in_evidence"
    )


@pytest.mark.parametrize(
    "text",
    [
        # Raw squares, moves (SAN, UCI, castling), move numbers.
        "Your move left g5 alone.",
        "You played {played}; Bxg5 was better.",
        "You played {played}; c1g5 was better.",
        "Castling with O-O was safer.",
        # Pieces, piece-on-square, colours.
        "Your bishop could have helped.",
        "The queen was loose after {played}.",
        "{best} lets White keep the extra piece.",
        "Black is in trouble after {played}.",
        # Evaluations and mate counts.
        "{played} costs 8.9 pawns.",
        "The position is +150 cp.",
        "{best} leads to mate in 2.",
        # Check, mate, capture, tactic, threat and material words.
        "{best} gives check.",
        "{best} is checkmate.",
        "{best} takes everything.",
        # "captures", "threat" and "attack" are facts of this position (a capture
        # slot, threat slots, a king attack factor) and can pass the vocabulary rule.
        "{best} is a fork.",
        "{best} sets up a pin.",
        "Your piece was hanging.",
        "{best} wins material.",
        "You lose time after {played}.",
        "You were ahead before {played}.",
        "The game is equal after {played}.",
        "Open the f-file next time.",
    ],
)
def test_chess_content_in_the_prose_rejects(text: str) -> None:
    assert _reason(text) == "chess_token_outside_slot"


@pytest.mark.parametrize(
    ("text", "_"),
    [(text, reason) for _, text, reason in ADVERSARIAL]
    + [(text, "correct") for _, text in CORRECT],
)
def test_every_free_prose_grammar_text_is_rejected_on_the_slot_path(text: str, _: str) -> None:
    """The grammar suites written as free prose cannot pass a slot claim."""
    if not CHESS_PROSE.search(text):
        pytest.fail(f"free prose without chess content: {text!r}")
    assert _reason(text) == "chess_token_outside_slot"


# --- Fuzzed positions ----------------------------------------------------------------


class _Provider:
    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[ExplanationRequest] = []

    async def generate(self, request: ExplanationRequest) -> GeneratedExplanation:
        self.requests.append(request)
        return GeneratedExplanation(claims=(_claim(self.text, "ev_fuzz"),))


def _random_line(board: chess.Board, rng: random.Random, plies: int) -> list[str]:
    replay = board.copy(stack=False)
    line = []
    for _ in range(plies):
        moves = list(replay.legal_moves)
        if not moves:
            break
        move = rng.choice(moves)
        line.append(move.uci())
        replay.push(move)
    return line


def _fuzzed_position(rng: random.Random) -> tuple[Diagnosis, Evidence, str] | None:
    board = chess.Board()
    for _ in range(rng.randrange(0, 80)):
        moves = list(board.legal_moves)
        if not moves:
            return None
        board.push(rng.choice(moves))
    moves = list(board.legal_moves)
    if len(moves) < 2:
        return None
    played, best = rng.sample(moves, 2)
    after = board.copy(stack=False)
    after.push(played)
    fast_line = [best.uci(), *_random_line(_pushed(board, best), rng, rng.randrange(0, 10))]
    payload: dict[str, Any] = {
        "played_move": board.san(played),
        "before_fen": board.fen(),
        "after_fen": after.fen(),
        "best_move": best.uci(),
        "fast_line": fast_line,
        "fast_score_cp": rng.randrange(-900, 900),
        "reply_score_cp": rng.randrange(-900, 900),
        "swing_cp": rng.randrange(0, 900),
    }
    focused = _random_line(after, rng, rng.randrange(0, 10))
    if focused:
        payload["focused_multipv"] = [{"pv": focused, "score_mate": rng.choice([-3, 2])}]
    evidence = Evidence(
        evidence_id="ev_fuzz",
        kind="fixture",
        position_id="pos_fuzz",
        engine_analysis_id="ea_fuzz",
        claim="fuzzed evidence",
        payload=payload,
    )
    diagnosis = Diagnosis(
        primary="threat_processing.missed_check", confidence=0.9, evidence_refs=["ev_fuzz"]
    )
    return diagnosis, evidence, board.fen()


def _pushed(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def _render_each_slot(
    context: GroundedExplanationContext,
    evidence_id: str,
    slots: Mapping[str, Slot],
    line: tuple[str, ...] = (),
) -> str:
    # Every slot can render, but a single narration may not enumerate a PV.
    by_group_and_ply: dict[tuple[str | None, int], list[str]] = {}
    for name, slot in slots.items():
        ply = int(name.rsplit(":", 1)[1]) if name.startswith("move:") else 1
        by_group_and_ply.setdefault((slot.group, ply), []).append(name)
    rendered = []
    for names in by_group_and_ply.values():
        text = " ".join(f"Consider {{{name}}}." for name in names)
        assert slot_names(text) == names
        generated = GeneratedExplanation(claims=(_claim(text, evidence_id, line),))
        rendered.append(validate_generated_explanation(generated, context).text)
    return " ".join(rendered)


@pytest.mark.asyncio
async def test_slots_render_and_the_template_floor_holds_on_3000_fuzzed_positions() -> None:
    rng = random.Random(386)
    checked = 0
    while checked < 3000:
        fuzzed = _fuzzed_position(rng)
        if fuzzed is None:
            continue
        diagnosis, evidence, fen = fuzzed
        facts = build_narrator_facts(diagnosis, [evidence], fen)
        catalogue = lesson_slot_catalogue(facts)
        slots = catalogue.slots_for("ev_fuzz")
        context = assembly._grounding_context(facts, [evidence], fen)
        rendered = _render_each_slot(context, "ev_fuzz", slots)
        assert "{" not in rendered and "}" not in rendered
        for slot in slots.values():
            assert slot.value
            assert slot.value.lower() in rendered.lower()
        if True:
            template = await resolve_explanation(diagnosis, [evidence], fen, environment={})
            provider = _Provider(f"{slots['played'].value} was the mistake.")
            explanation = await resolve_explanation(
                diagnosis, [evidence], fen, local_provider=provider, environment={}
            )
            assert explanation == template
            assert len(provider.requests) == 1
        checked += 1


# --- Analysis Board ------------------------------------------------------------------


@pytest.mark.parametrize("position", sorted(POSITIONS))
def test_every_board_slot_renders_on_every_recorded_position(position: str) -> None:
    facts = _board_facts(position, 3)
    context = board_slot_grounding(facts)
    assert context.slots is not None
    for evidence_id, slots in context.slots.by_evidence.items():
        line = facts.lines[0].uci[:1] if evidence_id == COMPARISON_EVIDENCE_ID else ()
        rendered = _render_each_slot(context, evidence_id, slots, line)
        assert "{" not in rendered
        for slot in slots.values():
            assert slot.value.lower() in rendered.lower()
    by_line = context.slots.slots_for("line-1")
    assert by_line["label:line-1"].value == "line 1"
    assert by_line["first:line-1"].value == numbered_san(
        chess.Board(facts.position.fen), facts.lines[0].uci[:1]
    )
    assert "line:line-2" not in by_line


@pytest.mark.parametrize("count", [1, 2, 4])
def test_the_board_slot_list_names_the_comparison_lines_instead_of_repeating_them(
    count: int,
) -> None:
    facts = _board_facts("king_pawn", count)
    catalogue = board_slot_catalogue(facts)
    prompt = catalogue.prompt()
    line_ids = [line.line_id for line in facts.lines]
    for line_id in line_ids:
        for slot in catalogue.slots_for(line_id).values():
            if slot.name not in catalogue.shared:
                assert prompt.count(f"{{{slot.name}}} = ") <= 1
    reference = f'evidence_ref "{COMPARISON_EVIDENCE_ID}"'
    if count == 1:
        assert reference not in prompt
        assert COMPARISON_EVIDENCE_ID not in catalogue.by_evidence
    else:
        assert catalogue.combined[COMPARISON_EVIDENCE_ID] == tuple(line_ids)
        assert f"{reference}; lines {', '.join(line_ids)}:" in prompt.splitlines()
        # The comparison item still accepts every line's slots.
        comparison = catalogue.slots_for(COMPARISON_EVIDENCE_ID)
        for line_id in line_ids:
            assert catalogue.slots_for(line_id).items() <= comparison.items()
