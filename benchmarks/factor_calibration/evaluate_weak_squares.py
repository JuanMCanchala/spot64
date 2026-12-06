"""Rebuild the group 25 cases from the annotated-game registry and the reviewed fit."""

import argparse
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import chess

from spot64.explanations.weak_squares import find_weak_square

from .replay_reviewed_fit import read_index, verify_boards

FIT = Path("factor-clusters-v1/signed-score-patterns/half-pawn/big-cluster/four-tests/explore-56")


def select_positions(assignments, games, family_split, reviewed):
    reviewed_families = {family_split[g][0] for pid in reviewed for g in games[pid]}
    seen = set()
    selected = []
    counts = Counter(reviewed_positions=len(reviewed), reviewed_families=len(reviewed_families))
    for key in sorted(assignments, key=int):
        row = assignments[key]
        if row["component"] != "25":
            continue
        counts["group_25"] += 1
        if row["partition"] not in ("validation", "test"):
            continue
        counts["validation_or_test"] += 1
        pid = int(key)
        memberships = {family_split[g] for g in games.get(pid, ())}
        if len(memberships) != 1:
            counts["ambiguous_or_missing_family"] += 1
            continue
        family, split = memberships.pop()
        if split != row["partition"]:
            raise ValueError(f"Partition differs from the game split for {pid}")
        if family in reviewed_families:
            counts["reviewed_family"] += 1
        elif family in seen:
            counts["later_in_family"] += 1
        else:
            seen.add(family)
            selected.append((row, family, min(games[pid])))
            counts[split] += 1
    return selected, counts


def read_case(db, row, family, game_id):
    pid = int(row["position_id"])
    fen, score, uci, san, depth = db.execute(
        """SELECT fen, cp_white, pv_uci, pv_san, depth FROM positions
           JOIN engine ON position_id = positions.id WHERE positions.id = ?""",
        (pid,),
    ).fetchone()
    board = chess.Board(fen)
    if fen != row["fen"] or score != round(100 * float(row["score"])) or depth != 12:
        raise ValueError(f"Assessment differs from fit for {pid}")
    line = uci.split()
    if not line or san != board.variation_san(chess.Move.from_uci(move) for move in line):
        raise ValueError(f"Registry line differs from replay for {pid}")
    evidence = find_weak_square(fen, line, int(row["component"]), score)
    # When two notes touch this board, prefer the move out of it. The note on
    # the incoming move can discuss an entirely different decision.
    note = db.execute(
        """SELECT notes.id, san, before_id, comment, headers, book, title, source_url
           FROM notes JOIN games ON games.id = game_id JOIN books ON slug = book
           WHERE game_id = ? AND (before_id = ? OR after_id = ?)
           ORDER BY before_id != ?, notes.id LIMIT 1""",
        (game_id, pid, pid, pid),
    ).fetchone()
    note_id, attached, before_id, comment, headers, book, title, url = note
    players = json.loads(headers)
    return {
        "id": pid,
        "family": family,
        "partition": row["partition"],
        "game_id": game_id,
        "game": f"{players.get('White', '?')} – {players.get('Black', '?')}",
        "fen": fen,
        "side_to_move": "White" if board.turn else "Black",
        "cp_white": score,
        "pv_uci": uci,
        "pv_san": san,
        "entry_ply": len(evidence.line) if evidence else None,
        "explanation": evidence.explanation() if evidence else None,
        "book": book,
        "title": title,
        "source_url": url,
        "note_id": note_id,
        "attached": attached,
        "relation": "from" if before_id == pid else "into",
        "note": comment,
    }


def evaluate(root):
    fit = root / FIT
    assignments = read_index(fit / "assignments.csv")
    verify_boards(assignments)
    packet = (fit / "motif-map/review/all-groups.html").read_text(encoding="utf-8")
    ids = re.findall(r"Book annotation</b> · Position (\d+)", packet)
    reviewed = set(map(int, ids))
    if len(ids) != 168 or len(reviewed) != 168 or not set(ids) <= assignments.keys():
        raise ValueError("Expected all 168 distinct reviewed positions")
    by_group = Counter(assignments[key]["component"] for key in ids)
    if len(by_group) != 56 or set(by_group.values()) != {3}:
        raise ValueError("Expected three reviewed positions in each of the 56 groups")
    with (root / "coach-experiment-v1/game_split.csv").open(encoding="utf-8", newline="") as source:
        families = {
            int(r["game_id"]): (int(r["group"]), r["split"]) for r in csv.DictReader(source)
        }
    uri = (root / "registry.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        games = defaultdict(set)
        for pid, gid in db.execute(
            "SELECT before_id, game_id FROM notes UNION SELECT after_id, game_id FROM notes"
        ):
            games[pid].add(gid)
        if not reviewed <= games.keys():
            raise ValueError("Missing game for a reviewed position")
        selected, counts = select_positions(assignments, games, families, reviewed)
        (engine,) = (
            json.loads(config) for (config,) in db.execute("SELECT config FROM engine_settings")
        )
        if engine["name"].split()[:2] != ["Stockfish", "11"] or engine["multipv"] != 1:
            raise ValueError("Expected single-PV Stockfish 11 registry assessments")
        cases = [read_case(db, *args) for args in selected]
    counts["matched"] = sum(c["entry_ply"] is not None for c in cases)
    return {"engine": engine, "selection": dict(counts), "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.dataset), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
