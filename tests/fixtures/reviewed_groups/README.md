# Reviewed group replay

These transcripts were recorded on Linux using the registry's Stockfish 11
64 POPCNT binary (SHA-256 `4d3ae69a83fe356e9a20e33bbbebbec839e7f122e9048d4a182c0a21f1049474`).
Lines beginning with `> ` are input commands. The other lines are engine output.
The replay process checks each command, including the position history and search depth.

| Registry position | Turn | Score for White | Reviewed group | Line length |
| --- | --- | ---: | --- | ---: |
| 3 | White | +72 cp | 53 | 15 plies |
| 12 | Black | −54 cp | 53 | 10 plies |
| 17 | Black | −78 cp | Outside the fitted parent | 14 plies |

The position commands, static tables, search scores and full lines were checked
against `positions` and `engine` in the classic-chess-annotated registry.
The expected blended factors come from `factor-clusters-v1/positions.csv`.
Position 17 exercises a blend of middle-game and end-game values.
Set `SPOT64_COACH_STOCKFISH_PATH` to the compatibility binary to run the live
comparison alongside the recorded replay in `tests/unit/test_fresh_reviewed_group.py`.
