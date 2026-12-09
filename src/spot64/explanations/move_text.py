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
_ASIDE = (
    r"(?:,\s*[^,.!?;()\n]+,|\([^()]*\)|—[^—\n]+—|–[^–\n]+–|"
    r"(?<!\w)-\s+[^\n]+?\s+-(?!\w)|-[^-\n]+-)"
)
_ASIDES = re.compile(_ASIDE)
# These parenthetical phrases can be removed without changing who plays
# a move or when. Keep every other phrase for the move checker.
_NEUTRAL_ASIDE = re.compile(
    rf"as expected[!?]?|without hesitation|in this position|after some thought|"
    rf"(?:(?:the|(?:white|black)['’]s)\s+)?best-known defen[cs]e|"
    rf"with the (?:king|queen|rook|bishop|knight|pawn) on {SQUARE_TOKEN}",
    re.I,
)
_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
_PLACE = rf"(?:{'|'.join(_ORDINALS)}|last|\d+(?:st|nd|rd|th))"
_CUE_PLY = re.compile(rf"\b(?P<place>{_PLACE})\b(?![\s-]+(?:ranks?|files?)\b)", re.I)
_LEADING_PLY = re.compile(
    rf"(?:^|[.!?;\n])\s*(?:(?:on|at|as|for)\s+)?(?:the\s+)?(?P<place>{_PLACE})"
    r"(?:\s+(?:move|ply)(?:\s+(?:is|was))?)?\s*[:,]?\s*\Z",
    re.I,
)
_STATED_PLY = re.compile(
    rf"\s+(?:(?:is|was|comes|came|goes|went)\s+(?:the\s+)?)?(?P<place>{_PLACE})"
    r"(?:\s+(?:move|ply))?(?=\s*(?:[,;:.!?)]|$)|\s+and\b)",
    re.I,
)
_TIMING = r"(?:(?:right|just|immediately|directly)\s+)?(?:before|after)"
_RELATIVE_TIME = re.compile(rf"\b({_TIMING})\b", re.I)
_EVENT_TIME = re.compile(
    rf"(?:(?:comes?|came|(?:is|was|are|were)\s+played)\s+)?(?P<time>{_TIMING})"
    r"|(?:(?P<immediate>immediately|directly)\s+)?(?P<active>follows?|precedes?)"
    r"|(?:(?:is|was)\s+)?(?:then\s+)?(?:(?P<immediate_passive>immediately|directly)\s+)?"
    r"(?P<passive>followed|preceded)\s+"
    r"(?:(?P<immediate_by>immediately|directly)\s+)?by",
    re.I,
)
_ORDER_WORD = re.compile(r"\b(?:before|after|follow(?:s|ed|ing)?|preced(?:es?|ed|ing))\b", re.I)
_OPENING_ORDER = re.compile(r"\b(?:before|after|following|preceding)\s*\Z", re.I)
_CLAUSE_END = re.compile(r"[.!?;\n]")
_INDEPENDENT_INTRO = re.compile(
    r"(?:(?:then|next)\s+)?(?:look\s+at\s+how|consider|notice\s+how)|the\s+plan\s+is|"
    r"(?:the\s+)?(?:line|variation)\s+ends\s+with|the\s+reply\s+is|the|"
    r"the\s+engine['’]s\s+mating|the\s+threat\s+starts\s+with",
    re.I,
)
_LEADING_TIME = re.compile(rf"(?:^|(?P<boundary>[.!?;\n]))\s*(?P<time>{_TIMING})\s*\Z", re.I)
_TIMED_ASIDE = rf"(?=[(,–—-]\s*{_TIMING}\b){_ASIDE}"
_SPACE = rf"(?:\s*(?:{_ASIDE}\s*)+|\s+)"
_NEXT_PLY = r"(?:(?:immediately|directly)(?:\s+afterwards?)?|next|then|at once|straight away)"
_EARLIER = r"(?:earlier|beforehand|previously)"
_RELATIVE_ADVERB = rf"(?:{_NEXT_PLY}|{_EARLIER}|afterwards?|later|subsequently)"
_MOVE_ADVERB = rf"(?:{_RELATIVE_ADVERB}|quietly|quickly|calmly|carefully|accurately|now|here|first)"
_WHEN = re.compile(rf"\b{_RELATIVE_ADVERB}\b", re.I)
_ACTOR = re.compile(r"\b(?:white|black)\b", re.I)
_WHEN_AFTER_MOVE = re.compile(
    rf"(?:\s*[,–—:]\s*|\s+)(?P<when>{_RELATIVE_ADVERB})(?=\s*(?:[,;.!?)]|$)|\s+and\b)", re.I
)
# Unknown words after a move can change the instruction. Only drop these
# neutral endings after checking its stated side, timing and ply.
_NEUTRAL_ENDING = re.compile(
    r"\s*(?:(?:to\s+continue|in)\s+(?:this|the)\s+(?:variation|line))?\s*", re.I
)
# A plain predicate ("develops the knight", "is checkmate") describes the
# move. These words can change who plays it, when, or whether it is played.
_QUALIFIER = re.compile(
    r"\b(?:before|after|then|next|later|earlier|again|instead|without|unless|if|only|"
    r"when(?:ever)?|until|once|repl(?:y|ies|ied)|answer\w*|respon\w*|continu\w*|follow\w*|"
    r"preced\w*|moves?|ply|plies|turns?|lines?|variations?|immediately|directly|"
    r"afterwards?|previously|beforehand|subsequently|eventually|soon|never|not|no|"
    r"can|could|would|might|may|must|should|shall|will|plays?|played|playing|"
    r"wins?|won|loses?|lost|draws?|drawn|threat\w*)\b|n['’]t\b|[\d()\[\]{}—–:+#=@]",
    re.I,
)
_PLAIN_PREDICATE = re.compile(r"\s+[a-z][a-z'’ -]*?\s*", re.I)
# "g4 opens the door and Qh4# is checkmate": the predicate ends at "and".
_PLAIN_CLAUSE_END = re.compile(r"[.!?;\n]|,?\s+and\s+", re.I)
_PLAIN_LINK = re.compile(r"(?P<predicate>\s+[^,]*?)\s*,?\s+and\s+", re.I)
_MODIFIERS = rf"(?:(?:{_MOVE_ADVERB}|{_PLACE}){_SPACE})*"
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
# Only plain, independently labelled move facts may be read out of playback
# order without an explicit "before" or "after". Replace notation with a
# marker for this syntax check; the board still verifies each actual move.
_FACT = (
    rf"(?:(?:(?:on|at|as|for)\s+)?(?:the\s+)?{_PLACE}(?:\s+(?:move|ply))?\s*[:,]?\s*)?"
    rf"(?:(?:white|black)\s+(?:{_PLACE}\s+)?plays?\s+)?\x00"
    rf"(?:\s+(?:(?:is|was|comes|came|goes|went)\s+(?:the\s+)?)?{_PLACE}(?:\s+(?:move|ply))?)?"
)
_INDEPENDENT_FACTS = re.compile(rf"\s*{_FACT}(?:\s*[,.;]\s*(?:and\s+)?{_FACT})+\s*[.!?]?\s*", re.I)
_CHECK_NOTE = r"\s*\(\s*(?:(?:a|give|gives|giving)\s+)?check\s*\)"
_ANNOTATED_CHECK = re.compile(rf"(?P<move>{_TOKEN.pattern}){_CHECK_NOTE}", re.I)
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
    r"(?:^|[.!?;:,\n])\s*(?:and\s+)?(?:only\s+then(?:\s+(?:do|does|did))?|"
    r"then|next|in reply|after (?:that|this))\b"
    rf"\s*[:,]?\s*{_MODIFIERS}\Z",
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
    r"(?:is|are|was|were|has|have|had|can|could|will|would|may|might|must|should|shall|became|fell|stood|"
    r"(?!(?:afterwards|followed)\b)[a-z]+(?:s|ed))\b",
    re.IGNORECASE,
)
_OTHER_SUBJECT_SQUARES = re.compile(
    rf"(?:\s*(?:,\s*(?:(?:and|or)\s+)?|\b(?:and|or)\s+){SQUARE_TOKEN}(?![\w+#=-]))+",
    re.I,
)
_PIECE_SUBJECT = r"(?:(?:the|a|an|white['’]s|black['’]s)\s+)?(?:king|queen|rook|bishop|knight|pawn)"
# Match a complete location statement before skipping an ordinal coordinate.
# A relative clause can say who plays first even when it starts "is a square".
_LOCATION_STATEMENT = re.compile(
    rf"(?:(?:is|are|was|were)\s+(?:now\s+)?(?:(?:(?:a|an|the|key|critical|weak|strong|important)\s+)*"
    rf"(?:squares?|outposts?|targets?|holes?|weakness(?:es)?)(?:\s+{_PIECE_SUBJECT}\s+can\s+move\s+to)?"
    rf"|available\s+for\s+{_PIECE_SUBJECT}\s+to\s+(?:play|move\s+to))|"
    rf"(?:(?:is|are|was|were)|(?:must|should|can|could)\s+be)\s+(?:now\s+)?"
    rf"(?:attacked|covered|guarded|defended|protected|watched|controlled|occupied|empty|weak|strong)"
    rf"(?:\s+by\s+{_PIECE_SUBJECT}|\s+to\s+stop\s+{_PIECE_SUBJECT})?"
    r"|falls?\s+under\s+(?:white|black)['’]s\s+control|(?:immediately\s+)?becomes?\s+available)"
    r"(?=\s*(?:[.!?;\n]|$)|\s*(?:,\s*)?and\s+(?:white|black)\b)",
    re.I,
)
_PAWN_STATEMENT = re.compile(
    r"(?:(?:is|are|was|were)\s+(?:(?:then|both)\s+)?(?:played|pushed|advanced)|"
    rf"(?:is|are|was|were)\s+(?:the\s+)?(?:{_PLACE}\s+)?(?:(?:two|three)\s+)?(?:moves?|plies))"
    rf"(?=\s*(?:[.!?;\n]|$)|\s+{_TIMING}\b|\s+to\s+gain\s+space\b)",
    re.I,
)
_MENTION = re.compile(
    rf"(?P<prefix>(?:{_TIMED_ASIDE}\s*,?\s*)*)"
    rf"(?P<cue>{SIDE_MOVE}|\b{_ACTION}|\b(?:follow|{_TIMING})\s+"
    r"|\b(?:line|variation|continuation)(?:\s+(?:is|goes))?[:\s]+)?"
    rf"(?P<number>(?<!\w)\d+\.(?:\.\.)?\s*)?(?:{_MOVE}|{_BARE_PAWN}){_ANNOTATIONS}"
    rf"(?P<check_note>{_CHECK_NOTE})?"
    rf"(?P<suffix_asides>(?:\s*{_TIMED_ASIDE})*)",
    re.IGNORECASE,
)


def without_verified_check_notes(text: str) -> str:
    """A check attached to a verified move does not describe the final board."""
    return _ANNOTATED_CHECK.sub(r"\g<move>", text)


def _neutral_ending(words: str) -> bool:
    """Accept a known neutral ending or a plain predicate without qualifiers."""
    return bool(
        _NEUTRAL_ENDING.fullmatch(words)
        or (
            _PLAIN_PREDICATE.fullmatch(words)
            and not _QUALIFIER.search(words)
            and not _CUE_PLY.search(words)
        )
    )


def _without_neutral_asides(text: str) -> str:
    """Remove only neutral asides; preserve every other qualification."""

    def unquote(match: re.Match[str]) -> str:
        words = match[0][1:-1].strip()
        if _NEUTRAL_ASIDE.fullmatch(words):
            return " "
        return " " + words + " "

    return _ASIDES.sub(unquote, text)


def _event_time(connector: str) -> str | None:
    """Read the stated order of two moves, including active and passive verbs."""
    match = _EVENT_TIME.fullmatch(connector)
    if match is None:
        return None
    if timing := match["time"]:
        return timing
    if active := match["active"]:
        earlier = active.lower().startswith("preced")
    else:
        earlier = match["passive"].lower() == "followed"
    immediate = (
        match["immediate"]
        or match["immediate_by"]
        or match["immediate_passive"]
        or connector.lower() == "followed by"
    )
    return ("right " if immediate else "") + ("before" if earlier else "after")


def _relative_plies(available: range, anchor: int, timing: str, *, leading: bool = False) -> range:
    """Plies for B in 'A after B', or A in a leading clause 'After B, A'."""
    adjacent = len(timing.split()) > 1
    earlier = timing.lower().endswith("after") != leading
    if earlier:
        return range(max(available.start, anchor - 1) if adjacent else available.start, anchor)
    return range(anchor + 1, min(available.stop, anchor + 2) if adjacent else available.stop)


@dataclass(frozen=True)
class DisplayedPly:
    board: chess.Board
    move: chess.Move
    san: str

    def matches(self, token: re.Match[str]) -> bool:
        if token.groupdict().get("check_note") and not self.board.gives_check(self.move):
            return False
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

    def _plies_for_final_actor(
        self, words: str, possible: set[int], *, complete_clause: bool = False
    ) -> set[int]:
        if not _ACTOR.search(words):
            return possible if not complete_clause or _neutral_ending(words) else set()
        # An actor after the notation must also agree with the board.
        if allowed := re.fullmatch(r"\s*,\s*(white|black)\s+allows?\s+mate\s*", words, re.I):
            side = allowed[1].lower() == "white"
            if self.end.is_checkmate() and self.end.turn == side:
                return {i for i in possible if self.plies[i].board.turn == side}
            return set()
        if played := re.fullmatch(
            r"\s*(?:(?:(?:is|was)\s+)?played\s+)?by\s+(white|black)\s*", words, re.I
        ):
            return {
                i for i in possible if self.plies[i].board.turn == (played[1].lower() == "white")
            }
        if after := re.fullmatch(r"\s*after\s+(white|black)['’]s\s+(?:reply|move)\s*", words, re.I):
            return {
                i
                for i in possible
                if any(ply.board.turn == (after[1].lower() == "white") for ply in self.plies[:i])
            }
        return set()

    def _supports_moves(self, text: str, available: range) -> bool:
        previous_end: int | None = None
        actor_cursor = 0
        pawn_list_end = 0
        # Account for every ordinal, including words outside recognised move
        # instructions. An unsupported attachment cannot authorise a replay.
        ordinal_cursor = 0
        previous_ordinal_end: int | None = None
        independent_facts = (
            "\x00" not in text
            and _CUE_PLY.search(text) is not None
            and _INDEPENDENT_FACTS.fullmatch(_TOKEN.sub("\x00", text)) is not None
        )
        numbered = False
        cursor = 0
        possible: set[int] = set()
        # Successive comparisons can describe the same move: "B after A and
        # before C". Keep the occurrences of B that satisfy every comparison.
        subjects: set[int] = set()
        leading_time = ""
        leading_bounds: list[tuple[str, set[int]]] = []
        unresolved_opening = False
        while token := _MENTION.search(text, cursor):
            gap: str | None = (
                _without_neutral_asides(text[previous_end : token.start()])
                if previous_end is not None
                else None
            )
            actor_gap = _without_neutral_asides(text[actor_cursor : token.start()])
            if previous_end is not None and (boundary := _CLAUSE_END.search(actor_gap)):
                possible = self._plies_for_final_actor(
                    actor_gap[: boundary.start()], possible, complete_clause=True
                )
                if not possible:
                    return False
            linked: re.Match[str] | None = _SEQUENCE_GAP.fullmatch(gap) if gap is not None else None
            numbered = bool(token["number"] or (numbered and linked))
            annotations = _PGN_ANNOTATIONS if numbered else _BRACED_ANNOTATIONS
            trailing = annotations.match(text, token.end())
            cursor = trailing.end() if trailing else token.end()
            if numbered and text[cursor:].lstrip().startswith("{"):
                return False
            cue = token["cue"] or ""
            cue_words = _without_neutral_asides(cue)
            next_instruction = gap is not None and bool(
                _NEXT_SENTENCE.search(gap) or _ORDER_CUE.search(cue_words)
            )
            words = actor_gap if gap is None else gap
            if _RELATIVE_TIME.fullmatch(cue.strip()):
                words += cue
            connector = words.strip(" ,\t") if gap is not None else ""
            same_statement = gap is not None and not _CLAUSE_END.search(gap)
            has_order = same_statement and _ORDER_WORD.search(connector)
            # Leave the label in the gap. Independently labelled plies can
            # be mentioned in either order and need not be consecutive.
            ordinal = _STATED_PLY.match(text, cursor)
            leading_ply = _LEADING_PLY.search(words)
            pending_places = list(_CUE_PLY.finditer(text, ordinal_cursor, token.start()))
            if len(pending_places) > int(leading_ply is not None):
                return False
            ordinal_cursor = ordinal.end() if ordinal else cursor
            # A square in prose can name a location. Within a move list it
            # names a pawn move, even when only the first ply has a number.
            if token["pawn"] and not (cue or token["number"] or token["check_note"]):
                following = text[cursor:].lstrip()
                starts_move = not words.strip() or words.rstrip().endswith((".", "!", "?", ";"))
                # A predicate can belong to a whole list of squares. Look
                # past the other subjects before treating the ordinal as a
                # move number. A move list has no such square predicate.
                others = _OTHER_SUBJECT_SQUARES.match(text, cursor)
                subject_end = others.end() if others else cursor
                predicate = text[subject_end:].lstrip()
                if location := _LOCATION_STATEMENT.match(predicate):
                    if previous_end is not None and not _CLAUSE_END.search(actor_gap):
                        # A square observation can follow a move. It cannot
                        # absorb an unverified instruction between the two.
                        if not re.fullmatch(r"\s*,?\s*(?:and\s+)?", actor_gap, re.I):
                            return False
                    cursor = len(text) - len(predicate) + location.end()
                    ordinal_cursor = cursor
                    actor_cursor = cursor
                    continue
                if _SQUARE_PREDICATE.match(predicate):
                    if not (
                        _STATED_PLY.match(text, subject_end)
                        or _EVENT_TIME.match(predicate)
                        or _PAWN_STATEMENT.match(predicate)
                        # One pawn move with a plain predicate: "e4 claims
                        # the centre". The board still verifies the move.
                        or (
                            starts_move
                            and subject_end == cursor
                            and _neutral_ending(" " + _PLAIN_CLAUSE_END.split(predicate, 1)[0])
                        )
                    ):
                        return False
                    pawn_list_end = subject_end
                    if pawn_statement := _PAWN_STATEMENT.match(predicate):
                        ordinal_cursor = len(text) - len(predicate) + pawn_statement.end()
                if leading_ply or starts_move:
                    pawn_list_end = subject_end
                timed_pawn = (
                    token.end() <= pawn_list_end
                    or has_order
                    or (starts_move and (ordinal or _EVENT_TIME.match(following)))
                )
                if not timed_pawn and (
                    (not linked and not next_instruction)
                    or (
                        (next_instruction or (linked and (linked["and"] or linked["punct"])))
                        and _SQUARE_PREDICATE.match(following)
                        and not _MENTION.match(following)
                    )
                ):
                    cursor = token.end()
                    # A square named in prose is not a new move. A later
                    # explicit reply still follows the last move we matched.
                    continue
            indices = {i for i in available if self.plies[i].matches(token)}
            # Searching for notation can recover the verb or SAN alone if
            # the complete side-and-move instruction was not recognised.
            # Never discard that actor and validate the remaining SAN alone.
            unconsumed = _CLAUSE_END.split(actor_gap)[-1]
            if _ACTOR.search(unconsumed):
                return False
            positions = list(_CUE_PLY.finditer(cue_words))
            if leading_ply:
                positions.append(leading_ply)
            if ordinal:
                positions.append(ordinal)
            for position in positions:
                place = position["place"].lower()
                if place == "last":
                    index = len(self.plies) - 1
                elif place in _ORDINALS:
                    index = _ORDINALS.index(place)
                else:
                    digits = place[:-2].lstrip("0")
                    if not digits or len(digits) > len(str(len(self.plies))):
                        return False
                    index = int(digits) - 1
                indices.intersection_update({index})
            # In "Qc4 after White plays Qc8+" the two moves are related in
            # time, but do not have to occupy consecutive plies.
            # Both sentence orders use the same words outside intervening
            # asides, including when the aside comes next to the timing word.
            opening = _LEADING_TIME.search(words)
            leading = bool(leading_time and gap is not None and not connector)
            conjunction = re.fullmatch(r"and\s+(.+)", connector, re.I)
            # In "After A and before C, B", both introductory clauses qualify
            # the still-unseen B. Collect them until reaching its move.
            continued_leading = (
                _event_time(conjunction[1]) if leading_time and conjunction else None
            )
            shared_subject = bool(subjects and conjunction)
            timing = (
                leading_time
                if leading
                else _event_time(conjunction[1] if shared_subject and conjunction else connector)
            )
            anchors = subjects if shared_subject else possible
            # A time modifier can come before the side, inside the move cue
            # or after the move. All three qualify the same ply.
            intro = _CLAUSE_END.split(words)[-1].strip()
            if (
                not same_statement
                and intro
                and not (
                    (actor_cursor and intro.lower() == "and")
                    or opening
                    or leading_ply
                    or _INDEPENDENT_INTRO.fullmatch(intro.strip(" ,:"))
                    or _WHEN.fullmatch(intro.strip(" ,:"))
                    or _NEXT_SENTENCE.fullmatch(intro + " ")
                    or _RELATIVE_TIME.fullmatch(intro)
                )
            ):
                return False
            relative = _WHEN.findall(cue_words)
            if _WHEN.fullmatch(intro.strip(", ")):
                relative.append(intro.strip(", "))
            verified_end = ordinal.end() if ordinal else cursor
            if token["pawn"] and cursor == pawn_list_end:
                # The checked list predicate belongs to its final pawn move.
                verified_end = max(verified_end, ordinal_cursor)
            if suffix_when := _WHEN_AFTER_MOVE.match(text, verified_end):
                verified_end = suffix_when.end()
                relative.append(suffix_when["when"])
            modifiers = " ".join((token["prefix"], cue, token["suffix_asides"]))
            asides = list(_ASIDES.finditer(modifiers))
            # A parenthetical qualification still belongs to its move.
            # Check it here, before using adjacency, ordinal or side.
            suffix = text[ordinal.end() if ordinal else cursor :].lstrip()
            if suffix.startswith(("(", "—", "–")) and (aside := _ASIDES.match(suffix)):
                if not _TOKEN.search(aside[0]):
                    asides.append(aside)
                    verified_end = len(text) - len(suffix) + aside.end()
            for aside in asides:
                contents = aside[0][1:-1].strip()
                if _NEUTRAL_ASIDE.fullmatch(contents):
                    continue
                if not (
                    _WHEN.fullmatch(contents)
                    or _ACTOR.search(contents)
                    or (_RELATIVE_TIME.match(contents) and _TOKEN.search(contents))
                ):
                    return False
                if _WHEN.search(contents) and not _TOKEN.search(contents):
                    if not _WHEN.fullmatch(contents):
                        return False
                    relative.append(contents)
            if continued_leading:
                leading_bounds.append((leading_time, possible))
            elif timing:
                indices = {
                    i
                    for i in indices
                    if any(
                        i in _relative_plies(available, j, timing, leading=leading) for j in anchors
                    )
                }
                if leading:
                    for bound, objects in leading_bounds:
                        indices = {
                            i
                            for i in indices
                            if any(
                                i in _relative_plies(available, j, bound, leading=True)
                                for j in objects
                            )
                        }
            elif has_order or (unresolved_opening and same_statement):
                # The words tie these two moves together. If the relation is
                # unresolved, finding both moves independently is insufficient.
                return False
            elif linked or (
                next_instruction
                and (
                    not same_statement
                    or _SEQUENCE_GAP.fullmatch(actor_gap)
                    or _NEXT_SENTENCE.fullmatch(actor_gap.lstrip())
                )
            ):
                indices.intersection_update(i + 1 for i in possible)
            elif (
                same_statement
                and gap is not None
                and (plain := _PLAIN_LINK.fullmatch(gap))
                and _neutral_ending(plain["predicate"])
            ):
                # "g4 opens the door and Qh4# is checkmate" joins two
                # descriptions. Read them in playback order.
                indices = {i for i in indices if any(i > j for j in possible)}
            elif same_statement:
                # Only independently labelled plies may share a sentence
                # without an understood link, e.g. "Qc4 is second, Qc8+ is
                # first". Unknown words between moves cannot establish order.
                if (
                    not independent_facts
                    or previous_ordinal_end is None
                    or not positions
                    or not _SEQUENCE_GAP.fullmatch(text[previous_ordinal_end : token.start()])
                ):
                    return False
            elif gap is not None:
                # Without another verified relation, read moves in playback
                # order across sentence breaks too. Only a stated ply or an
                # explicit backward reference can justify going back.
                if not (
                    relative
                    or (independent_facts and (positions or previous_ordinal_end is not None))
                ):
                    indices = {i for i in indices if any(i > j for j in possible)}
            for modifier in relative:
                if re.fullmatch(_NEXT_PLY, modifier, re.I):
                    indices.intersection_update({j + 1 for j in possible} if possible else {0})
                elif re.fullmatch(_EARLIER, modifier, re.I):
                    indices = {i for i in indices if any(i < j for j in possible)}
                else:
                    indices = {i for i in indices if any(i > j for j in possible)}
            if not continued_leading:
                leading_bounds.clear()
            leading_time = continued_leading or (
                opening["time"] if opening and (gap is None or opening["boundary"]) else ""
            )
            unresolved_opening = bool(
                not same_statement and not leading_time and _OPENING_ORDER.search(words)
            )
            # A parenthesis can introduce the instruction, interrupt it or
            # follow its move. Each placement qualifies the same candidate ply.
            for aside in asides:
                clauses = _RELATIVE_TIME.split(aside[0][1:-1])
                if len(clauses) == 1 and not _TOKEN.search(clauses[0]):
                    indices = self._plies_for_final_actor(
                        _without_neutral_asides(aside[0]), indices
                    )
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
                            _relative_plies(available, i, relation),
                        )
                    }
            if not indices:
                return False
            if timing and not leading:
                subjects = {
                    j
                    for j in anchors
                    if any(i in _relative_plies(available, j, timing) for i in indices)
                }
            else:
                subjects = indices if leading else set()
            possible = indices
            previous_end = cursor
            actor_cursor = verified_end
            previous_ordinal_end = ordinal.end() if ordinal else (cursor if positions else None)
        if previous_end is not None:
            tail = _CLAUSE_END.split(_without_neutral_asides(text[actor_cursor:]), maxsplit=1)[0]
            if not self._plies_for_final_actor(tail, possible, complete_clause=True):
                return False
        return not _CUE_PLY.search(text, ordinal_cursor)

    @staticmethod
    def is_move(word: str) -> bool:
        return _TOKEN.fullmatch(word) is not None

    def at_ply(self, word: str, index: int) -> bool:
        token = _TOKEN.fullmatch(word)
        return bool(self.plies and token and self.plies[index].matches(token))
