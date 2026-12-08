"""Score expressions used by the narrator and by saved lesson claims."""

import re

import chess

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
_LINE_RESULT = re.compile(
    r"(?:(?:the|this) (?:line|variation|continuation) ends (?:in|with) (?:a )?)?"
    r"(?P<result>checkmate|mate|stalemate|check)"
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
    r"(?:after (?:[kqrbn]?[a-h1-8]{0,2}x?[a-h][1-8](?:=[qrbn])?|o-o(?:-o)?)[+#]?,\s+)?"
    r"(?:(?P<subject>white|black)(?:['’]s|\s+(?:"
    r"(?P<passive>is|was|gets?|got|(?:can|will|must|may|could|would) (?:be|get)|has been)"
    r"|(?P<allows>faces?|allows?)|has|gives?|delivers?|forces?|can force|can give|can|will))?\s+"
    r"|(?:there is|this is|(?:the|this) (?:candidate|move|line) (?:gives|forces|leads to))\s+)?"
    r"(?:a\s+)?(?:forced\s+)?"
    + _MATE_PREDICATE
    + rf"(?:[-\s]+(?:in|after)[-\s]+(?P<mate>{_COUNT})(?:\s+moves?)?)?"
    r"(?:\s+(?P<relation>for|by|against)\s+(?P<side>white|black))?"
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
    sentence: str, mate: int | None, learner_white: bool, line_end: chess.Board, reply_san: str
) -> bool:
    """A saved statement must name one complete score or identify who mates."""
    if result := _LINE_RESULT.fullmatch(sentence):
        if result["result"] == "check":
            return line_end.is_check()
        if result["result"] == "stalemate":
            return line_end.is_stalemate()
        return line_end.is_checkmate()
    if sentence.startswith("the engine's mating line is: "):
        return line_end.is_checkmate() and sentence == f"the engine's mating line is: {reply_san}"
    if not _MATE_NOTATION.search(sentence) and not _MATE_WORD.search(sentence):
        return True
    if mate is None:
        return False
    notation = _COMPACT_SCORE.fullmatch(sentence)
    if notation:
        before, after, digits = notation.group("before", "after", "digits")
        if before and after:
            return False
        sign = before or after
        return int(sign + digits) == mate if sign else int(digits) == abs(mate)

    claim = _MATE_SENTENCE.fullmatch(sentence)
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
    line_end: chess.Board,
    reply_san: str,
) -> bool:
    """Check explicit scores against this candidate. Signed evaluations use the learner's view."""
    text = text.translate(_NORMALIZE_MINUS)
    learner, opponent = ("White", "Black") if learner_white else ("Black", "White")
    text = re.sub(r"\b(?:your|the) opponent\b", opponent, text, flags=re.IGNORECASE)
    text = re.sub(r"\byour king\b", learner, text, flags=re.IGNORECASE)
    text = re.sub(r"\byou are\b", f"{learner} is", text, flags=re.IGNORECASE)
    text = re.sub(r"\byou\b", learner, text, flags=re.IGNORECASE)
    try:
        for sentence in re.split(r"[.!?;]+(?=\s|$)", text.lower()):
            if not _supports_mate_sentence(
                sentence.strip(), mate, learner_white, line_end, reply_san
            ):
                return False
        for match in EVALUATION.finditer(text):
            value = centipawns(match)
            raw = match.group("value") or match.group("signed")
            if cp is None or (cp if raw[0] in "+-−–" else abs(cp)) != value:
                return False
    except (OverflowError, ValueError):
        return False
    return True
