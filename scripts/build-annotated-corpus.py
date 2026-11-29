#!/usr/bin/env python3
"""Build the corpus of human-annotated public-domain games.

Downloads each book in ``scripts/annotated-corpus.toml`` once into
``<data-dir>/raw``, stops unless its SHA-256 matches, reads its games, replays
every move with python-chess and ties each comment to the position after the
move it follows. Writes ``games.jsonl`` and ``rejections.jsonl`` to
``<data-dir>/corpus``: book text stays outside the repository. Writes the
manifest and the per-source report into the repository.

Run: ``uv run python scripts/build-annotated-corpus.py --data-dir D:/spot64-corpus``
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import logging
import re
import subprocess
import tomllib
import urllib.request
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import urlsplit
from urllib.request import Request

from spot64.learning.annotated_corpus.books import BookLayout, read_games
from spot64.learning.annotated_corpus.corpus import Game, Rejection, SourceReport, replay, report

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "scripts" / "annotated-corpus.toml"
USER_AGENT = "spot64-annotated-corpus-build"

log = logging.getLogger("build-annotated-corpus")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class _SameHostHttps(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only over HTTPS and only to the host that was asked."""

    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Request | None:
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc != urlsplit(req.full_url).netloc:
            raise RuntimeError(f"{req.full_url}: refused redirect to {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read_bounded(stream: BinaryIO, name: str, max_bytes: int) -> bytes:
    data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise RuntimeError(f"{name}: larger than {max_bytes} bytes")
    return data


def _verified(data: bytes, name: str, sha256: str) -> bytes:
    actual = _sha256(data)
    if actual != sha256:
        raise RuntimeError(f"{name}: SHA-256 {actual} does not match the manifest's {sha256}")
    return data


def _replace(target: Path, data: bytes) -> None:
    partial = target.with_name(target.name + ".part")
    partial.write_bytes(data)
    partial.replace(target)


def _fetch(url: str, target: Path, sha256: str, max_bytes: int) -> bytes:
    """The book's verified bytes; only verified bytes enter the cache."""
    if target.exists():
        with target.open("rb") as stream:
            return _verified(_read_bounded(stream, str(target), max_bytes), str(target), sha256)
    if urlsplit(url).scheme != "https":
        raise RuntimeError(f"{url}: not an HTTPS URL")
    log.info("downloading %s", url)
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.build_opener(_SameHostHttps).open(request, timeout=120) as response:
        data = _read_bounded(response, url, max_bytes)
    _verified(data, url, sha256)
    _replace(target, data)
    return data


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _layout(table: dict[str, Any]) -> BookLayout:
    separator = table.get("separator")
    return BookLayout(
        header=re.compile(table["header"]),
        separator=re.compile(separator) if separator is not None else None,
        skip=tuple(re.compile(pattern) for pattern in table["skip"]),
    )


def _jsonl(items: Sequence[Game | Rejection]) -> bytes:
    return "".join(
        json.dumps(dataclasses.asdict(item), ensure_ascii=False) + "\n" for item in items
    ).encode()


def _report_markdown(
    rows: list[tuple[str, dict[str, Any], SourceReport | None]], built: str
) -> str:
    columns = ["Source", "Games found", "Replayed", "Rejected", "Comments", "Sentences", "Moves"]
    columns.append('Decided by missing "ch"')
    lines = [
        "# Annotated-game corpus",
        "",
        f"Built {built} by `scripts/build-annotated-corpus.py` from "
        "`scripts/annotated-corpus.toml`.",
        "The corpus itself (`games.jsonl`, `rejections.jsonl`) is written outside the repository.",
        "",
        "| " + " | ".join(columns) + " |",
        "|---" + "|---:" * (len(columns) - 1) + "|",
    ]
    for source_id, source, result in rows:
        name = f"{source['title']} ({source['published']})"
        if result is None:
            lines.append(f"| {name} | pending |" + " |" * (len(columns) - 2))
            continue
        rejected = result.games_found - result.games_replayed
        cells = [
            name,
            str(result.games_found),
            str(result.games_replayed),
            f"{rejected} ({rejected / result.games_found:.0%})",
            str(result.comments),
            str(result.sentences),
            str(result.moves),
            str(result.by_missing_check),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## Rejections by reason", ""]
    for source_id, source, result in rows:
        if result is None:
            lines.append(f"- `{source_id}`: pending. {source['pending']}")
            continue
        reasons = ", ".join(f"{kind} {count}" for kind, count in result.rejected.items())
        lines.append(f"- `{source_id}`: {reasons or 'none'}.")
    lines += [
        "",
        "A move converts only when exactly one legal move fits its descriptive text. When a",
        'text fits both a checking and a non-checking move and carries no "ch", the',
        "non-checking move is taken; the last column counts those moves. Any other ambiguity",
        "rejects the whole game.",
        "",
        "Only headed games are read. Endgame and middlegame examples printed without a game",
        "header are not part of the corpus.",
        "",
        "Sentences are split by a fixed rule, not by grammar: joined with single spaces they give",
        "the comment back, and a boundary the rule does not know (a lowercase start) stays joined.",
        "",
        "The only book text in the repository is a test fixture: game 1 of the 1915 edition of",
        "*Chess Strategy* (public domain).",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, required=True, help="directory outside the repository"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    data_dir: Path = args.data_dir.resolve()
    if data_dir.is_relative_to(ROOT):
        raise SystemExit(
            f"--data-dir {data_dir} is inside the repository; book text must stay outside it"
        )
    raw_dir, corpus_dir = data_dir / "raw", data_dir / "corpus"
    raw_dir.mkdir(parents=True, exist_ok=True)
    corpus_dir.mkdir(parents=True, exist_ok=True)

    config_bytes = CONFIG.read_bytes()
    config = tomllib.loads(config_bytes.decode())
    max_bytes = config["download"]["max_bytes"]
    built = datetime.now(UTC).strftime("%Y-%m-%d")
    manifest: dict[str, Any] = {
        "built": built,
        "commit": _git("rev-parse", "HEAD"),
        "uncommitted_changes": bool(_git("status", "--porcelain")),
        "config": CONFIG.relative_to(ROOT).as_posix(),
        "config_sha256": _sha256(config_bytes),
        "outputs": {},
        "sources": {},
    }
    rows: list[tuple[str, dict[str, Any], SourceReport | None]] = []
    all_results: list[Game | Rejection] = []
    for source_id, source in config["sources"].items():
        entry: dict[str, Any] = {
            "title": source["title"],
            "author": source["author"],
            "published": source["published"],
        }
        if "layout" not in source:
            entry["pending"] = source["pending"]
            manifest["sources"][source_id] = entry
            rows.append((source_id, source, None))
            continue
        target = raw_dir / source["url"].rsplit("/", 1)[-1]
        data = _fetch(source["url"], target, source["sha256"], max_bytes)
        games = read_games(data.decode(source["encoding"]), _layout(source["layout"]))
        expected = source["layout"]["expected_games"]
        if len(games) != expected:
            raise RuntimeError(
                f"{source_id}: read {len(games)} games, the book has {expected} headers"
            )
        results = [replay(source_id, game) for game in games]
        all_results += results
        summary = report(results)
        entry |= {
            "page": source["page"],
            "url": source["url"],
            "sha256": source["sha256"],
            "licence": source["licence"],
            "games_found": summary.games_found,
            "games_replayed": summary.games_replayed,
            "comments": summary.comments,
            "sentences": summary.sentences,
            "rejected": summary.rejected,
        }
        manifest["sources"][source_id] = entry
        rows.append((source_id, source, summary))
        log.info("%s: %s", source_id, summary)

    # Every source is read and checked; only now does any output change. The
    # manifest goes last: its digests tell whether the records belong to it.
    records = {
        "games.jsonl": _jsonl([item for item in all_results if isinstance(item, Game)]),
        "rejections.jsonl": _jsonl([item for item in all_results if isinstance(item, Rejection)]),
    }
    manifest["outputs"] = {
        name: {"sha256": _sha256(data), "bytes": len(data)} for name, data in records.items()
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    output = config["output"]
    for name, data in records.items():
        _replace(corpus_dir / name, data)
    _replace(corpus_dir / "manifest.json", manifest_bytes)
    _replace(ROOT / output["report"], _report_markdown(rows, built).encode())
    _replace(ROOT / output["manifest"], manifest_bytes)
    log.info("wrote %s and %s; corpus in %s", output["manifest"], output["report"], corpus_dir)


if __name__ == "__main__":
    main()
