"""Move notation shared by the narrator validator and saved lesson reader."""

import re
from dataclasses import dataclass

import chess

SQUARE_TOKEN = r"(?-i:[a-h][1-8])"
UCI_TOKEN = (
    rf"(?-i:(?<![\w-])(?P<origin>{SQUARE_TOKEN})[-x]?(?P<target>{SQUARE_TOKEN})"
    r"(?:=?(?P<promotion>[qrbnQRBN]))?(?![\w-]))"
)
SAN_TOKEN = (
    r"(?-i:(?<![\w-])(?P<san>O-O-O|O-O|0-0-0|0-0|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]"
    r"|[PNBRQK]?@[a-h][1-8]|[a-h]x[a-h][1-8](?:=?[QRBN])?|[a-h][1-8]=?[QRBN]|[a-h][1-8](?=[+#]))"
    r"(?P<suffix>[+#])?(?![\w-]))"
)
_MOVE_ADVERB = r"(?:[a-z]+ly|now|next|here|first|then|at once|straight away|afterwards?)"
_MODIFIERS = rf"(?:{_MOVE_ADVERB}\s+)*"
_ACTION = (
    r"(?:plays?|played|repl(?:y|ies|ied)|answers?|answered|continues?|continued|responds?|responded)"
    rf"\s+{_MODIFIERS}(?:with\s+{_MODIFIERS})?"
)
SIDE_MOVE = rf"\b(?P<side>white|black)\s+{_MODIFIERS}(?:(?:can|will|may)\s+{_MODIFIERS})?{_ACTION}"
# Without a move cue a bare square can also name the location of a piece.
_BARE_PAWN = rf"(?<![\w-])(?P<pawn>{SQUARE_TOKEN})(?![\w-])"
_MOVE = rf"(?:{UCI_TOKEN}(?P<uci_suffix>[+#])?|{SAN_TOKEN})"
# PGN permits symbolic annotations on a move and numeric annotation glyphs
# after it. They describe the move without consuming another ply.
_ANNOTATIONS = r"(?:[!?]{1,2}|[‼⁇⁉⁈])?(?:\s*\$\d+)*"
_TOKEN = re.compile(rf"(?:{_MOVE}|{_BARE_PAWN}){_ANNOTATIONS}")
_SEQUENCE_GAP = re.compile(
    rf"\s*(?:{_MOVE_ADVERB}\b\s*)*(?:(?P<punct>[,;])\s*)?"
    rf"(?:(?:and\s+)?then\s+|(?P<and>and)\s+|followed\s+by\s+|→\s*)?(?:{_MOVE_ADVERB}\s+)*",
    re.IGNORECASE,
)
# After a clause boundary a square can be the subject of ordinary prose.
# Another move, list connective or trailing prepositional phrase continues
# the move instruction instead ("and e5 followed by Nf3", "and e5 to reply").
_SQUARE_PREDICATE = re.compile(
    rf"(?:(?:{_MOVE_ADVERB}|still|also|already|no longer)\s+)*"
    r"(?:is|was|has|had|can|could|will|would|may|might|became|fell|stood|"
    r"(?!(?:afterwards|followed)\b)[a-z]+(?:s|ed))\b",
    re.IGNORECASE,
)
_MENTION = re.compile(
    rf"(?P<cue>{SIDE_MOVE}|\b{_ACTION}|\b(?:follow|after)\s+"
    r"|\b(?:line|variation|continuation)(?:\s+(?:is|goes))?[:\s]+)?"
    rf"(?P<number>(?<!\w)\d+\.(?:\.\.)?\s*)?(?:{_MOVE}|{_BARE_PAWN}){_ANNOTATIONS}",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DisplayedPly:
    board: chess.Board
    move: chess.Move
    san: str

    def matches(self, token: re.Match[str]) -> bool:
        if number := token.groupdict().get("number"):
            numbered_side = chess.BLACK if number.rstrip().endswith("...") else chess.WHITE
            if self.board.turn != numbered_side or self.board.fullmove_number != int(
                number.partition(".")[0]
            ):
                return False
        if side := token.groupdict().get("side"):
            if (side.lower() == "white") != self.board.turn:
                return False
        if origin := token["origin"]:
            uci = origin + token["target"] + (token["promotion"] or "").lower()
            return self.move.uci() == uci and (
                not token["uci_suffix"] or self.san.endswith(token["uci_suffix"])
            )
        try:
            move = self.board.parse_san(token["san"] or token["pawn"])
        except ValueError:
            return False
        return move == self.move and (not token["suffix"] or self.san.endswith(token["suffix"]))


@dataclass(frozen=True)
class DisplayedLine:
    plies: tuple[DisplayedPly, ...]
    end: chess.Board

    @classmethod
    def replay(cls, root: chess.Board, moves: tuple[str, ...]) -> "DisplayedLine":
        board = root.copy(stack=False)
        plies = []
        for uci in moves:
            move = board.parse_uci(uci)
            plies.append(DisplayedPly(board.copy(stack=False), move, board.san(move)))
            board.push(move)
        return cls(tuple(plies), board)

    def supports_moves(self, text: str) -> bool:
        previous_end: int | None = None
        instructed = False
        possible: set[int] = set()
        for token in _MENTION.finditer(text):
            gap: str | None = (
                text[previous_end : token.start()] if previous_end is not None else None
            )
            linked: re.Match[str] | None = _SEQUENCE_GAP.fullmatch(gap) if gap is not None else None
            next_instruction = bool(instructed and token["cue"] and gap and gap.strip() == ".")
            # A square in prose can name a location. Within a move list it
            # names a pawn move, even when only the first ply has a number.
            if token["pawn"] and not (token["cue"] or token["number"]):
                following = text[token.end() :].lstrip()
                if not linked or (
                    (linked["and"] or linked["punct"])
                    and _SQUARE_PREDICATE.match(following)
                    and not _MENTION.match(following)
                ):
                    previous_end = None
                    continue
            indices = {i for i, ply in enumerate(self.plies) if ply.matches(token)}
            if linked or next_instruction:
                indices.intersection_update(i + 1 for i in possible)
            if not indices:
                return False
            possible = indices
            previous_end = token.end()
            instructed = bool(token["cue"] or (instructed and linked))
        return True

    @staticmethod
    def is_move(word: str) -> bool:
        return _TOKEN.fullmatch(word) is not None

    def at_ply(self, word: str, index: int) -> bool:
        token = _TOKEN.fullmatch(word)
        return bool(self.plies and token and self.plies[index].matches(token))
