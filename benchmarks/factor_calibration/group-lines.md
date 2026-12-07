# Coaching across the 56 Stockfish groups

[The replay results](group-line-coverage.json) give one example per group, with the starting FEN, White’s score in centipawns, Stockfish’s full line, the moves cited on screen and the explanation. A positive match means the group’s detector found the chess idea on that particular line. An unmatched position gets the ordinary explanation.

## What was counted

Each of the 29,885 positions contributes once, under its original group number. The replay uses the archived Stockfish 11 depth-12 line. The two player screens can show lines from a different search. They check the moves actually shown and require both scores to favour the same player.

The `separate_family` counts use validation and test positions from known game families absent from the original 168-position human review. Positions shared between different families, or with an unknown family, stay in the overall counts. These numbers measure how often a detector speaks. Measuring how often a coach agrees with it requires reading those explanations separately.

## Reproduce

From the repository root, point the evaluator to the directory containing the original `registry.sqlite`, game split and reviewed assignments. It checks the input hashes and rebuilds every group from the raw moves. It writes a new report to standard output.

```sh
uv run python -m benchmarks.factor_calibration.evaluate_group_lines "$DATASET" > /tmp/group-lines.json
jq -s '.[0].groups == .[1].groups' benchmarks/factor_calibration/group-line-coverage.json /tmp/group-lines.json
```

To check each example with a fresh, single-threaded Stockfish 11 search, set `SPOT64_COACH_STOCKFISH_PATH` to the engine and run `uv run pytest -q tests/unit/test_group_lines.py`. The same test file sends the recorded cases through Analysis Board and Game Review and replays their citations.
