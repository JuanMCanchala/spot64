# Annotated-game corpus

Built 2026-11-28 by `scripts/build-annotated-corpus.py` from `scripts/annotated-corpus.toml`.
The corpus itself (`games.jsonl`, `rejections.jsonl`) is written outside the repository.

| Source | Games found | Replayed | Rejected | Comments | Sentences | Moves | Decided by missing "ch" |
|---|---:|---:|---:|---:|---:|---:|---:|
| Chess Strategy (second edition, translated by J. du Mont) (1915) | 48 | 30 | 18 (38%) | 373 | 779 | 1955 | 12 |
| Lasker's Manual of Chess (1927) | pending | | | | | | |
| My System (English translation) (1929) | pending | | | | | | |
| The Modern Chess Instructor (1889) | pending | | | | | | |

## Rejections by reason

- `lasker_chess_strategy`: ambiguous 5, layout 4, move number 3, no legal move fits 3, not a descriptive move 3.
- `em_lasker_manual`: pending. No public-domain plain text found; scans only. Needs a transcription source.
- `nimzowitsch_my_system`: pending. No public-domain plain text found; scans only. Needs a transcription source.
- `steinitz_modern_chess_instructor`: pending. No public-domain plain text found; scans only. Needs a transcription source.

A move converts only when exactly one legal move fits its descriptive text. When a
text fits both a checking and a non-checking move and carries no "ch", the
non-checking move is taken; the last column counts those moves. Any other ambiguity
rejects the whole game.

Only headed games are read. Endgame and middlegame examples printed without a game
header are not part of the corpus.

Sentences are split by a fixed rule, not by grammar: joined with single spaces they give
the comment back, and a boundary the rule does not know (a lowercase start) stays joined.

The only book text in the repository is a test fixture: game 1 of the 1915 edition of
*Chess Strategy* (public domain).
