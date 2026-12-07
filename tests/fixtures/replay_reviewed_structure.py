"""Replay issue 222 against the local archive. Pass the classic-chess-annotated directory.

Example: uv run python tests/fixtures/replay_reviewed_structure.py /path/to/classic-chess-annotated
"""

import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import chess

from spot64.explanations.reviewed_structure import GROUPS, find


def replay(root: Path) -> None:
    fit = (
        root
        / "factor-clusters-v1/signed-score-patterns/half-pawn/big-cluster"
        / "four-tests/explore-56/assignments.csv"
    )
    fixture = Path(__file__).with_name("reviewed_structure.json")
    examples = {r["position_id"]: r for r in json.loads(fixture.read_text())}
    with (root / "coach-experiment-v1/game_split.csv").open() as stream:
        families = {int(r["game_id"]): int(r["group"]) for r in csv.DictReader(stream)}
    hits = Counter()
    total = Counter()
    seen_families = defaultdict(set)
    hit_families = defaultdict(set)
    with sqlite3.connect(f"{(root / 'registry.sqlite').as_uri()}?mode=ro", uri=True) as db:
        games = defaultdict(set)
        for game, pid in db.execute(
            "SELECT game_id, before_id FROM notes UNION SELECT game_id, after_id FROM notes"
        ):
            games[pid].add(game)
        with fit.open() as stream:
            for row in csv.DictReader(stream):
                group = int(row["component"])
                if group not in GROUPS:
                    continue
                pid = int(row["position_id"])
                fen, score, pv = db.execute(
                    "SELECT p.fen, e.cp_white, e.pv_uci FROM positions p JOIN engine e "
                    "ON e.position_id = p.id WHERE p.id = ? AND e.depth = 12",
                    (pid,),
                ).fetchone()
                assert fen == row["fen"]
                board = chess.Board(fen)
                snapshots = [board.copy()]
                for move in pv.split():
                    assert board.parse_uci(move) in board.legal_moves
                    board.push_uci(move)
                    if len(snapshots) <= 12:
                        snapshots.append(board.copy())
                result = find(group, snapshots, score)
                total[group] += 1
                hits[group] += result is not None

                # Count a family only if all linked games map to the same known family.
                mapped = {families.get(g) for g in games[pid]}
                if len(mapped) == 1 and None not in mapped:
                    seen_families[group].update(mapped)
                    if result:
                        hit_families[group].update(mapped)
                if pid in examples:
                    example = examples.pop(pid)
                    assert (group, fen, score, pv.split()[:12]) == (
                        example["group"],
                        example["fen"],
                        example["cp_white"],
                        example["pv"].split(),
                    ), pid
                    assert mapped == {example["game_family"]}, pid
                    headers = json.loads(
                        db.execute(
                            "SELECT headers FROM games WHERE id = ?", (min(games[pid]),)
                        ).fetchone()[0]
                    )
                    assert example["game"] == f"{headers['White']} – {headers['Black']}", pid
                    assert (list(result) if result else None) == example["expected"], pid
    assert not examples, f"Fixture positions absent from archive: {sorted(examples)}"
    print("Group   Hits   Misses   Positions   Families with hits / examined")
    for group in sorted(GROUPS):
        print(
            f"{group:5} {hits[group]:6} {total[group] - hits[group]:8} {total[group]:11} "
            f"{len(hit_families[group]):12} / {len(seen_families[group])}"
        )
    print(
        f"All {len(GROUPS)} groups: {hits.total()} hits, {total.total() - hits.total()} misses; "
        f"{len(set().union(*hit_families.values()))} of "
        f"{len(set().union(*seen_families.values()))} identified families have a hit."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    replay(parser.parse_args().archive.resolve())
