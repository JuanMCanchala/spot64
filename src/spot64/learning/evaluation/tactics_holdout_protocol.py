"""Preregistered tactics holdout selection and revisions; immutable after first recording."""

from __future__ import annotations

import hashlib
import json
from typing import Any

CODES = frozenset({"tactics.fork.knight", "tactics.pin", "tactics.overloaded_defender"})
PROTOCOL: dict[str, Any] = {
    "revision": "tactics-holdout-v1",
    "selection": (
        "Next 80 qualifying games after original40, fresh80 and the trust holdout; "
        "ordinal 201..280."
    ),
    "qualifiers": "error-free PGN; both Elo 600..1600 inclusive; at least 20 plies",
    "source_url": "https://database.lichess.org/standard/lichess_db_standard_rated_2013-01.pgn.zst",
    "source_sha256": "aa40b3671fa3cf1072eb182892cd90b0e1e003a4a5943492f64b77e7f3fd1635",
    "license": "CC0",
    "game_count": 80,
    "engine": "Stockfish 19",
    "threads": 1,
    "hash_mb": 16,
    "fast_nodes": 10_000,
    "focused_nodes": 1_000_000,
    "focused_multipv": 4,
    "deep_before_nodes": 1_000_000,
    "deep_before_multipv": 4,
    "reset": "ucinewgame before each position",
    "minimum_precision": 0.80,
    "minimum_support_tp_fp": 10,
    "codes": sorted(CODES),
    "oracle": "reference_labels (real-game diagnosis deep oracle; knight-only fork)",
    # At preregistration, compute SHA-256 over the complete raw bytes of each listed file.
    "revisions": {
        "src/spot64/learning/diagnosis/detectors/tactics.py": (
            "da6070a647254d8c42fedb828154938a60e56efaddc640fb9c471cb7bda8f151"
        ),
        "src/spot64/learning/evidence/composer.py": (
            "d527ac9f74223c799bb2f61d8caaf53f7899cd913190c2bbad43e04b3053cdd1"
        ),
        "src/spot64/learning/evaluation/deep_reference.py": (
            "1354ae4c03894b3bd9e3eaa1575659787571ce164234d061c7cf75177d8d09bc"
        ),
        "src/spot64/learning/diagnosis/arbitration.py": (
            "0d27e42761ee6bba01c944fc373da7779be13cf26ba9e63cd3c7c510dc18f90a"
        ),
    },
}


def protocol_digest() -> str:
    return hashlib.sha256(json.dumps(PROTOCOL, sort_keys=True).encode()).hexdigest()


def validate_provenance(corpus: dict[str, Any], preregistration: str) -> None:
    provenance = corpus["provenance"]
    if (
        provenance.get("protocol") != PROTOCOL
        or provenance.get("protocol_sha256") != protocol_digest()
        or provenance.get("preregistration_commit") != preregistration
        or len(corpus["games"]) != 80
        or any(
            provenance.get(key) != PROTOCOL[key]
            for key in (
                "selection",
                "source_url",
                "source_sha256",
                "license",
                "game_count",
                "engine",
                "threads",
                "hash_mb",
                "fast_nodes",
                "focused_nodes",
                "focused_multipv",
                "deep_before_nodes",
                "deep_before_multipv",
                "reset",
            )
        )
    ):
        raise ValueError("tactics holdout provenance differs from the frozen protocol")
