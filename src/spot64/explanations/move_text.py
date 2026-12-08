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
# Parenthetical words can appear between the side, verb and move. Keep their
# text so a chess move mentioned inside an aside still gets its own check.
_ASIDE = r"(?:,\s*[^,.!?;()\n]+,|\([^.!?;()\n]*\)|[—-][^.!?;—\n-]+[—-])"
_ASIDES = re.compile(_ASIDE)
_RELATIVE_TIME = re.compile(r"\b(before|after)\b", re.I)
_TIMED_ASIDE = rf"(?=[(,—-]\s*(?:before|after)\b){_ASIDE}"
_SPACE = rf"(?:\s*(?:{_ASIDE}\s*)+|\s+)"
_MOVE_ADVERB = r"(?:[a-z]+ly|now|next|here|first|then|at once|straight away|afterwards?)"
_MODIFIERS = rf"(?:{_MOVE_ADVERB}{_SPACE})*"
_CONTINUATION_VERB = r"(?:repl(?:y|ies|ied)|answer(?:s|ed)?|continu(?:e|es|ed)|respond(?:s|ed)?)"
_BETWEEN = rf"{_SPACE}{_MODIFIERS}"
_ACTION = rf"(?:plays?|played|{_CONTINUATION_VERB}){_BETWEEN}(?:with{_BETWEEN})?"
SIDE_MOVE = rf"\b(?P<side>white|black){_BETWEEN}(?:(?:can|will|may){_BETWEEN})?{_ACTION}"
# Without a move cue a bare square can also name the location of a piece.
_BARE_PAWN = rf"(?<![\w-])(?P<pawn>{SQUARE_TOKEN})(?![\w-])"
_MOVE = rf"(?:{UCI_TOKEN}(?P<uci_suffix>[+#])?|{SAN_TOKEN})"
# PGN permits symbolic annotations on a move and numeric annotation glyphs
# after it. They describe the move without consuming another ply.
_ANNOTATIONS = r"(?:[!?]{1,2}|[‼⁇⁉⁈])?(?:\s*\$\d+)*"
_TOKEN = re.compile(rf"(?:{_MOVE}|{_BARE_PAWN}){_ANNOTATIONS}")
# Brace comments may span lines. In numbered movetext, a semicolon
# introduces a comment through the end of its line (including at EOF).
_BRACE_COMMENT = r"\{[^}]*\}"
_BRACED_ANNOTATIONS = re.compile(rf"(?:\s*(?:{_BRACE_COMMENT}|\$\d+))+")
_PGN_ANNOTATIONS = re.compile(rf"(?:\s*(?:{_BRACE_COMMENT}|;[^\r\n]*|\$\d+))+")
_ORDER_CUE = re.compile(rf"\b(?:{_CONTINUATION_VERB}|then|next)\b", re.I)
# Punctuation sets off an aside from the instruction it modifies. Within an
# unfinished aside "on c3" names a square. After the aside a lone "e5" is a
# pawn move. An ordinary main clause ("Then look at ...") has its own verb.
_NEXT_SENTENCE = re.compile(
    r"(?:^|[.!?;:,\n])\s*(?:and\s+)?(?:then|next|in reply|after (?:that|this))\b"
    rf"(?:\s*{_ASIDE})*\s*[:,]?\s*{_MODIFIERS}\Z",
    re.I,
)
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
    rf"(?P<prefix>(?:{_TIMED_ASIDE}\s*,?\s*)*)"
    rf"(?P<cue>{SIDE_MOVE}|\b{_ACTION}|\b(?:follow|before|after)\s+"
    r"|\b(?:line|variation|continuation)(?:\s+(?:is|goes))?[:\s]+)?"
    rf"(?P<number>(?<!\w)\d+\.(?:\.\.)?\s*)?(?:{_MOVE}|{_BARE_PAWN}){_ANNOTATIONS}"
    rf"(?P<suffix_asides>(?:\s*{_TIMED_ASIDE})*)",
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
        return self._supports_moves(text, range(len(self.plies)))

    def _supports_moves(self, text: str, available: range) -> bool:
        previous_end: int | None = None
        numbered = False
        cursor = 0
        possible: set[int] = set()
        while token := _MENTION.search(text, cursor):
            gap: str | None = (
                text[previous_end : token.start()] if previous_end is not None else None
            )
            linked: re.Match[str] | None = _SEQUENCE_GAP.fullmatch(gap) if gap is not None else None
            numbered = bool(token["number"] or (numbered and linked))
            annotations = _PGN_ANNOTATIONS if numbered else _BRACED_ANNOTATIONS
            trailing = annotations.match(text, token.end())
            cursor = trailing.end() if trailing else token.end()
            if numbered and text[cursor:].lstrip().startswith("{"):
                return False
            cue = token["cue"] or ""
            next_instruction = gap is not None and bool(
                _NEXT_SENTENCE.search(gap) or _ORDER_CUE.search(_ASIDES.sub(" ", cue))
            )
            # A square in prose can name a location. Within a move list it
            # names a pawn move, even when only the first ply has a number.
            if token["pawn"] and not (token["cue"] or token["number"]):
                following = text[cursor:].lstrip()
                if (not linked and not next_instruction) or (
                    (next_instruction or (linked and (linked["and"] or linked["punct"])))
                    and _SQUARE_PREDICATE.match(following)
                    and not _MENTION.match(following)
                ):
                    cursor = token.end()
                    # A square named in prose is not a new move. A later
                    # explicit reply still follows the last move we matched.
                    continue
            indices = {i for i in available if self.plies[i].matches(token)}
            # In "Qc4 after White plays Qc8+" the two moves are related in
            # time, but do not have to occupy consecutive plies.
            connector = (gap or "").strip(" ,\t")
            if gap is not None and not connector and _RELATIVE_TIME.fullmatch(cue.strip()):
                connector = cue.strip()
            if _RELATIVE_TIME.fullmatch(connector):
                if connector.lower() == "after":
                    indices = {i for i in indices if i < max(possible)}
                else:
                    indices = {i for i in indices if i > min(possible)}
            elif linked or next_instruction:
                indices.intersection_update(i + 1 for i in possible)
            # A parenthesis can introduce the instruction, interrupt it or
            # follow its move. Each placement qualifies the same candidate ply.
            modifiers = " ".join((token["prefix"], cue, token["suffix_asides"]))
            for aside in _ASIDES.finditer(modifiers):
                clauses = _RELATIVE_TIME.split(aside[0][1:-1])
                if not self._supports_moves(clauses[0], available):
                    return False
                # A move played after an event needs that event earlier in
                # the same line. A move played before it needs it later.
                for relation, clause in zip(clauses[1::2], clauses[2::2], strict=True):
                    indices = {
                        i
                        for i in indices
                        if self._supports_moves(
                            relation + clause,
                            range(available.start, i)
                            if relation.lower() == "after"
                            else range(i + 1, available.stop),
                        )
                    }
            if not indices:
                return False
            possible = indices
            previous_end = cursor
        return True

    @staticmethod
    def is_move(word: str) -> bool:
        return _TOKEN.fullmatch(word) is not None

    def at_ply(self, word: str, index: int) -> bool:
        token = _TOKEN.fullmatch(word)
        return bool(self.plies and token and self.plies[index].matches(token))
