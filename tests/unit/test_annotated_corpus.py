"""Descriptive notation, book reading and comment alignment for the annotated corpus."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import tomllib
from pathlib import Path
from types import ModuleType

import chess
import pytest

from spot64.learning.annotated_corpus.books import BookLayout, read_games
from spot64.learning.annotated_corpus.corpus import Game, Rejection, replay, report
from spot64.learning.annotated_corpus.descriptive import DescriptiveError, Origins, parse_move
from spot64.learning.annotated_corpus.sentences import split_sentences

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "annotated_corpus"
    / "chess_strategy_game1.txt"
)
CHESS_STRATEGY = BookLayout(
    header=re.compile(r"^\s+GAME No\. (?P<number>\d+)\.?\s*$"), separator=None
)


def _play(texts: list[str]) -> tuple[chess.Board, Origins, list[str]]:
    board = chess.Board()
    origins = Origins(board)
    sans = []
    for text in texts:
        move = parse_move(board, text, origins.squares).move
        sans.append(board.san(move))
        origins.push(board, move)
        board.push(move)
    return board, origins, sans


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        # Ranks count from the mover's side: Black's "P-K4" is e5.
        (["P-K4", "P-K4", "Kt-KB3", "Kt-QB3"], ["e4", "e5", "Nf3", "Nc6"]),
        # Spaced print and the × sign read the same as the compact form.
        (["P - Q 4", "P - Q 4", "P - Q B 4", "P × P"], ["d4", "d5", "c4", "dxc4"]),
        (["P-K4", "P-Q4", "PxP", "QxP"], ["e4", "d5", "exd5", "Qxd5"]),
        (
            ["P-K4", "P-K4", "Kt-KB3", "Kt-KB3", "B-B4", "B-B4", "Castles", "Castles"],
            ["e4", "e5", "Nf3", "Nf6", "Bc4", "Bc5", "O-O", "O-O"],
        ),
    ],
)
def test_moves_convert_to_san(texts: list[str], expected: list[str]) -> None:
    assert _play(texts)[2] == expected


def test_a_rook_is_named_by_the_side_it_started_on() -> None:
    # After castling the king's rook stands on f1 and both rooks reach e1.
    board, origins, _ = _play(
        [
            "P-K4",
            "P-K4",
            "Kt-KB3",
            "Kt-QB3",
            "B-B4",
            "B-B4",
            "Castles",
            "Kt-B3",
            "P-Q3",
            "P-Q3",
            "Kt-B3",
            "Castles",
            "B-K3",
            "B-K3",
            "Q-Q2",
            "Q-Q2",
        ]
    )
    assert board.san(parse_move(board, "KR-K1", origins.squares).move) == "Rfe1"
    assert board.san(parse_move(board, "QR-K1", origins.squares).move) == "Rae1"
    with pytest.raises(DescriptiveError, match="ambiguous between Rae1, Rfe1"):
        parse_move(board, "R-K1", origins.squares)


def test_two_fitting_moves_are_rejected_with_both_named() -> None:
    board, origins, _ = _play(["P-K4", "P-K4", "Kt-KB3", "Kt-QB3", "B-B4", "B-B4"])
    # Kt-Kt5 fits Ng5 only; P-Q3 fits d3 only; "P-Kt3" fits b3 and g3.
    with pytest.raises(DescriptiveError, match=r"ambiguous between b3, g3"):
        parse_move(board, "P-Kt3", origins.squares)


def test_no_fitting_move_is_rejected() -> None:
    with pytest.raises(DescriptiveError, match="no legal move fits"):
        parse_move(chess.Board(), "Q-R5", Origins(chess.Board()).squares)


def test_a_missing_check_mark_tells_a_quiet_move_from_a_check() -> None:
    # 1.e4 e6 2.d4 d5 3.Nc3 Nf6: "B-Kt5" fits Bb5+ and Bg5; without "ch" it is Bg5.
    board, origins, _ = _play(["P-K4", "P-K3", "P-Q4", "P-Q4", "Kt-QB3", "Kt-KB3"])
    parsed = parse_move(board, "B-Kt5", origins.squares)
    assert board.san(parsed.move) == "Bg5"
    assert parsed.by_missing_check
    assert board.san(parse_move(board, "B-Kt5ch", origins.squares).move) == "Bb5+"


def test_en_passant_and_promotion() -> None:
    board = chess.Board()
    origins = Origins(board)
    for uci in ["e2e4", "a7a6", "e4e5", "d7d5"]:
        origins.push(board, chess.Move.from_uci(uci))
        board.push_uci(uci)
    assert board.san(parse_move(board, "PxP e.p.", origins.squares).move) == "exd6"
    promotion = chess.Board("8/P6k/8/8/8/8/7K/8 w - - 0 1")
    origins_at = {square: None for square in chess.SQUARES if promotion.piece_at(square)}
    assert promotion.san(parse_move(promotion, "P-R8=Q", origins_at).move) == "a8=Q"
    with pytest.raises(DescriptiveError):
        parse_move(promotion, "P-R8", origins_at)


def test_sentences_rebuild_the_comment() -> None:
    comment = "Not QxR, because of Q-B7ch. After 8. KtxP Dr. Lasker played B-Kt5! Why? It wins."
    sentences = split_sentences(comment)
    assert sentences == [
        "Not QxR, because of Q-B7ch.",
        "After 8. KtxP Dr. Lasker played B-Kt5!",
        "Why?",
        "It wins.",
    ]
    assert " ".join(sentences) == comment


def test_a_move_placeholder_does_not_end_a_sentence() -> None:
    comment = (
        "Black loses a tempo by playing 6. ... Kt-B3 at once. Better was KtxKt; 7. ... KtPxKt."
    )
    assert split_sentences(comment) == [
        "Black loses a tempo by playing 6. ... Kt-B3 at once.",
        "Better was KtxKt; 7. ... KtPxKt.",
    ]


def test_the_fixture_game_replays_and_each_comment_sits_after_its_move() -> None:
    games = read_games(FIXTURE.read_text(encoding="utf-8"), CHESS_STRATEGY)
    assert len(games) == 1
    game = replay("lasker_chess_strategy", games[0])
    assert isinstance(game, Game)
    assert (game.white, game.black, game.result) == ("Tartakower", "Burn", "Resigns")
    assert game.sans[:7] == ("e4", "e5", "f4", "Bc5", "Nf3", "d6", "fxe5")
    # The first comment follows 4.PxP: the FEN is the position after fxe5.
    first = next(comment for comment in game.comments if comment.ply > 0)
    assert (first.ply, first.after_san) == (7, "fxe5")
    board = chess.Board()
    for san in game.sans[:7]:
        board.push_san(san)
    assert first.fen == board.fen()
    assert first.sentences[0].startswith("On principle this exchange cannot be commended")
    # Every move is legal from the start and every comment's FEN is on the game's line.
    board = chess.Board()
    fens = [board.fen()]
    for san in game.sans:
        board.push_san(san)
        fens.append(board.fen())
    assert board.fen() == game.final_fen
    for comment in game.comments:
        assert comment.fen == fens[comment.ply]
        assert " ".join(comment.sentences) == comment.text
    assert report([game]).rejected == {}


def test_a_game_that_does_not_convert_is_rejected_whole() -> None:
    text = FIXTURE.read_text(encoding="utf-8").replace("2. P-KB4", "2. P-KR6", 1)
    result = replay("lasker_chess_strategy", read_games(text, CHESS_STRATEGY)[0])
    assert isinstance(result, Rejection)
    assert result.kind == "no legal move fits"
    assert "ply 3" in result.reason


def _book(body: str) -> str:
    start, end = (
        "*** START OF THE PROJECT GUTENBERG EBOOK X ***",
        "*** END OF THE PROJECT GUTENBERG EBOOK X ***",
    )
    return f"{start}\n{body}\n{end}\n"


def test_headers_in_either_case_and_indent_and_a_numbered_result() -> None:
    layout = BookLayout(
        header=re.compile(r"(?i)^\s*GAME No\. (?P<number>\d+)\.?\s*$"),
        separator=None,
    )
    body = "\n".join(
        [
            "                GAME No. 1",
            "          1. P-K4         P-K4",
            "          2. Resigns.",
            "GAME NO. 2.",
            "          1. P-Q4         P-Q4",
            "Prose under game 2.",
            "                   GAME No. 3",
            "          1. P-QB4",
        ]
    )
    games = read_games(_book(body), layout)
    assert [game.number for game in games] == ["1", "2", "3"]
    assert (games[0].moves, games[0].result, games[0].comments) == (["P-K4", "P-K4"], "Resigns", [])
    assert games[1].comments == [(2, "Prose under game 2.")]


SEPARATED = BookLayout(
    header=re.compile(r"^GAME (?P<number>\d+)"), separator=re.compile(r"^TABLE OF OPENINGS$")
)


def _two_games(*first: str) -> str:
    second = ["GAME 2", "    1. P-Q4    P-Q4", "    Drawn."]
    return _book("\n".join(["GAME 1", "    1. P-K4    P-K4", *first, *second]))


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        ("    2. P-K sq", "'P-K sq' is not a move text"),
        ("    2. Kt-KB3    Kt-Q sq", "'Kt-Q sq' is not a move text"),
        ("    2. Kt-KB3\n                        Kt-Q sq", "'Kt-Q sq' is not a move text"),
        # A variation set like a move row: the layout cannot tell it from a move.
        ("    2. Kt-KB3 and White is better", "is not a move text"),
        # A move row that lost its indent.
        ("2. Kt-KB3    Kt-QB3", "move row without indent"),
        ("    2. P-Q9", "not a descriptive move"),
        ("    2. P-K4", "no legal move fits"),
        ("    2. KQ-K2", "'K' cannot qualify 'Q'"),
        ("    2. QK-K2", "'Q' cannot qualify 'K'"),
        ("    Resigns.\n    2. Kt-KB3", "after the result"),
    ],
)
def test_a_final_move_row_that_is_not_read_rejects_the_game_alone(row: str, reason: str) -> None:
    games = read_games(_two_games(row, "    Resigns."), SEPARATED)
    first, second = (replay("test", game) for game in games)
    assert isinstance(first, Rejection)
    assert reason in first.reason
    assert isinstance(second, Game)
    assert second.sans == ("d4", "d5")


def test_prose_variations_stay_prose() -> None:
    prose = ["Better was the line", "2. Kt-KB3, Kt-QB3; 3. B-Kt5, with", "2. P-Q4", "to follow."]
    game = read_games(_two_games(*prose, "    Resigns."), SEPARATED)[0]
    assert (game.problem, game.comments) == (None, [(2, " ".join(prose))])


def test_a_mating_move_is_a_move() -> None:
    rows = [
        "    2. B-B4    Kt-QB3",
        "    3. Q-R5    Kt-B3",
        "    4. QxBP mate",
    ]
    result = replay("test", read_games(_two_games(*rows), SEPARATED)[0])
    assert isinstance(result, Game)
    assert result.sans[-1] == "Qxf7#"


def test_commentary_after_the_result_belongs_to_the_final_position() -> None:
    after = ["    Resigns.", "", "The last move left no defence.", "", "[FOOTNOTE: Another game.]"]
    game = replay("test", read_games(_two_games(*after), SEPARATED)[0])
    assert isinstance(game, Game)
    assert [(c.ply, c.text, c.fen) for c in game.comments] == [
        (2, "The last move left no defence.", game.final_fen)
    ]


def test_a_footnote_inside_a_comment_is_dropped_over_its_paragraphs() -> None:
    prose = ["Sound. [Footnote: Two games:", "", "a. X v. Y, 8. ... BxKt", "", "resigns.] Quick."]
    game = read_games(_two_games(*prose), SEPARATED)[0]
    assert (game.problem, game.comments) == (None, [(2, "Sound."), (2, "Quick.")])
    cut = read_games(_two_games("[Footnote: no end", "    2. P-Q4", "    Resigns."), SEPARATED)[0]
    assert cut.problem is not None and "inside a footnote" in cut.problem


def test_the_chapter_after_the_last_game_is_not_commentary() -> None:
    table = ["GAME 1", "    1. P-K4    P-K4", "    Resigns.", "TABLE OF OPENINGS", "", "a. 1. P-K4"]
    games = read_games(_book("\n".join([*table, "    1. P-K4   P-K4"])), SEPARATED)
    assert [(game.problem, game.comments) for game in games] == [(None, [])]


@pytest.mark.parametrize(
    "heading",
    [
        "White: G. A. Thomas. Black: Dr. Tarrasch.  French Defence.",
        "  White: G. A. Thomas.   Black: Dr. Tarrasch.\n\n            French Defence.",
    ],
)
def test_the_opening_label_is_not_part_of_a_name_or_a_comment(heading: str) -> None:
    body = f"GAME 1\n{heading}\n\nAn instructive game.\n    1. P-K4    P-K4\n    Resigns."
    game = read_games(_book(body), SEPARATED)[0]
    assert (game.white, game.black, game.opening, game.comments) == (
        "G. A. Thomas",
        "Dr. Tarrasch",
        "French Defence",
        [(0, "An instructive game.")],
    )


def _parse_at(board: chess.Board, text: str) -> str:
    origins: dict[chess.Square, chess.Square | None] = {
        square: square for square in chess.SQUARES if board.piece_at(square)
    }
    return board.san(parse_move(board, text, origins).move)


ITALIAN_FIANCHETTO = "rnbqk2r/ppppppbp/5np1/8/8/5NP1/PPPPPPBP/RNBQK2R w KQkq - 4 4"
DISCOVERED = "4k3/8/8/8/4B3/8/8/4R1K1 w - - 0 1"
DOUBLE = "4k3/8/8/1p6/4N3/8/8/4R1K1 w - - 0 1"
BACK_RANK = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"


@pytest.mark.parametrize(
    ("fen", "text"),
    [
        (chess.STARTING_FEN, "P-K4e.p."),
        (chess.STARTING_FEN, "P-K4ch"),
        (ITALIAN_FIANCHETTO, "O-Och"),
        (ITALIAN_FIANCHETTO, "Castlesch"),
        (ITALIAN_FIANCHETTO, "Castles mate"),
        (DISCOVERED, "B-B5 double ch"),
        (DISCOVERED, "B-B5 mate"),
        (DISCOVERED, "R-B1 dis ch"),
        (BACK_RANK, "R-R8 dis ch"),
        (BACK_RANK, "R-R7 mate"),
    ],
)
def test_a_mark_that_is_not_true_of_the_move_is_rejected(fen: str, text: str) -> None:
    with pytest.raises(DescriptiveError):
        _parse_at(chess.Board(fen), text)


@pytest.mark.parametrize(
    ("fen", "text", "san"),
    [
        (DISCOVERED, "B-B5 dis ch", "Bf5+"),
        (DOUBLE, "Kt-KB6 double ch", "Nf6+"),
        (BACK_RANK, "R-R8 mate", "Ra8#"),
        (BACK_RANK, "R-R8 ch", "Ra8#"),
        ("5k2/8/8/8/8/8/8/4K2R w K - 0 1", "Castles ch", "O-O+"),
    ],
)
def test_a_mark_that_is_true_of_the_move_converts(fen: str, text: str, san: str) -> None:
    assert _parse_at(chess.Board(fen), text) == san


# --- the build script ---------------------------------------------------
BUILD_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build-annotated-corpus.py"


@pytest.fixture
def build() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_annotated_corpus", BUILD_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_excluded_book_is_neither_a_source_nor_in_the_manifest(build: ModuleType) -> None:
    config = tomllib.loads(build.CONFIG.read_text(encoding="utf-8"))
    manifest = json.loads((build.ROOT / config["output"]["manifest"]).read_text(encoding="utf-8"))
    for sources in (config["sources"], manifest["sources"]):
        assert "lasker_chess_strategy" in sources
        assert not any("capablanca" in source["author"].lower() for source in sources.values())


@pytest.mark.parametrize(
    "caption",
    ["         A    B    C    D    E    F    G    H", "   Diag.  101.", "   Diag. #142"],
)
def test_a_diagram_caption_is_not_commentary(build: ModuleType, caption: str) -> None:
    config = tomllib.loads(build.CONFIG.read_text(encoding="utf-8"))
    layout = build._layout(config["sources"]["lasker_chess_strategy"]["layout"])
    body = f"GAME No. 1\n    1. P-K4    P-K4\n{caption}\n\nSee Diag. 101."
    assert read_games(_book(body), layout)[0].comments == [(2, "See Diag. 101.")]


def test_only_verified_bounded_bytes_are_read(
    build: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Opener:
        def open(self, request: object, timeout: float) -> io.BytesIO:
            return io.BytesIO(b"book")

    monkeypatch.setattr(build.urllib.request, "build_opener", lambda *handlers: Opener())
    target, url = tmp_path / "book.txt", "https://books.example/book.txt"
    good = hashlib.sha256(b"book").hexdigest()
    with pytest.raises(RuntimeError, match="SHA-256"):
        build._fetch(url, target, "0" * 64, 10)
    with pytest.raises(RuntimeError, match="larger than 3 bytes"):
        build._fetch(url, target, good, 3)
    with pytest.raises(RuntimeError, match="not an HTTPS URL"):
        build._fetch("http://books.example/book.txt", target, good, 10)
    assert list(tmp_path.iterdir()) == []
    assert build._fetch(url, target, good, 10) == b"book"
    target.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="SHA-256"):
        build._fetch(url, target, good, 10)
    with pytest.raises(RuntimeError, match="larger than 3 bytes"):
        build._fetch(url, target, good, 3)


@pytest.mark.parametrize(
    ("newurl", "allowed"),
    [
        ("https://books.example/other.txt", True),
        ("http://books.example/other.txt", False),
        ("https://elsewhere.example/book.txt", False),
    ],
)
def test_a_redirect_stays_on_https_and_the_host(
    build: ModuleType, newurl: str, allowed: bool
) -> None:
    handler, request = build._SameHostHttps(), build.Request("https://books.example/book.txt")
    if allowed:
        redirect = handler.redirect_request(request, None, 302, "Found", {}, newurl)
        assert redirect.full_url == newurl
    else:
        with pytest.raises(RuntimeError, match="refused redirect"):
            handler.redirect_request(request, None, 302, "Found", {}, newurl)


def _run_build(build: ModuleType, monkeypatch: pytest.MonkeyPatch, root: Path, count: int) -> None:
    """Build from the fixture game, in a scratch repository and data directory."""
    repo, data = root / "repo", root / "data"
    repo.mkdir(exist_ok=True)
    (data / "raw").mkdir(parents=True, exist_ok=True)
    (data / "raw" / "book.txt").write_bytes(FIXTURE.read_bytes())
    header = r"^\s+GAME No\. (?P<number>\d+)\.?\s*$"
    (repo / "config.toml").write_text(
        f"""
[download]
max_bytes = 100000
[output]
manifest = "manifest.json"
report = "report.md"
[sources.book]
title = "Book"
author = "A"
published = 1915
page = "https://books.example/"
url = "https://books.example/book.txt"
sha256 = "{hashlib.sha256(FIXTURE.read_bytes()).hexdigest()}"
encoding = "utf-8"
licence = "Public domain."
[sources.book.layout]
header = '{header}'
expected_games = {count}
skip = []
""",
        encoding="utf-8",
    )
    monkeypatch.setattr(build, "ROOT", repo)
    monkeypatch.setattr(build, "CONFIG", repo / "config.toml")
    monkeypatch.setattr(build, "_git", lambda *args: "abc" if args[0] == "rev-parse" else "")
    monkeypatch.setattr("sys.argv", ["build", "--data-dir", str(data)])
    build.main()


def test_the_manifest_identifies_the_run_and_a_failed_build_changes_no_output(
    build: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def outputs() -> dict[str, bytes]:
        files = [*(tmp_path / "data" / "corpus").iterdir(), *(tmp_path / "repo").iterdir()]
        return {file.name: file.read_bytes() for file in files if file.name != "config.toml"}

    _run_build(build, monkeypatch, tmp_path, 1)
    before = outputs()
    assert set(before) == {"games.jsonl", "rejections.jsonl", "manifest.json", "report.md"}
    manifest = json.loads(before["manifest.json"])
    config = (tmp_path / "repo" / "config.toml").read_bytes()
    assert (manifest["commit"], manifest["uncommitted_changes"]) == ("abc", False)
    assert manifest["config_sha256"] == hashlib.sha256(config).hexdigest()
    for name in ("games.jsonl", "rejections.jsonl"):
        assert manifest["outputs"][name] == {
            "sha256": hashlib.sha256(before[name]).hexdigest(),
            "bytes": len(before[name]),
        }
    with pytest.raises(RuntimeError, match="the book has 2 headers"):
        _run_build(build, monkeypatch, tmp_path, 2)
    assert outputs() == before
