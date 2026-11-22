"""G14's quote check ignores typography, not words (folding.fold): curly quotes, dashes, non-breaking spaces,
ligatures, superscripts, zero-width characters, case and spacing don't matter. A quote still has to start and
end at a word boundary, sit inside one text of the card, have no ellipsis in it, and be three words or more."""

from django.test import SimpleTestCase

from ..models import Simulation
from . import gate
from .bank import example_for, load_bank
from .brief import Card
from .folding import fold, fold_quote
from .harness import GateTestCase

FARADAY = "Faraday's Electromagnetic Lab: Pickup Coil"


class FoldTests(SimpleTestCase):
    def test_typography_is_made_plain(self):
        self.assertEqual(fold("Faraday’s “law” — emf = −N"), "faraday's \"law\" - emf = -n")
        self.assertEqual(fold("m/s²  and  ﬁlter"), "m/s2 and filter")
        self.assertEqual(fold("sta​tionary­ ﻿magnet‮"), "stationary magnet")
        self.assertEqual(fold("a\tb\nc\x00d"), "a b c d")

    def test_anything_can_be_folded(self):
        for value in (None, 5, [], {"a": 1}, float("nan"), "‮\u0000"):
            self.assertIsInstance(fold(value), str)

    def test_a_quote_loses_the_punctuation_around_it_but_not_its_signs(self):
        self.assertEqual(fold_quote("“...emf = -N dPhi/dt…”"), "emf = -n dphi/dt")
        self.assertEqual(fold_quote("(50%) + x."), "50%) + x")


class QuoteTests(GateTestCase):
    def setUp(self):
        super().setUp()
        self.faraday = Card(Simulation.objects.get(title=FARADAY))

    def problems(self, quote, card=None):
        return gate.fact_problems([{"id": "f1", "quote": quote}], card or self.faraday)

    def test_typography_does_not_matter(self):
        for quote in (
            "Faraday’s law: emf = −N dPhi/dt",
            "Faraday's law: emf = -N",
            "“Faraday's law: emf = -N dPhi/dt”",
            "Faraday's law: emf = -N dPhi/dt.",
            "...Faraday's law: emf = -N dPhi/dt…",
            "a stationary magnet gives no emf, however strong it is",
            "sta​tionary magnet gives no emf",
            "FARADAY'S  LAW:\nEMF = -N",
        ):
            with self.subTest(quote):
                self.assertEqual(self.problems(quote), {})

    def test_ligatures_superscripts_and_dashes_on_the_cards_side_too(self):
        sim = Simulation.objects.create(title="Filter", description="A low-pass ﬁlter on m/s²", physics_model="p")
        card = Card(sim)
        self.assertEqual(self.problems("a low–pass filter on m/s2", card), {})
        self.assertEqual(self.problems("a low‑pass filter", card), {})

    def test_what_is_not_on_the_card_is_rejected(self):
        for quote in (
            "tationary magnet gives no emf",  # starts mid-word
            "stationary magnet gives no em",  # ends mid-word
            "Faraday's law",  # two words
            "emf",
            "stationary magnet ... however strong it is",  # an ellipsis inside it
            "stationary magnet gives no current",
            "",
            None,
            5,
        ):
            with self.subTest(quote):
                self.assertEqual(list(self.problems(quote)), ["f1"])

    def test_the_messages_are_unchanged(self):
        self.assertEqual(self.problems("emf"), {"f1": "the quote of f1 is too short to check"})
        self.assertEqual(self.problems("a quote that is not there"), {"f1": "the quote of f1 isn't on the card"})

    def test_a_quote_cannot_span_two_fields(self):
        sim = Simulation.objects.create(title="Two", description="A thing that ends here", physics_model="starts there… and more")
        self.assertEqual(list(self.problems("ends here starts there", Card(sim))), ["f1"])
        self.assertEqual(self.problems("A thing that ends here", Card(sim)), {})

    def test_the_folded_segments_are_computed_once(self):
        card = Card(Simulation.objects.get(title=FARADAY))
        self.assertIs(card.folded_segments(), card.folded_segments())
        self.assertNotIn("", card.folded_segments())

    def test_every_quote_of_every_example_is_still_on_its_card(self):
        for example in load_bank():
            with self.subTest(example["simulation"]["title"]):
                card = Card(Simulation.objects.get(title=example["simulation"]["title"]))
                self.assertEqual(gate.fact_problems(example["facts"], card), {})

    def test_normal_treats_curly_and_straight_quotes_as_the_same_option(self):
        example = example_for(load_bank(), FARADAY)

        def mutate(reply, candidate):
            candidate["choice"]["options"][0]["text"] = "It doesn't move"
            candidate["choice"]["options"][1]["text"] = "It doesn’t move"

        plan, candidate = self.gate_example(example, 0, mutate)
        self.assertIn("two options have the same text", [r.reason for r in candidate if r.check == "G3"])
