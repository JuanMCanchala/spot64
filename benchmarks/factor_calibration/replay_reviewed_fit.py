"""Replay the reviewed fit on the original 13 factors and signed scores.

Run with Python 3.12 or later. Pass the factor-clusters-v1 directory.
Use --refit on the research host (numpy, pandas and scikit-learn) to rebuild
the parameters from the normalized table and check them before writing them.
"""

import argparse
import csv
import json
import math
from pathlib import Path

MODEL = Path(__file__).resolve().parents[2] / "src/spot64/explanations/reviewed-fit.json"
TERMS = (
    "Material",
    "Imbalance",
    "Pawns",
    "Knights",
    "Bishops",
    "Rooks",
    "Queens",
    "Mobility",
    "King safety",
    "Threats",
    "Passed",
    "Space",
    "Initiative",
)


def refit(parents_path, assignments_path):
    import numpy as np
    import pandas as pd
    from sklearn.mixture import GaussianMixture

    parents = pd.read_csv(parents_path)
    train = parents[parents.partition == "train"]
    centers = train.groupby("group")[list(TERMS)].mean().to_numpy()
    data = pd.read_csv(assignments_path)
    values = np.ascontiguousarray(data[list(TERMS)])
    best_bic = math.inf
    best = None
    for seed in (64, 148):
        model = GaussianMixture(n_components=56, reg_covar=0.0001, max_iter=250, random_state=seed)
        model.fit(values)
        bic = model.bic(values)
        if model.converged_ and bic < best_bic:
            best, best_bic = model, bic
    if best is None:
        raise ValueError("Neither original fit converged")
    components = []
    for weight, mean, precision in zip(
        best.weights_, best.means_, best.precisions_cholesky_, strict=True
    ):
        components.append(
            {
                "mean": mean.tolist(),
                "precision": precision.T.tolist(),
                "bias": float(np.log(weight) + np.log(precision.diagonal()).sum()),
            }
        )
    return {
        "terms": list(TERMS),
        "parent_centers": centers.tolist(),
        "parent": 2,
        "components": components,
    }


def component_number(values, components):
    scores = []
    for component in components:
        delta = [a - b for a, b in zip(values, component["mean"], strict=True)]
        distance = sum(math.sumprod(delta, row) ** 2 for row in component["precision"])
        scores.append(component["bias"] - distance / 2)
    return scores.index(max(scores))


def read_index(path):
    with path.open(newline="") as source:
        rows = {}
        for row in csv.DictReader(source):
            key = row["position_id"]
            if key in rows:
                raise ValueError(f"Repeated position {key} in {path}")
            rows[key] = row
        return rows


def replay(model, parents, assignments, raw):
    if list(TERMS) != model["terms"] or len(model["components"]) != 56:
        raise ValueError("Expected the reviewed 13 factors and 56 components")
    expected_ids = {key for key, row in parents.items() if int(row["group"]) == model["parent"]}
    if expected_ids != assignments.keys() or len(assignments) != 29_885:
        missing = sorted(expected_ids - assignments.keys())
        extra = sorted(assignments.keys() - expected_ids)
        raise ValueError(f"Expected 29,885 reviewed positions. Missing {missing}, extra {extra}")
    differences = 0
    for key, row in parents.items():
        score = float(row["score"])  # Pawns, from White's point of view.
        if not math.isfinite(score) or abs(score) < 0.5:
            raise ValueError(f"Unexpected signed score for position {key}: {score}")
        values = [float(raw[key][term]) / score for term in TERMS]
        distances = [math.dist(values, center) for center in model["parent_centers"]]
        parent = distances.index(min(distances))
        if parent != int(row["group"]):
            print(f"Position {key}: parent {parent}, expected {row['group']}")
            differences += 1
        if key in assignments:
            actual = component_number(values, model["components"])
            expected = int(assignments[key]["component"])
            if actual != expected:
                print(f"Position {key}: group {actual}, expected {expected}")
                differences += 1
    print(
        f"{len(parents):,} parent assignments, {len(assignments):,} reviewed assignments, "
        f"{differences:,} differences"
    )
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("factor_clusters", type=Path)
    parser.add_argument("--model", type=Path, default=MODEL)
    parser.add_argument("--refit", action="store_true")
    args = parser.parse_args()
    half = args.factor_clusters / "signed-score-patterns/half-pawn"
    parents = half / "clustered-positions.csv"
    assignments = half / "big-cluster/four-tests/explore-56/assignments.csv"
    model = refit(parents, assignments) if args.refit else json.loads(args.model.read_text())
    differences = replay(
        model,
        read_index(parents),
        read_index(assignments),
        read_index(args.factor_clusters / "positions.csv"),
    )
    if differences:
        raise SystemExit(1)
    if args.refit:
        args.model.write_text(json.dumps(model, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
