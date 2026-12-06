import json

import pytest

from benchmarks.factor_calibration.replay_reviewed_fit import MODEL, component_number


@pytest.mark.parametrize(
    ("score", "factors", "group"),
    [
        # Registry positions 3 and 19. Both are White to move, with opposite evaluations.
        (0.72, [-0.42, 0, -0.14, 0.12, 0.07, -0.21, 0, -0.11, 0.08, -0.08, 0, 0.13, 0], 53),
        (
            -1.05,
            [
                0.0890625,
                -0.24,
                -0.36125,
                -0.1796875,
                -0.2303125,
                0.166875,
                0,
                0.2190625,
                -0.29875,
                -0.193125,
                0,
                0,
                0.0265625,
            ],
            29,
        ),
        # The original fit retained rows where Stockfish printed all zero terms.
        (1, [0] * 13, 1),
    ],
)
def test_reviewed_group_numbers(score, factors, group):
    model = json.loads(MODEL.read_text())
    assert component_number([value / score for value in factors], model["components"]) == group
