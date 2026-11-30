from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import chess.engine
import chess.pgn
import pytest

from scripts import record_diagnosis_reference as recorder
from spot64.learning.diagnosis import trust
from spot64.learning.evaluation import real_games
from spot64.learning.evaluation.real_games import (
    CORPUS,
    FRESH_CORPUS,
    ORIGINAL_GATED_CODES,
    TACTICS_HOLDOUT_CORPUS,
    TACTICS_HOLDOUT_MEASUREMENT,
    TRUST_HOLDOUT_CORPUS,
    Score,
)
from spot64.learning.evaluation.tactics_holdout_protocol import CODES, PROTOCOL, validate_provenance
from spot64.learning.evidence.composer import DIAGNOSIS_RULE_VERSION
from spot64.learning.evidence.support import SAVED_DIAGNOSIS_CODES, supports_saved_diagnosis


@pytest.mark.parametrize("code", sorted(SAVED_DIAGNOSIS_CODES))
def test_saved_real_game_diagnosis_capability_is_not_product_trust(code: str) -> None:
    assert supports_saved_diagnosis(code, {"diagnosis_rule_version": DIAGNOSIS_RULE_VERSION})
    assert not supports_saved_diagnosis(code, {})
    assert not supports_saved_diagnosis(code, {"diagnosis_rule_version": "older"})


@pytest.mark.parametrize("code", ["unknown", "tactics.fork", "tactics.skewer", ""])
def test_unsupported_codes_never_inherit_real_game_diagnosis_capability(code: str) -> None:
    assert not supports_saved_diagnosis(code, {"diagnosis_rule_version": DIAGNOSIS_RULE_VERSION})


@pytest.mark.parametrize(
    "field", [*PROTOCOL, "protocol", "protocol_sha256", "preregistration_commit"]
)
@pytest.mark.parametrize("mutation", ["missing", "changed"])
def test_tactics_holdout_rejects_altered_or_missing_provenance(field: str, mutation: str) -> None:
    corpus = json.loads(TACTICS_HOLDOUT_CORPUS.read_text())
    assert TACTICS_HOLDOUT_MEASUREMENT is not None, (
        "tactics holdout measurement has not been pinned"
    )
    preregistration = TACTICS_HOLDOUT_MEASUREMENT.preregistration_commit
    validate_provenance(corpus, preregistration)
    altered = deepcopy(corpus)
    target = altered["provenance"]
    if field not in target:
        target = target["protocol"]
    if mutation == "missing":
        del target[field]
    else:
        target[field] = "changed"
    with pytest.raises(ValueError, match="provenance"):
        validate_provenance(altered, preregistration)


def test_tactics_holdout_fixed_games_match_separate_qualified_pgn() -> None:
    corpus = json.loads(TACTICS_HOLDOUT_CORPUS.read_text())
    pgn = TACTICS_HOLDOUT_CORPUS.with_name("tactics_holdout_real_games.pgn")
    assert hashlib.sha256(pgn.read_bytes()).hexdigest() == corpus["provenance"]["pgn_sha256"]
    assert TACTICS_HOLDOUT_CORPUS.stat().st_size <= 8_000_000
    with pgn.open() as stream:
        games = []
        while (game := chess.pgn.read_game(stream)) is not None:
            assert not game.errors
            assert all(600 <= int(game.headers[key]) <= 1600 for key in ("WhiteElo", "BlackElo"))
            assert len(list(game.mainline_moves())) >= 20
            games.append(game)
    assert len(games) == len(corpus["games"]) == 80
    assert [game.headers["Site"] for game in games] == [game["id"] for game in corpus["games"]]
    previous_ids = {
        game["id"]
        for path in (CORPUS, FRESH_CORPUS, TRUST_HOLDOUT_CORPUS)
        for game in json.loads(path.read_text())["games"]
    }
    assert not previous_ids & {game["id"] for game in corpus["games"]}
    for game in corpus["games"]:
        assert len(game["fast"]) == len(game["moves"]) + 1
        assert set(game["deep_before"]) == set(game["focused"])


@pytest.mark.asyncio
@pytest.mark.parametrize("suffix", ["recorded.json", "real_games.pgn"])
async def test_tactics_holdout_recorder_refuses_either_existing_artifact_before_search(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    monkeypatch.setattr(recorder, "DEST", tmp_path)
    (tmp_path / f"tactics_holdout_{suffix}").write_text("consumed holdout")
    with pytest.raises(ValueError, match="overwrite"):
        await recorder.record(tmp_path / "not-even-a-source.zst", tactics_holdout=True)


@pytest.mark.asyncio
async def test_tactics_holdout_tampering_fails_before_offline_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / TACTICS_HOLDOUT_CORPUS.name
    corpus = json.loads(TACTICS_HOLDOUT_CORPUS.read_text())
    corpus["games"][0]["moves"][0] = "altered"
    path.write_text(json.dumps(corpus))
    monkeypatch.setattr(real_games, "TACTICS_HOLDOUT_CORPUS", path)
    with pytest.raises(ValueError, match="checksum"):
        await real_games.measure(path)


@pytest.mark.parametrize("failing_gate", ["original", "tactics holdout", "unknown", "none"])
def test_promoted_motifs_have_their_own_gate_not_original40(
    monkeypatch: pytest.MonkeyPatch, failing_gate: str
) -> None:
    motif = "tactics.fork.knight"

    async def measured(path: Path = CORPUS) -> dict[str, Score]:
        result = {code: Score(tp=10) for code in real_games.SEED_CODES}
        if path == CORPUS:
            result[motif] = Score(tp=0)
            if failing_gate == "original":
                result["board_awareness.hanging_piece"] = Score(tp=7, fp=3)
        if path == TACTICS_HOLDOUT_CORPUS and failing_gate == "tactics holdout":
            result[motif] = Score(tp=7, fp=3)
        return result

    monkeypatch.setattr(real_games, "measure", measured)
    trusted = ORIGINAL_GATED_CODES | {motif}
    if failing_gate == "unknown":
        trusted |= {"unmeasured"}
    monkeypatch.setattr(trust, "TRUSTED_CODES", trusted)
    monkeypatch.setattr("sys.argv", ["real_games", "--check"])
    if failing_gate == "none":
        real_games.main()
    else:
        expected = {
            "original": "Original",
            "tactics holdout": "tactics holdout",
            "unknown": "no declared",
        }
        with pytest.raises(SystemExit, match=expected[failing_gate]):
            real_games.main()


@pytest.mark.asyncio
async def test_tactics_holdout_replay_is_engine_free_and_promotions_match_verdicts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from spot64.content.puzzle_practice import THEME_SKILLS

    async def forbidden(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Offline replay launched an engine")

    monkeypatch.setattr(chess.engine, "popen_uci", forbidden)
    scores = await real_games.measure(TACTICS_HOLDOUT_CORPUS)
    passing = {code for code in CODES if scores[code].trusted}
    assert trust.TRUSTED_CODES & CODES == passing
    assert trust.HISTORICALLY_TRUSTED_CODES & CODES == passing
    mapped = {code for codes in THEME_SKILLS.values() for code in codes}
    assert mapped & CODES == passing
