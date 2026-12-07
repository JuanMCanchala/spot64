"""Analysis Board line facts, template and grounding on recorded Stockfish 18 lines."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import chess
import httpx
import pytest
from chess_lesson_spec import ExplanationClaim

from spot64.chess.analysis.models import EngineAnalysis
from spot64.explanations import assembly, reviewed_groups, reviewed_theme
from spot64.explanations.board_lines import (
    BOARD_SCHEMA_PATH,
    COMPARISON_EVIDENCE_ID,
    BoardLinesFacts,
    board_lines_facts_schema,
    board_lines_grounding,
    board_lines_request,
    board_narrator_system_prompt,
    board_slot_catalogue,
    board_slot_grounding,
    build_board_lines_facts,
    claim_line_id,
    numbered_san,
    resolve_board_lines_explanation,
    scored_legal_lines,
    template_board_claims,
    template_board_explanation,
)
from spot64.explanations.validator import (
    GroundedExplanationValidationError,
    slot_citation,
    validate_generated_explanation,
)
from spot64.explanations.voice import voice_rules
from spot64.providers.llm import ExplanationRequest, LLMProviderError, local_ollama
from spot64.providers.llm.config import MAX_CONCURRENT_CALLS_ENV
from spot64.providers.llm.contracts import GeneratedExplanation
from tests.fixtures.record_analysis_board_lines import engine_key

RECORDING = json.loads(
    (Path(__file__).parents[1] / "fixtures/analysis_board_lines.json").read_text(encoding="utf-8")
)
POSITIONS: dict[str, dict[str, Any]] = RECORDING["positions"]


def _facts(name: str, count: int = 3) -> BoardLinesFacts:
    entry = POSITIONS[name]
    board = chess.Board(entry["fen"])
    analysis = EngineAnalysis(config=entry["config"], raw_result=entry["raw_result"])
    return build_board_lines_facts(board, scored_legal_lines(board, analysis)[:count])


# Blackburne–Wilson, position 31208. The reviewed SF11 line and the displayed
# SF18 line diverge after 21...Bc5. Only the displayed continuation may be cited.
_BLACKBURNE = "r2q2kr/p3b1pp/1p3p2/1B2Q3/3p2b1/2N1B3/PPP3PP/3R1RK1 b - - 0 19"
_DISPLAYED = ["g4d1", "e5e6", "g8f8", "f1d1", "e7c5", "e6e4"]


def _blackburne_facts(pv: list[str], score_cp: int = -427) -> BoardLinesFacts:
    board = chess.Board(_BLACKBURNE)
    engine = EngineAnalysis(raw_result=[{"pv": pv, "score_cp": score_cp}])
    return build_board_lines_facts(board, scored_legal_lines(board, engine))


@pytest.mark.asyncio
@pytest.mark.parametrize("narrated", [False, True])
async def test_weak_square_leads_the_text_and_first_clickable_claim(
    monkeypatch: pytest.MonkeyPatch, narrated: bool
) -> None:
    facts = _blackburne_facts(_DISPLAYED)
    assess = AsyncMock(
        return_value=reviewed_groups.Assessment("assigned", 346, group=25, line=("d8c8",))
    )
    monkeypatch.setattr(reviewed_theme, "assessment", assess)

    class Narrator:
        async def generate(self, request: ExplanationRequest) -> GeneratedExplanation:
            # Choose one of the narrator's offered wordings for the verified idea.
            if request.claim_text_choices:
                claim = _claim(request.claim_text_choices[0], "idea", ())
            else:
                claim = _claim("The first move is {first:line-1}.", "line-1", ("g4d1",))
            return GeneratedExplanation(claims=(claim,))

    resolved = await resolve_board_lines_explanation(
        facts,
        environment={"SPOT64_COACH_STOCKFISH_PATH": "/recorded/sf11"},
        local_provider=Narrator() if narrated else None,
    )
    assess.assert_awaited_once_with("/recorded/sf11", chess.Board(_BLACKBURNE))
    assert resolved.source == ("narrator" if narrated else "template")
    lead, *detail = resolved.explanation.claims
    assert resolved.explanation.text.startswith(lead.text + "\n\n")
    assert claim_line_id(lead, facts) == lead.evidence_ref == "line-1"
    assert lead.line == tuple(_DISPLAYED[:2])
    assert all(word in lead.text for word in ["queen", "e6", "light", "Qe6+", "check"])
    if narrated:
        assert lead.text.startswith("Follow ")
        assert detail[0].text == "The first move is 19...Bxd1."
    else:
        assert detail == template_board_explanation(facts).claims
    replay = chess.Board(_BLACKBURNE)
    for move in lead.line:
        replay.push_uci(move)
    assert replay.piece_at(chess.E6) == chess.Piece(chess.QUEEN, chess.WHITE)
    assert chess.E6 in replay.checkers()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("lead_ok", "detail_outcome", "source", "reason"),
    [
        (True, "valid", "narrator", None),
        (True, "unavailable", "mixed", "provider_error"),
        (True, "truncated", "mixed", "provider_error"),
        (True, "unsupported", "mixed", "chess_token_outside_slot"),
        (False, "valid", "mixed", "unsupported_claim"),
        (False, "unavailable", "template", "provider_error"),
    ],
)
async def test_board_uses_one_client_and_voice_and_labels_the_wording_shown(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    lead_ok: bool,
    detail_outcome: str,
    source: str,
    reason: str | None,
) -> None:
    monkeypatch.setattr(
        reviewed_theme,
        "assessment",
        AsyncMock(return_value=reviewed_groups.Assessment("assigned", 346, group=25)),
    )

    def unexpected_client(*_args: object) -> None:
        pytest.fail("The operator client was already supplied")

    monkeypatch.setattr(assembly, "DeadlineClient", unexpected_client)
    config = tmp_path / "operator.toml"
    config.write_text(
        '[llm]\nprovider="ollama"\nmodel="test"\nbase_url="http://127.0.0.1"\nvoice="terse"\n'
    )
    env = {"SPOT64_LLM_CONFIG": str(config), "SPOT64_COACH_STOCKFISH_PATH": "/recorded/sf11"}
    calls: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["messages"][0]["content"].endswith(voice_rules("playful"))
        frames = payload["format"]["$defs"]["ExplanationClaim"]["properties"]["text"].get("enum")
        if frames:
            calls.append("lead")
            claim = _claim(frames[0] if lead_ok else "Unsupported claim", "idea", ())
        else:
            calls.append("detail")
            if detail_outcome == "unavailable":
                return httpx.Response(503)
            if detail_outcome == "truncated":
                # SmolLM2 ended its full-line JSON in the middle of a string.
                return httpx.Response(200, json={"message": {"content": '{"claims":[{"text":"'}})
            text = (
                "The first move is {first:line-1}." if detail_outcome == "valid" else "A rook wins."
            )
            claim = _claim(text, "line-1", ())
        body = GeneratedExplanation(claims=(claim,)).model_dump_json()
        return httpx.Response(200, json={"message": {"content": body}})

    facts = _blackburne_facts(_DISPLAYED)
    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        result = await resolve_board_lines_explanation(
            facts, environment=env, client=client, voice="playful"
        )
    assert calls == ["lead", "detail"]
    assert (result.source, result.fallback_reason) == (source, reason)
    lead, *details = result.explanation.claims
    assert lead.line == tuple(_DISPLAYED[:2])
    assert lead.text.startswith("Where can" if lead_ok else "With 20. Qe6+")
    if detail_outcome == "valid":
        assert [c.text for c in details] == ["The first move is 19...Bxd1."]
    else:
        assert details == template_board_explanation(facts).claims


@pytest.mark.asyncio
async def test_detail_only_gets_the_time_left_by_the_accepted_lead(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        reviewed_theme,
        "assessment",
        AsyncMock(return_value=reviewed_groups.Assessment("assigned", 346, group=25)),
    )
    config = tmp_path / "operator.toml"
    config.write_text(
        '[llm]\nprovider="ollama"\nmodel="test"\nbase_url="http://127.0.0.1"\ntimeout_seconds=0.5\n'
    )
    calls = []

    async def reply(request: httpx.Request) -> httpx.Response:
        frames = json.loads(request.content)["format"]["$defs"]["ExplanationClaim"]["properties"][
            "text"
        ].get("enum")
        # Each response would succeed with a fresh 0.5 s. Only the first fits.
        calls.append("lead" if frames else "detail")
        await asyncio.sleep(0.30)
        claim = _claim(frames[0], "idea", ()) if frames else _claim("{first:line-1}.", "line-1", ())
        return httpx.Response(
            200,
            json={"message": {"content": GeneratedExplanation(claims=(claim,)).model_dump_json()}},
        )

    env = {"SPOT64_LLM_CONFIG": str(config), "SPOT64_COACH_STOCKFISH_PATH": "/recorded/sf11"}
    facts = _blackburne_facts(_DISPLAYED)
    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        result = await resolve_board_lines_explanation(facts, environment=env, client=client)
    assert calls == ["lead", "detail"]
    assert (result.source, result.fallback_reason) == ("mixed", "provider_error")
    lead, *details = result.explanation.claims
    assert lead.text.startswith("Follow ") and lead.line == tuple(_DISPLAYED[:2])
    assert details == template_board_explanation(facts).claims


@pytest.mark.asyncio
async def test_stalled_local_chat_returns_the_verified_template_without_a_second_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        reviewed_theme,
        "assessment",
        AsyncMock(return_value=reviewed_groups.Assessment("assigned", 346, group=25)),
    )
    paths: list[str] = []

    async def stall(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local"}]})
        await asyncio.Event().wait()
        raise AssertionError("expected cancellation")

    monkeypatch.setattr(
        local_ollama.httpx, "AsyncHTTPTransport", lambda **_: httpx.MockTransport(stall)
    )
    limits = local_ollama.LocalOllamaLimits(operation_seconds=0.1)
    provider = local_ollama.LocalOllamaExplanationProvider(
        "local", AsyncMock(return_value=True), limits
    )
    facts = _blackburne_facts(_DISPLAYED)
    env = {"SPOT64_COACH_STOCKFISH_PATH": "/recorded/sf11"}
    template = await resolve_board_lines_explanation(facts, environment=env)
    async with asyncio.timeout(2):
        result = await resolve_board_lines_explanation(
            facts, environment=env, local_provider=provider
        )
    assert paths == ["/api/tags", "/api/chat"]
    assert result.source == "template" and result.fallback_reason == "provider_error"
    assert result.explanation == template.explanation
    assert result.explanation.claims[0].line == tuple(_DISPLAYED[:2])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("pv", "group", "cp_white", "searches"),
    [
        (_DISPLAYED, 24, 346, 1),  # similar advantage, different group
        (_DISPLAYED, 25, -346, 1),  # engines favour opposite sides
        (_DISPLAYED, None, None, 1),  # SF11 unavailable
        (["g4d1"], 25, 346, 1),  # supported root, but no entry in the displayed line
    ],
)
async def test_unsupported_theme_keeps_the_whole_factual_explanation(
    monkeypatch: pytest.MonkeyPatch,
    pv: list[str],
    group: int | None,
    cp_white: int | None,
    searches: int,
) -> None:
    assess = AsyncMock(return_value=reviewed_groups.Assessment("recorded", cp_white, group=group))
    monkeypatch.setattr(reviewed_theme, "assessment", assess)
    facts = _blackburne_facts(pv)
    result = await resolve_board_lines_explanation(
        facts, environment={"SPOT64_COACH_STOCKFISH_PATH": "/recorded/sf11"}
    )
    assert result.explanation == template_board_explanation(facts)
    assert assess.await_count == searches


@pytest.mark.asyncio
async def test_concurrent_theme_check_falls_back_and_cancellation_frees_capacity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered = asyncio.Event()

    async def pending(binary: str, board: chess.Board) -> reviewed_groups.Assessment:
        entered.set()
        await asyncio.Event().wait()
        raise AssertionError("expected cancellation")

    env = {"SPOT64_COACH_STOCKFISH_PATH": "/recorded/sf11"}
    monkeypatch.setattr(reviewed_theme, "assessment", pending)
    facts = _blackburne_facts(_DISPLAYED)
    first = asyncio.create_task(resolve_board_lines_explanation(facts, environment=env))
    try:
        async with asyncio.timeout(5):
            await entered.wait()
            busy = await resolve_board_lines_explanation(facts, environment=env)
        assert busy.explanation == template_board_explanation(facts)
    finally:
        first.cancel()
        await asyncio.gather(first, return_exceptions=True)
    assess = AsyncMock(return_value=reviewed_groups.Assessment("assigned", 346, group=25))
    monkeypatch.setattr(reviewed_theme, "assessment", assess)
    available = await resolve_board_lines_explanation(facts, environment=env)
    assert available.explanation.claims[0].line == tuple(_DISPLAYED[:2])


def test_the_recording_names_the_engine_that_produced_every_line() -> None:
    engine = RECORDING["engine"]
    assert engine == engine_key(entry["config"] for entry in POSITIONS.values())
    # The UCI ``id name`` carries the engine's name and version.
    assert engine["engine_name"].startswith("Stockfish ")
    assert engine["engine_version"].startswith("sha256:")


def test_the_recorder_refuses_lines_from_more_than_one_engine() -> None:
    configs = [entry["config"] for entry in POSITIONS.values()]
    other = dict(configs[0], engine_version="sha256:" + "0" * 64)
    with pytest.raises(RuntimeError, match="found 2"):
        engine_key([*configs, other])


def test_stored_schema_matches_the_models() -> None:
    assert json.loads(BOARD_SCHEMA_PATH.read_text(encoding="utf-8")) == board_lines_facts_schema()


@pytest.mark.parametrize("name", sorted(POSITIONS))
@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_template_is_grounded_for_every_recorded_position(name: str, count: int) -> None:
    facts = _facts(name, count)
    explanation = template_board_explanation(facts)
    assert explanation.claims
    assert {claim.evidence_ref for claim in explanation.claims} >= {
        line.line_id for line in facts.lines
    }
    for claim in explanation.claims:
        assert claim_line_id(claim, facts) in {line.line_id for line in facts.lines}
    assert len(explanation.claims) == count
    for line in facts.lines:
        if len(line.uci) > 1:
            assert numbered_san(chess.Board(facts.position.fen), line.uci) not in explanation.text
    assert BoardLinesFacts.model_validate_json(facts.to_prompt_json(), strict=True) == facts


@pytest.mark.parametrize("name", sorted(POSITIONS))
def test_lines_keep_the_full_principal_variation(name: str) -> None:
    facts = _facts(name, 4)
    recorded = POSITIONS[name]["raw_result"]
    assert [list(line.uci) for line in facts.lines] == [entry["pv"] for entry in recorded]
    assert [len(line.moves) for line in facts.lines] == [len(entry["pv"]) for entry in recorded]
    for line, entry in zip(facts.lines, recorded, strict=True):
        assert line.depth == entry["depth"]
        assert line.moves[0].evaluation_after.status in ("centipawns", "mate")


def test_outcome_states_what_the_line_wins_and_threatens() -> None:
    facts = _facts("scholar_mate_in_one", 3)
    best = facts.lines[0]
    assert best.moves[0].san == "Qxf7#"
    assert best.evaluation.status == "mate"
    assert best.outcome.ends_in_checkmate
    assert best.outcome.material_change == 1
    assert best.outcome.checks_by_side_to_move == 1
    second = facts.lines[1]
    assert second.difference_from_best_cp is None  # mate against centipawns
    text = template_board_explanation(facts).text
    assert "4.Qxf7# gives checkmate." in text


def test_scores_stay_in_the_engine_data() -> None:
    facts = _facts("start", 3)
    assert [line.difference_from_best_cp for line in facts.lines] == [None, 6, 11]
    text = template_board_explanation(facts).text
    assert "0.06 pawns" not in text


def test_numbered_san_follows_the_side_to_move() -> None:
    black = chess.Board(POSITIONS["italian_black"]["fen"])
    assert numbered_san(black, ["a7a5", "f3g5"]) == "8...a5 9.Ng5"
    assert numbered_san(chess.Board(), ["e2e4", "e7e5", "g1f3"]) == "1.e4 e5 2.Nf3"


def test_lines_with_an_illegal_or_unscored_move_are_dropped_whole() -> None:
    board = chess.Board()
    analysis = EngineAnalysis(
        raw_result=[
            {"pv": ["e2e4", "e2e4"], "score_cp": 30},
            {"pv": ["d2d4"], "score_cp": 20, "score_mate": 3},
            {"pv": ["0000"], "score_cp": 10},
            {"pv": ["g1f3", "g8f6"], "score_cp": 15},
        ]
    )
    assert [line.uci for line in scored_legal_lines(board, analysis)] == [("g1f3", "g8f6")]


def _claim(text: str, evidence_ref: str, line: tuple[str, ...]) -> ExplanationClaim:
    return ExplanationClaim(text=text, evidence_ref=evidence_ref, line=line, disclosure_level=1)


@pytest.mark.parametrize(
    ("claim", "reason"),
    [
        # A move of line 2 cited from line 1's evidence.
        (_claim("Line 1 starts with 1.Nf3.", "line-1", ("e2e4",)), "move_not_verified"),
        # An evaluation no line records.
        (_claim("Line 1 is worth +1.50.", "line-1", ("e2e4",)), "evaluation_not_supported"),
        # Line 1 cited under line 2.
        (_claim("Line 2 begins 1.Nf3.", "line-2", ("e2e4",)), "unverified_line"),
        # A difference the comparison does not hold.
        (
            _claim("Line 2 scores 0.90 pawns less than line 1.", COMPARISON_EVIDENCE_ID, ()),
            "evaluation_not_supported",
        ),
    ],
)
def test_validator_rejects_claims_the_lines_do_not_support(
    claim: ExplanationClaim, reason: str
) -> None:
    facts = _facts("start", 3)
    with pytest.raises(GroundedExplanationValidationError) as raised:
        validate_generated_explanation(
            GeneratedExplanation(claims=(claim,)), board_lines_grounding(facts)
        )
    assert raised.value.reason == reason


def test_claim_without_a_line_is_linked_to_none() -> None:
    facts = _facts("start", 3)
    with pytest.raises(GroundedExplanationValidationError) as raised:
        claim_line_id(_claim("The lines differ.", COMPARISON_EVIDENCE_ID, ()), facts)
    assert raised.value.reason == "missing_line"


class _Provider:
    def __init__(self, claims: tuple[ExplanationClaim, ...] | None) -> None:
        self.claims = claims
        self.requests: list[ExplanationRequest] = []

    async def generate(self, request: ExplanationRequest) -> GeneratedExplanation:
        self.requests.append(request)
        if self.claims is None:
            raise LLMProviderError("provider unavailable")
        return GeneratedExplanation(claims=self.claims)


@pytest.mark.asyncio
async def test_without_a_provider_the_template_is_returned() -> None:
    facts = _facts("start", 3)
    resolved = await resolve_board_lines_explanation(facts, environment={})
    assert resolved.source == "template"
    assert resolved.fallback_reason is None
    assert resolved.explanation == template_board_explanation(facts)


@pytest.mark.asyncio
async def test_grounded_provider_wording_replaces_the_template() -> None:
    facts = _facts("start", 3)
    claims = (
        _claim(
            "The engine's first choice is {first:line-1}, scored {eval:line-1}.",
            "line-1",
            ("e2e4",),
        ),
        _claim(
            "{first:line-2} scores {diff:line-2}.",
            COMPARISON_EVIDENCE_ID,
            ("g1f3",),
        ),
    )
    provider = _Provider(claims)
    resolved = await resolve_board_lines_explanation(facts, local_provider=provider, environment={})
    assert resolved.source == "narrator"
    # Code fills every slot; the claims keep their links.
    assert [claim.text for claim in resolved.explanation.claims] == [
        "The engine's first choice is 1.e4, scored +0.41 pawns.",
        "1.Nf3 scores 0.06 pawns less than line 1.",
    ]
    assert [claim.line for claim in resolved.explanation.claims] == [("e2e4",), ("g1f3",)]
    [request] = provider.requests
    # The model gets the slot list only; the facts stay in the pipeline.
    assert [m.role for m in request.messages] == ["system", "user"]
    assert request.messages[1].content == board_slot_catalogue(facts).prompt()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("claims", "reason"),
    [
        ((_claim("Line 1 wins a queen.", "line-1", ("e2e4",)),), "chess_token_outside_slot"),
        ((_claim("{first:line-9} is best.", "line-1", ("e2e4",)),), "unknown_slot"),
        ((_claim("{first:line-2} is best.", "line-1", ("e2e4",)),), "slot_not_in_evidence"),
        ((_claim("The lines differ.", COMPARISON_EVIDENCE_ID, ()),), "missing_line"),
        (None, "provider_error"),
    ],
)
async def test_rejected_provider_output_falls_back_to_the_template(
    claims: tuple[ExplanationClaim, ...] | None, reason: str
) -> None:
    facts = _facts("start", 3)
    resolved = await resolve_board_lines_explanation(
        facts, local_provider=_Provider(claims), environment={}
    )
    assert resolved.source == "template"
    assert resolved.fallback_reason == reason
    assert resolved.explanation == template_board_explanation(facts)


def test_mate_in_two_takes_priority_over_an_attacked_pawn() -> None:
    board = chess.Board("8/k1p5/8/2K5/8/8/8/1Q6 w - - 0 1")
    pv = ["c5c6", "a7a6", "b1a1"]
    analysis = EngineAnalysis(raw_result=[{"pv": pv, "score_mate": 2}])
    facts = build_board_lines_facts(board, scored_legal_lines(board, analysis))
    assert facts.lines[0].outcome.first_move_threats
    (claim,) = template_board_explanation(facts).claims
    assert "checkmate" in claim.text
    assert claim.line == tuple(pv)


def test_comparisons_replay_the_mate_they_explain() -> None:
    board = chess.Board("8/k1p5/8/2K5/8/8/8/1Q6 w - - 0 1")
    mate = ["c5c6", "a7a6", "b1a1"]
    other = ["b1b2", "c7c6", "c5c6", "a7a6", "b2b6"]
    analysis = EngineAnalysis(
        raw_result=[{"pv": mate, "score_mate": 2}, {"pv": other, "score_mate": 3}]
    )
    facts = build_board_lines_facts(board, scored_legal_lines(board, analysis))
    context = board_slot_grounding(facts)
    event = "In {line:line-1}, {mate:line-1:3}."
    score = "{label:line-2}: {eval:line-2}."
    for text in (f"{event} {score}", f"{score} {event}"):
        claim = _claim(text, COMPARISON_EVIDENCE_ID, tuple(other[:1]))
        result = validate_generated_explanation(GeneratedExplanation(claims=(claim,)), context)
        assert result.claims[0].line == tuple(mate)
        assert claim_line_id(result.claims[0], facts) == "line-1"

    both_mates = _claim("{mate:line-1:3}. {mate:line-2:5}.", COMPARISON_EVIDENCE_ID, ())
    with pytest.raises(GroundedExplanationValidationError, match="different variations"):
        validate_generated_explanation(GeneratedExplanation(claims=(both_mates,)), context)

    for text in (
        "In {line:line-2}, {mate:line-1:3}.",
        "{label:line-2} scores {eval:line-2} and ends when {mate:line-1:3}.",
        "{label:line-2} ({eval:line-2}) ends when {mate:line-1:3}.",
        "{label:line-2} scores {eval:line-2}; it ends when {mate:line-1:3}.",
        "In {label:line-2}, {mate:line-1:3}. {label:line-2}: {eval:line-2}.",
        "{mate:line-1:3}. Consider {line:line-2}.",
        "Consider {first:line-2}. {outcome:line-1}.",
        "{outcome:line-1}. Consider {first:line-2}.",
    ):
        claim = _claim(text, COMPARISON_EVIDENCE_ID, tuple(other[:1]))
        with pytest.raises(GroundedExplanationValidationError, match="different variations"):
            validate_generated_explanation(GeneratedExplanation(claims=(claim,)), context)

    for score_text in ("{label:line-2} ({eval:line-2}).", "{label:line-2} scores {eval:line-2}."):
        for text in (f"{score_text} {event}", f"{event} {score_text}"):
            claim = _claim(text, COMPARISON_EVIDENCE_ID, tuple(other[:1]))
            result = validate_generated_explanation(GeneratedExplanation(claims=(claim,)), context)
            assert result.claims[0].line == tuple(mate)

    equivalent = "In the continuation after {first:line-1}, {mate:line-1:3}."
    for words in (event, equivalent):
        claim = _claim(f"{score} {words}", COMPARISON_EVIDENCE_ID, tuple(other[:1]))
        result = validate_generated_explanation(GeneratedExplanation(claims=(claim,)), context)
        assert result.claims[0].line == tuple(mate)
        assert result.claims[0].text.endswith("In the continuation after 1.Kc6, Qa1# is checkmate.")

    # The last sentence sets the subject even when the claim replays the earlier mate.
    following = _claim("It ends when {mate:line-1:3}.", COMPARISON_EVIDENCE_ID, tuple(mate))
    for preceding in (score, f"{event} {score}"):
        prior = _claim(preceding, COMPARISON_EVIDENCE_ID, tuple(other[:1]))
        with pytest.raises(GroundedExplanationValidationError, match="different variations"):
            validate_generated_explanation(GeneratedExplanation(claims=(prior, following)), context)


@pytest.mark.parametrize("position", sorted(POSITIONS))
def test_comparison_slot_types_agree_with_the_named_candidate(position: str) -> None:
    facts = _facts(position, 3)
    if len(facts.lines) < 2:
        return
    context = board_slot_grounding(facts)
    assert context.slots is not None
    verified = context.verified_lines[COMPARISON_EVIDENCE_ID]
    for index, candidate in enumerate(facts.lines):
        other = facts.lines[(index + 1) % len(facts.lines)]
        for slot in context.slots.slots_for(candidate.line_id).values():
            if not slot.citation:
                continue
            text = f"Consider {{first:{other.line_id}}}. {{{slot.name}}}."
            if slot.name.startswith(("eval:", "diff:")):
                assert (
                    slot_citation(
                        text, context.slots, COMPARISON_EVIDENCE_ID, verified, candidate.uci
                    )
                    == other.uci[:1]
                )
            else:
                with pytest.raises(
                    GroundedExplanationValidationError, match="different variations"
                ):
                    slot_citation(text, context.slots, COMPARISON_EVIDENCE_ID, verified, other.uci)


@pytest.mark.parametrize("piece", ["queen", "rook", "bishop", "knight"])
def test_promotion_names_the_piece_that_replaces_the_pawn(piece: str) -> None:
    board = chess.Board("8/P7/7k/8/7q/8/8/6K1 w - - 0 1")
    uci = "a7a8" + chess.piece_symbol(chess.PIECE_NAMES.index(piece))
    analysis = EngineAnalysis(raw_result=[{"pv": [uci], "score_cp": 0}])
    facts = build_board_lines_facts(board, scored_legal_lines(board, analysis))
    (claim,) = template_board_explanation(facts).claims
    assert claim.text == f"1.{board.san(board.parse_uci(uci))} promotes the pawn to a {piece}."
    assert claim.line == (uci,)
    board.push_uci(uci)
    assert chess.piece_name(board.piece_type_at(chess.A8)) == piece


def test_unfinished_exchange_does_not_turn_into_a_material_loss_lesson() -> None:
    board = chess.Board()
    pv = "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 d2d4 e5d4".split()
    analysis = EngineAnalysis(raw_result=[{"pv": pv, "score_cp": 48}])
    facts = build_board_lines_facts(board, scored_legal_lines(board, analysis))
    assert facts.lines[0].outcome.material_change < 0
    (claim,) = template_board_explanation(facts).claims
    assert "centre" in claim.text
    assert claim.line == ("e2e4",)


def test_template_claims_cite_prefixes_of_their_lines() -> None:
    facts = _facts("king_pawn", 3)
    by_id = {line.line_id: line.uci for line in facts.lines}
    for claim in template_board_claims(facts).claims:
        linked = by_id[claim_line_id(claim, facts)]
        assert claim.line and linked[: len(claim.line)] == claim.line


def test_a_line_may_state_how_far_it_trails_line_one() -> None:
    facts = _facts("start", 3)
    claim = _claim("1.Nf3 is 6 centipawns worse than line 1.", "line-2", ("g1f3",))
    validate_generated_explanation(
        GeneratedExplanation(claims=(claim,)), board_lines_grounding(facts)
    )


@pytest.mark.parametrize("name", sorted(POSITIONS))
def test_prompt_is_the_slot_list_but_a_claim_may_cite_the_full_line(name: str) -> None:
    facts = _facts(name, 4)
    system, slots = board_lines_request(facts).messages
    assert system.content == board_narrator_system_prompt()
    catalogue = board_slot_catalogue(facts)
    assert slots.content == catalogue.prompt()
    # No facts JSON reaches the model, so long lines do not grow the prompt.
    assert '"schema_version"' not in system.content + slots.content
    for line in facts.lines:
        reference = catalogue.slots_for(line.line_id)[f"line:{line.line_id}"]
        assert reference.moves == line.uci[:1]
        assert reference.citation == line.uci
    # The facts the response, template and grounding use are not cut.
    assert [len(line.moves) for line in facts.lines] == [len(line.uci) for line in facts.lines]


@pytest.mark.asyncio
async def test_explanation_over_the_local_model_limit_gets_the_template(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two explanations at a limit of one: the second gets the template at once."""
    monkeypatch.setenv(MAX_CONCURRENT_CALLS_ENV, "1")
    entered = asyncio.Event()
    release = asyncio.Event()

    async def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "local"}]})
        entered.set()
        await release.wait()
        return httpx.Response(503)

    def transport(**_kwargs: object) -> httpx.MockTransport:
        return httpx.MockTransport(handler)

    monkeypatch.setattr(local_ollama.httpx, "AsyncHTTPTransport", transport)

    async def authorized() -> bool:
        return True

    facts = _facts("start", 3)

    async def explain() -> Any:
        provider = local_ollama.LocalOllamaExplanationProvider("local", authorized)
        return await resolve_board_lines_explanation(facts, local_provider=provider, environment={})

    holder = asyncio.create_task(explain())
    try:
        async with asyncio.timeout(10):
            await entered.wait()
            over = await explain()
        assert over.source == "template"
        assert over.fallback_reason == "provider_error"
        assert over.explanation == template_board_explanation(facts)
        assert not holder.done()
    finally:
        release.set()
        async with asyncio.timeout(10):
            await asyncio.gather(holder, return_exceptions=True)
    assert holder.exception() is None
