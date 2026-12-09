"""Score expressions used by the narrator and by saved lesson claims."""

import re

from spot64.explanations.move_text import DisplayedLine, without_verified_check_notes

_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_NUMBERS = {word: value for value, word in enumerate(_SMALL)}
_NUMBERS.update({word: value * 10 for value, word in enumerate(_TENS, start=2)})
_WORD = "|".join([*_NUMBERS, "hundred", "thousand", "million"])
_MINUS = "-−‐‑‒–—―﹘﹣－"
_SIGN = rf"[+{re.escape(_MINUS)}]"
_NORMALIZE_MINUS = str.maketrans(dict.fromkeys(_MINUS, "-"))
_MATE_PREDICATE = (
    r"\b(?:check)?mate(?P<ending>[sd]?)\b(?:\s+(?:(?P<by>by)\s+)?(?P<object>white|black)\b)?"
)
_MATE_INTRO = _MATE_PREDICATE + r"[-\s]+(?:in|after)[-\s]+"
MATE_IN = re.compile(
    rf"(?:{_MATE_INTRO}(?P<mate>\d+|(?:{_WORD})(?:[-\s]+(?:and\s+)?(?:{_WORD}))*)\b"
    rf"(?:\s+moves?\b)?|(?<![\w#])#(?P<mate2>{_SIGN}?\d+)\b|\bM(?P<mate3>{_SIGN}?\d+)\b)",
    re.IGNORECASE,
)
_MATE_WORD = re.compile(r"\b(?:check)?mat(?:e[ds]?|ing)\b", re.IGNORECASE)
_ENDING = (
    r"(?:(?:the|this) (?:line|variation|continuation|game) (?:ends|finishes) (?:in|with|as)"
    r"|the final (?:board|position|move) is|the last move is)"
)
_LINE_RESULT = re.compile(
    rf"(?:{_ENDING}\s+)?(?:(?P<side>white|black)(?: is)?\s+)?(?:in\s+)?(?:a\s+)?"
    r"(?P<result>checkmate|checkmated|mate|mated|stalemate|stalemated|check|draw|drawn)"
)
_GAME_NOUN = r"(?:game|match)"
# Read the direct object up to a clause boundary or preposition. This catches
# "wins this difficult game" but leaves "wins the exchange in this game" alone.
_OBJECT_WORD = (
    r"(?!(?:in|on|at|for|of|with|from|by|after|before|to|and|or|but|while|as|during|"
    r"throughout|because|if|when|unless|white|black|wins?|won|loses?|lost|tempo|exchange|"
    r"space|material|initiative|pawn|piece|knight|bishop|rook|queen)\b)"
    r"[\w'-]+"
)
_GAME_OBJECT = rf"(?:{_OBJECT_WORD}\s+)*{_GAME_NOUN}\b"
_RESULT_VERB = r"(?:wins?|won|loses?|lost)"
_RESULT_MODIFIER = r"(?:[a-z]+ly|already|just|now|still|indeed|outright)"
_STATED_GAME_RESULT = re.compile(
    rf"\b(?:{_RESULT_VERB}|winning|losing)\s+{_GAME_OBJECT}"
    rf"|\b{_GAME_NOUN}\s+(?:(?:is|was|has|been|will|be|already|now)\s+)*(?:won|lost)\b"
    rf"|\b(?:white|black)\b[^,;.!?]*?\b{_RESULT_VERB}\b(?:\s+{_RESULT_MODIFIER})*"
    r"(?=\s*(?:[,;.!?]|$)|\s+(?:by|after|before|against|despite|without)\b)"
    rf"|\b{_RESULT_VERB}\s+(?:by|outright)\b"
)
_WIN = re.compile(
    rf"(?!.*\b(?:not|never|no|another|different|hardly|nearly|possibly|probably|supposedly)\b)"
    rf"(?:{_ENDING}\s+)?"
    rf"(?:(?:a )?(?P<side>white|black) (?:{_RESULT_MODIFIER} )*"
    rf"(?:has (?:{_RESULT_MODIFIER} )*)?(?P<verb>{_RESULT_VERB})(?: {_GAME_OBJECT})?"
    rf"(?: {_RESULT_MODIFIER})*"
    r"|(?:a )?win for (?P<winner>white|black)|(?P<score>1-0|0-1|1/2-1/2|½-½))"
)
_LAST_MOVE = re.compile(rf"{_ENDING}\s+(?P<move>\S+)", re.IGNORECASE)
_FIRST_MOVE = re.compile(
    r"(?:(?:the|this) (?:line|variation|continuation) (?:starts|begins|opens) with"
    r"|the (?:first|opening) move is)\s+(?P<move>\S+)",
    re.IGNORECASE,
)
_BOARD_ASSERTION = re.compile(
    r"\b(?:checks?|checked|stalemat(?:e[ds]?|ing)|draws?|drawn|"
    r"(?:line|variation|continuation|game) (?:ends|finishes)|final (?:board|position|move)"
    r"|last move"
    r"|win for (?:white|black))\b|(?<!\w)(?:1-0|0-1|1/2-1/2|½-½)(?!\w)",
    re.IGNORECASE,
)
_MATE_NOTATION = re.compile(r"(?<![\w#])[M#][^\w#]*\d+", re.IGNORECASE)
_COMPACT_SCORE = re.compile(
    r"(?:(?:the (?:score|evaluation) is|this candidate scores)\s+)?"
    r"(?P<before>[+-]?)\s*[m#]\s*(?P<after>[+-]?)\s*(?P<digits>\d+)"
)
# Score detection is deliberately broader than these complete sentence forms.
# Unknown wording keeps the player's words and has no authenticated replay.
_ONES = "|".join(_SMALL[1:10])
_UNDER_HUNDRED = rf"(?:(?:{'|'.join(_TENS)})(?:[-\s]+(?:{_ONES}))?|{'|'.join(_SMALL[1:])})"
_UNDER_THOUSAND = rf"(?:(?:{_ONES}) hundred(?: (?:and )?{_UNDER_HUNDRED})?|{_UNDER_HUNDRED})"
_UNDER_MILLION = (
    rf"(?:{_UNDER_THOUSAND} thousand(?: (?:and )?{_UNDER_THOUSAND})?|{_UNDER_THOUSAND})"
)
_COUNT = rf"(?:\d+|zero|{_UNDER_THOUSAND} million(?: (?:and )?{_UNDER_MILLION})?|{_UNDER_MILLION})"
_MATE_SENTENCE = re.compile(
    r"(?:(?P<subject>white|black)(?:['’]s|\s+(?:"
    r"(?P<passive>is|was|gets?|got|(?:can|will|must|may|could|would) (?:be|get)|has been)"
    r"|(?P<allows>faces?|allows?)|has|gives?|delivers?|forces?|can force|can give|can|will))?\s+"
    r"|(?:there is|this is|(?:the|this) (?:candidate|move|line) (?:gives|forces|leads to))\s+)?"
    r"(?:a\s+)?(?:forced\s+)?"
    + _MATE_PREDICATE
    + rf"(?:[-\s]+(?:in|after)[-\s]+(?P<mate>{_COUNT})(?:\s+moves?)?)?"
    r"(?:\s+(?P<relation>for|by|against)\s+(?P<side>white|black))?"
)
_MOVE_MATES = re.compile(
    r"(?P<move>\S+)\s+(?:(?:is|gives|delivers)\s+(?:a\s+)?(?:check)?mate|(?:check)?mates)",
    re.IGNORECASE,
)
EVALUATION = re.compile(
    r"(?<![\w.])(?P<value>[+\-−–]?\d+(?:\.\d+)?)\s*-?\s*"
    r"(?P<unit>pawns?|points?|centipawns?|cp)\b"
    r"|(?<![\w.])(?P<signed>[+\-−–]?\d+\.\d+)(?!\w|\.\d)",
    re.IGNORECASE,
)


def mate_distance(match: re.Match[str]) -> int:
    raw = (match.group("mate") or match.group("mate2") or match.group("mate3")).lower()
    if not raw[0].isalpha():
        return abs(int(raw.translate(_NORMALIZE_MINUS)))
    total = group = 0
    for word in raw.replace("-", " ").split():
        if word == "hundred":
            group *= 100
        elif word in ("thousand", "million"):
            total += group * (1000 if word == "thousand" else 1_000_000)
            group = 0
        elif word != "and":
            group += _NUMBERS[word]
    return total + group


def centipawns(match: re.Match[str]) -> int:
    raw = match.group("value") or match.group("signed")
    value = float(raw.replace("−", "-").replace("–", "-"))
    unit = (match.group("unit") or "pawns").lower()
    return round(value if unit in ("cp", "centipawn", "centipawns") else value * 100)


def _supports_mate_sentence(
    sentence: str,
    mate: int | None,
    learner_white: bool,
    displayed: DisplayedLine,
) -> bool:
    """A saved statement must name one complete score or identify who mates."""
    if opening := re.match(r"after (\S+),\s+", sentence, re.IGNORECASE):
        if displayed.is_move(opening[1]) and not displayed.at_ply(opening[1], 0):
            return False
        if displayed.is_move(opening[1]) or opening[1].lower() == "that":
            sentence = sentence[opening.end() :]
    if _supports_mate_clause(sentence, mate, learner_white, displayed):
        return True
    # "You played g4, and Qh4# is checkmate": each joined clause must hold.
    clauses = re.split(r",?\s+and\s+", sentence, flags=re.IGNORECASE)
    return len(clauses) > 1 and all(
        _supports_mate_clause(clause, mate, learner_white, displayed) for clause in clauses
    )


def _supports_mate_clause(
    sentence: str,
    mate: int | None,
    learner_white: bool,
    displayed: DisplayedLine,
) -> bool:
    words = sentence.lower()
    if final := _MOVE_MATES.fullmatch(sentence):
        # The named move must be the last move shown, and it must mate.
        return displayed.at_ply(final["move"], -1) and displayed.end.is_checkmate()
    line_end = displayed.end
    if result := _LINE_RESULT.fullmatch(words):
        if result["side"] and (result["side"] == "white") != line_end.turn:
            return False
        if result["result"] in ("draw", "drawn"):
            outcome = line_end.outcome()
            return outcome is not None and outcome.winner is None
        if result["result"] == "check":
            return line_end.is_check()
        if result["result"] in ("stalemate", "stalemated"):
            return line_end.is_stalemate()
        return line_end.is_checkmate()
    if win := _WIN.fullmatch(words):
        outcome = line_end.outcome()
        if outcome is None:
            return False
        if score := win["score"]:
            return outcome.result() == score.replace("½", "1/2")
        side = (win["side"] or win["winner"]) == "white"
        winner = not side if win["verb"] in ("lose", "loses", "lost") else side
        return outcome.winner == winner
    if _STATED_GAME_RESULT.search(words):
        return False
    if last := _LAST_MOVE.fullmatch(sentence):
        return displayed.at_ply(last["move"], -1)
    if first := _FIRST_MOVE.fullmatch(sentence):
        return displayed.at_ply(first["move"], 0)
    legacy = "the engine's mating line is: "
    if words.startswith(legacy):
        return line_end.is_checkmate() and sentence[len(legacy) :] == " ".join(
            ply.san for ply in displayed.plies[1:]
        )
    if not (
        _MATE_NOTATION.search(words) or _MATE_WORD.search(words) or _BOARD_ASSERTION.search(words)
    ):
        return True
    if mate is None:
        return False
    notation = _COMPACT_SCORE.fullmatch(words)
    if notation:
        before, after, digits = notation.group("before", "after", "digits")
        if before and after:
            return False
        sign = before or after
        return int(sign + digits) == mate if sign else int(digits) == abs(mate)

    claim = _MATE_SENTENCE.fullmatch(words)
    if claim is None:
        return False
    if claim["mate"] and mate_distance(claim) != abs(mate):
        return False
    winner = "white" if (mate > 0) == learner_white else "black"
    loser = "black" if winner == "white" else "white"
    # "White is mated" and "White allows mate" name the receiving side.
    if claim["passive"] and claim["ending"] != "d":
        return False
    if claim["subject"] and claim["subject"] != (
        loser if claim["passive"] or claim["allows"] else winner
    ):
        return False
    if claim["object"] and claim["object"] != (winner if claim["by"] else loser):
        return False
    return not claim["side"] or claim["side"] == (
        loser if claim["relation"] == "against" else winner
    )


def supports_stated_score(
    text: str,
    cp: int | None,
    mate: int | None,
    *,
    learner_white: bool,
    displayed: DisplayedLine,
) -> bool:
    """Check explicit scores against this candidate. Signed evaluations use the learner's view."""
    # Keep prose dashes distinct from hyphens within words until the move
    # parser has read them. Normalise only dashes in move notation here.
    text = re.sub(rf"(?<=[0-9O])[{_MINUS}](?=[a-h][1-8]|[O0]\b)", "-", text)
    learner, opponent = ("White", "Black") if learner_white else ("Black", "White")
    text = re.sub(r"\b(?:your|the) opponent\b", opponent, text, flags=re.IGNORECASE)
    text = re.sub(r"\byour king\b", learner, text, flags=re.IGNORECASE)
    text = re.sub(r"\byou are\b", f"{learner} is", text, flags=re.IGNORECASE)
    text = re.sub(r"\byou\b", learner, text, flags=re.IGNORECASE)
    try:
        # Check a whole numbered variation before sentence punctuation can
        # separate its move numbers from the moves they introduce.
        if not displayed.supports_moves(text):
            return False
        text = without_verified_check_notes(text).translate(_NORMALIZE_MINUS)
        for sentence in re.split(r"[.!?;]+(?=\s|$)", text):
            if not _supports_mate_sentence(sentence.strip(), mate, learner_white, displayed):
                return False
        for match in EVALUATION.finditer(text):
            value = centipawns(match)
            raw = match.group("value") or match.group("signed")
            if cp is None or (cp if raw[0] in "+-−–" else abs(cp)) != value:
                return False
    except (OverflowError, ValueError):
        return False
    return True
