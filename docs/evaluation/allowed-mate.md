# Allowed checkmate: implementation and evaluation boundaries

`threat_processing.allowed_mate` describes a move after which the opponent has an engine-scored forced mate in one, two or three moves, when the mover was not already facing a forced mate before playing it. Ignoring an existing **avoidable** mate threat qualifies; playing on in an already forced mate does not.

## Proof and precedence

The normal 10,000-node fast pass and its 150cp flag threshold are unchanged. For a flagged reply scored as mate in 1–3, game analysis and the CLI additionally search the **source** position at 1,000,000 nodes, MultiPV 4. Interactive coach analysis uses the same source budget within its existing timeout. The source score must be centipawns or a positive mate score for the mover; a negative or zero mate score is excluded. Missing, unscored or wrong-budget source evidence cannot establish the new diagnosis or suppression. The reply's complete PV must legally replay to checkmate in the scored number of moves. This is engine-derived evidence, not a mathematical proof of exhaustive search or an independent coach's judgment.

Evidence stores the fast reply, the source-depth score, source engine-analysis ID/config/MultiPV, and the mating PV. Source analyses are persisted alongside the other engine analyses, without a database schema change. A source search is reused by the sound-move lesson path and widened to eight lines only when necessary.

A confirmed allowed-mate event suppresses `board_awareness.hanging_piece`, `threat_processing.missed_direct_threat` and `threat_processing.missed_capture`. If the new code has not cleared the trust gate, the trusted pipeline abstains entirely for that move instead of substituting another label. The ordinary scored move remains in review. If trusted, the new event competes with remaining causes under the existing confidence rule and beats the three material labels. There are no secondary diagnoses.

The deterministic template independently revalidates the source-depth proof and legally replays the mating PV, showing it in SAN through `#`. Its lesson asks for a sound move from the pre-move position that does not allow mate. The sound-move probability tolerance is unchanged, but a negative-mate alternative cannot satisfy this additional objective, even when both win probabilities are close to zero. Generation and re-verification apply the same filter. UI review/import labels name it **Allowed checkmate**; profile/report names come from its taxonomy seed. Archive habit checks use the same canonical trusted-code allowlist as runtime habit creation.

Coach and CLI callers reject a diagnosis/lesson when the played move is itself in the source search's accepted sound-move set, matching game analysis. The CLI reports a source-analysis or sound-move `ValueError` for that candidate and continues to later candidates instead of aborting the run.

## Why the source-depth correction is necessary

The initial development measurement on the original 40 real-game diagnosis games emitted 15 allowed-mate events: 11 true positives and 4 false positives (precision 0.733). Every false positive had a pre-existing forced mate discovered by the million-node source reference but missed by the 10,000-node source search. Exact game IDs, plies, scores and lines are preserved in [the real-game diagnosis report](real-game-diagnosis.md).

Checking for a pre-existing forced mate only in the fast pass did not faithfully implement the definition. The focused-source correction and material-label suppression follow that definition without changing thresholds. The original 40 games are development data and cannot decide trust for the corrected detector. The next 80 qualifying source games in file order are the fresh trust sample; precision must be at least 0.80 with support at least 10 on those 80 alone. Insufficient support does not trigger another extension.

Theme agreement v1 and pre-fix v2 remain frozen and reproducible. V3 uses the same frozen sample and v2 mapping, with separately preregistered source-depth recordings and the corrected pipeline. None of these Lichess-theme proxy agreements can promote trust.

## Practice mapping

No `THEME_SKILLS` entry is added. Existing mate puzzle themes describe delivering mate from the solver's position, not preventing a mate after one's own blunder. The broad `defensiveMove` theme also does not establish that its solution averts mate. Those puzzles may be related practice, but mapping this diagnosis to them would imply specificity not supported by the tags. This omission is independent of the theme agreement proxy mapping: agreement labels and pedagogical practice routing answer different questions.

## Recorded hand-built tests

`tests/fixtures/allowed_mate.json` contains hand-built positions allowing mate in 1/2/3, an already forced mate, a parried threat, and a material-only loss. Source-depth searches are recorded separately from fast searches and sound-move source searches. Per-search source/focused configs identify Stockfish 19; the fast-search version was not separately captured. Standalone searches used one thread, 16 MiB hash, and reset before requests. The mate-in-1 focused reply was captured from the disposable pooled live server; its cache reset is not asserted. Tests cover both player colours, complete legal mating claims, precedence, untrusted abstention, the template, and sound-move lesson generation/re-verification. Deliberately conflicting shallow test input checks that a recorded deep forced-mate score cannot be overruled by a shallow non-mate score.

## Fresh trust decision

The preregistration commit `c4490fa` precedes results `4d1ea6f`. Exactly the next 80 qualifying games (5,116 plies, 866 candidates) gave allowed mate **42 TP, 0 FP, 0 FN; precision 1.000, support 42**. The code is therefore trusted under the fresh80 rule. Three established codes retain their original40 gates; missed capture's fresh descriptive precision of 0.759 is not a new trust claim. Detector and reference share their million-node source search, so the perfect allowed-mate agreement does not independently validate source-side mate exclusion.

No fresh diagnosis numbers, including partial-corpus metrics, were computed before a complete recording. A recorder API mismatch failed before capture; a following attempt was interrupted at 63/80 game progress counts before writing a fixture. The complete eighty-game capture used identical settings and selection, with no changes driven by fresh results. Tables and checksums are in [the measurement report](real-game-diagnosis.md).

## Disposable live review

The corrected, trusted pipeline was exercised through the real API with a fresh SQLite database under `/tmp`, a server on port 8078 with `--no-browser`, and headless Playwright Chromium. The imported White game starts at `8/8/8/8/8/1qk5/8/KR6 w - - 0 1` and continues `1. Rh1 Qb2# 0-1`.

The analysis job completed. Review retained its 10,000-node scoring inputs: one owner move, scored as a blunder. It returned exactly one key moment and one verified lesson, with primary code `threat_processing.allowed_mate`, the explanation's legal line `Qb2#`, and accepted sound move `Rxb3+`. Stored mate evidence references a 1,000,000-node MultiPV-4 source analysis. Headless review displayed **Allowed checkmate**, the mating line, and the opened retry lesson with objective “Find a sound move that does not allow mate.” No page errors were observed.

[Full-page headless screenshot](evidence/fresh80-live-review.png).

The disposable server and Chromium were stopped after capture; browser credentials were kept outside the repository and removed. The user's browser and port 8000 were not used.
