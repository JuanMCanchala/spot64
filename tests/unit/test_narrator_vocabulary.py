"""The vocabulary rule admits words only when named by a slot or fact."""

import dataclasses

from spot64.explanations.slots import SlotCatalogue, chess_words_outside_slots, vocabulary


def test_the_rule_is_driven_by_the_facts_only() -> None:
    evidence_id = "ev"
    bare = SlotCatalogue(by_evidence={evidence_id: {}})
    assert chess_words_outside_slots("a direct threat", bare.vocabulary(evidence_id)) == "threat"
    named = dataclasses.replace(bare, terms={evidence_id: ("Missed direct threat",)})
    assert chess_words_outside_slots("a direct threat", named.vocabulary(evidence_id)) is None
    assert chess_words_outside_slots("threats", vocabulary(["threat"])) is None
    assert chess_words_outside_slots("threatened", vocabulary(["threat"])) == "threatened"
    assert chess_words_outside_slots("on d2", vocabulary(["d"])) == "2"
