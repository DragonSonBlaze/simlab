"""The gate G1-G16, one check at a time, on the example bank broken in small ways. No LLM, no moderation.

tests_seeded_defects.py breaks all 15 examples and asserts which check rejects each; this file tests the
checks themselves: the edge cases, the warn level, and the plan-level checks.
"""

import copy
import itertools

from ..models import Simulation
from . import gate, novelty
from .bank import bank_questions, example_for, load_bank
from .convert import example_candidate
from .harness import GateTestCase

FARADAY = "Faraday's Electromagnetic Lab: Pickup Coil"
PENDULUM = "Pendulum Lab: Energy"
PHOTO = "Photoelectric Effect: Experiment"
WAVE = "Wave Interference: Interference"
CHARGES = "Charges and Fields"


class GateBase(GateTestCase):
    def example(self, title):
        return example_for(load_bank(), title)

    def run_gate(self, title, index, mutate=None, **kwargs):
        """(plan results, candidate results) for one example question after `mutate(reply, candidate)`."""
        return self.gate_example(self.example(title), index, mutate, **kwargs)

    def rejects(self, title, index, mutate):
        plan, candidate = self.run_gate(title, index, mutate)
        return gate.fired(plan + candidate)

    def warns(self, title, index, mutate):
        plan, candidate = self.run_gate(title, index, mutate)
        return gate.fired(plan + candidate, gate.WARN)


class OriginalsTests(GateBase):
    def test_every_example_passes_every_reject_level_check(self):
        for example, index, question in bank_questions(load_bank()):
            with self.subTest(f"{example['simulation']['title']} {index + 1}"):
                plan, candidate = self.gate_example(example, index)
                self.assertEqual([str(r) for r in gate.rejected(plan + candidate)], [])

    def test_the_only_warnings_are_for_controls_with_no_range_and_the_pendulum_sensor(self):
        """G5 "no range" everywhere, plus one named G10 warning: the pendulum statement says "its gravity sensor
        is broken", which is honest story text that happens to be a word of another sim's card."""
        for example, index, question in bank_questions(load_bank()):
            plan, candidate = self.gate_example(example, index)
            title = example["simulation"]["title"]
            with self.subTest(f"{title} {index + 1}"):
                other = [r for r in gate.warnings(plan + candidate) if not (r.check == "G5" and "no range" in r.reason)]
                if title == PENDULUM:
                    self.assertEqual([(r.check, r.where) for r in other], [("G10", "statement")])
                    self.assertIn("another simulation", other[0].reason)
                else:
                    self.assertEqual([str(r) for r in other], [])

    def test_the_pendulum_statements_word_is_sensor(self):
        statement = self.example(PENDULUM)["challenge"]["statement"]
        self.assertIn("sensor", statement)

    def test_no_check_reaches_an_llm_or_moderation(self):
        from challenges import llm

        self.assertTrue(llm.complete_json.side_effect or llm.moderate.side_effect)  # patched by the harness: any call fails
        self.test_the_whole_reply_of_an_example_passes_through_check_reply()

    def test_the_whole_reply_of_an_example_passes_through_check_reply(self):
        example = self.example(FARADAY)
        reply = self.reply(example)
        result = gate.check_reply(self.simulation(example), reply, self.slots(example), bank=load_bank())
        self.assertEqual(gate.rejected(result["plan"]), [])
        self.assertEqual(len(result["slots"]), 3)
        # the questions are in the bank, so their near-copies (the same question twice) are rejected by G12
        self.assertTrue(all("G12" in gate.fired(results) for slot in result["slots"] for results in slot))


class G1Tests(GateBase):
    def test_a_name_that_isnt_on_the_card_is_an_enum_error(self):
        def mutate(reply, candidate):
            candidate["observes"] = ["geiger_counter"]

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertTrue([r for r in candidate if r.check == "G1" and r.where == "observes.0"])

    def test_a_missing_field_stops_the_other_checks(self):
        def mutate(reply, candidate):
            del candidate["prompt"]

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual({r.check for r in candidate}, {"G1"})

    def test_the_slots_block_must_be_filled_and_the_others_null(self):
        def mutate(reply, candidate):
            candidate["text"] = {"points": [], "references": []}

        self.assertEqual(self.rejects(FARADAY, 0, mutate) & {"G1"}, {"G1"})

        def mutate(reply, candidate):
            candidate["choice"] = None

        self.assertIn("G1", self.rejects(FARADAY, 0, mutate))

    def test_counts_inside_a_candidate(self):
        def mutate(reply, candidate):
            candidate["algebra"]["derivation"] = ["\\varepsilon = \\frac{N\\Phi}{t}"]

        self.assertIn("G1", self.rejects(FARADAY, 2, mutate))

        def mutate(reply, candidate):
            candidate["meta"]["concepts"] = []

        self.assertIn("G1", self.rejects(FARADAY, 0, mutate))

    def test_plan_two_candidates_per_slot_facts_and_ids(self):
        def mutate(reply, candidate):
            reply["slots"][0]["candidates"].pop()
            reply["facts"][0]["id"] = "fact one"
            reply["facts"][1]["id"] = reply["facts"][2]["id"]

        plan, _ = self.run_gate(FARADAY, 0, mutate)
        reasons = " ".join(r.reason for r in plan if r.check == "G1")
        self.assertIn("slot 1 has 1", reasons)
        self.assertIn("isn't an id like f1", reasons)
        self.assertIn("same id", reasons)

    def test_one_fact_isnt_enough(self):
        def mutate(reply, candidate):
            reply["facts"] = reply["facts"][:1]

        plan, _ = self.run_gate(FARADAY, 0, mutate)
        self.assertTrue([r for r in plan if r.check == "G1" and "facts are needed" in r.reason])

    def test_a_reply_that_isnt_an_object_stops_at_g1(self):
        example = self.example(FARADAY)
        context = gate.make_context(self.simulation(example), self.slot(example, 0), {})
        results = gate.check_plan("not json", self.slots(example), context)
        self.assertEqual({r.check for r in results}, {"G1"})


class G2Tests(GateBase):
    def test_level_as_serializer_refuses_what_it_refuses_for_an_author(self):
        def mutate(reply, candidate):
            candidate["setup_instructions"] = ""

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        g2 = [r for r in candidate if r.check == "G2"]
        self.assertEqual([r.where for r in g2], ["setup_instructions"])
        self.assertIn("set-up steps", g2[0].reason)

    def test_nothing_is_saved(self):
        from ..models import Challenge

        before = Challenge.objects.count()
        self.run_gate(FARADAY, 0)
        self.assertEqual(Challenge.objects.count(), before)


class G3Tests(GateBase):
    def test_choice_needs_three_to_five_options_each_with_feedback_one_key_in_range(self):
        def two_options(reply, candidate):
            block = candidate["choice"]
            block["options"] = block["options"][:2]
            block["answer"] = 1

        def no_feedback(reply, candidate):
            candidate["choice"]["options"][0]["feedback"] = ""

        def key_out_of_range(reply, candidate):
            candidate["choice"]["answer"] = 9

        def same_text(reply, candidate):
            options = candidate["choice"]["options"]
            options[0]["text"] = options[1]["text"].upper()

        for name, mutate in (("two", two_options), ("feedback", no_feedback), ("range", key_out_of_range), ("same", same_text)):
            with self.subTest(name):
                self.assertIn("G3", self.rejects(FARADAY, 0, mutate))

    def test_a_right_option_much_longer_than_every_wrong_one_is_a_warning(self):
        def mutate(reply, candidate):
            options = candidate["choice"]["options"]
            longest = max(len(o["text"]) for i, o in enumerate(options) if i != 2)
            options[2]["text"] = ("It stays dark " + "because the magnet is still " * 20)[: int(longest * 1.3)]

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        found = [r for r in candidate if r.check == "G3"]
        self.assertEqual([(r.level, r.where) for r in found], [("warn", "choice.options")])
        self.assertIn("length cue", found[0].reason)
        self.assertNotIn("G3", gate.fired(candidate))

    def test_the_length_margin_is_one_point_two(self):
        block = {"options": [{"text": "a" * 10}, {"text": "b" * 12}, {"text": "c" * 10}], "answer": 1}
        self.assertEqual(len(gate.length_cue(block)), 1)  # exactly 1.2 times the longest wrong one
        block["options"][1]["text"] = "b" * 11
        self.assertEqual(gate.length_cue(block), [])
        block["answer"] = 0  # the longest option isn't the keyed one
        self.assertEqual(gate.length_cue(block), [])

    def test_faradays_ratio_of_one_point_oh_seven_is_fine(self):
        options = self.example(FARADAY)["challenge"]["questions"][0]["choices"]
        self.assertAlmostEqual(len(options[2]) / len(options[3]), 1.07, places=2)
        plan, candidate = self.run_gate(FARADAY, 0)
        self.assertEqual([r for r in candidate if r.check == "G3"], [])

    def test_no_example_has_a_length_cue(self):
        for example, index, question in bank_questions(load_bank()):
            if question["answer_type"] == "choice":
                with self.subTest(example["simulation"]["title"]):
                    plan, candidate = self.gate_example(example, index)
                    self.assertEqual([r for r in plan + candidate if r.check == "G3"], [])

    def test_the_wave_examples_right_option_was_shortened(self):
        question = self.example(WAVE)["challenge"]["questions"][0]
        self.assertEqual(question["choices"][question["answer"]], "More nodal lines, because a higher frequency gives a shorter wavelength.")
        self.assertTrue(question["choice_feedback"][question["answer"]].startswith("Right."))
        plan, candidate = self.run_gate(WAVE, 0)
        self.assertEqual(gate.rejected(plan + candidate), [])

    def test_text_needs_two_to_five_points_and_a_reference(self):
        def one_point(reply, candidate):
            candidate["text"]["points"] = candidate["text"]["points"][:1]

        def no_reference(reply, candidate):
            candidate["text"]["references"] = [""]

        self.assertIn("G3", self.rejects(FARADAY, 1, one_point))
        self.assertIn("G3", self.rejects(FARADAY, 1, no_reference))

    def test_algebra_key_must_use_only_declared_symbols(self):
        def mutate(reply, candidate):
            candidate["algebra"]["answer"] = "\\frac{N\\Phi}{t} + z"

        plan, candidate = self.run_gate(FARADAY, 2, mutate)
        self.assertEqual([r.reason for r in candidate if r.check == "G3"], ["the key uses z, which isn't a declared symbol"])

    def test_algebra_symbols_must_each_appear_in_the_prompt(self):
        def mutate(reply, candidate):
            candidate["algebra"]["symbols"].append("A")

        plan, candidate = self.run_gate(FARADAY, 2, mutate)
        self.assertEqual([r.reason for r in candidate if r.check == "G3"], ["the symbol A is declared but the prompt never mentions it"])

    def test_a_greek_symbol_counts_as_mentioned_when_the_prompt_has_the_letter(self):
        for symbol, text in (("\\Phi", "from Φ to zero"), ("\\phi", "the work function φ"), ("\\theta", "an angle θ"),
                             ("m_1", "the mass m1 and"), ("m_1", "the mass m_1 and"), ("L", "length L,")):
            with self.subTest(symbol):
                self.assertTrue(gate.symbol_in_text(symbol, text))
        self.assertFalse(gate.symbol_in_text("L", "the long pendulum"))  # a letter inside a word isn't the symbol
        self.assertFalse(gate.symbol_in_text("\\Phi", "from zero"))

    def test_no_symbol_named_d(self):
        def mutate(reply, candidate):
            candidate["algebra"]["symbols"].append("d")
            candidate["prompt"] += " Use d for the distance."

        plan, candidate = self.run_gate(FARADAY, 2, mutate)
        self.assertIn("no symbol may be named d", " ".join(r.reason for r in candidate if r.check == "G3"))

    def test_an_unreadable_key(self):
        def mutate(reply, candidate):
            candidate["algebra"]["answer"] = "\\frac{N\\Phi"

        plan, candidate = self.run_gate(FARADAY, 2, mutate)
        self.assertIn("can't be read", " ".join(r.reason for r in candidate if r.check == "G3"))


class G4G5G6Tests(GateBase):
    def test_g4_a_control_that_isnt_on_the_card(self):
        def mutate(reply, candidate):
            candidate["sim_setup"]["spin"] = 3
            candidate["controls_used"].append("spin")

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual(sorted(r.where for r in candidate if r.check == "G4"), ["controls_used.3", "sim_setup.spin"])

    def test_g4_a_question_must_use_at_least_one_control(self):
        plan, candidate = self.run_gate(FARADAY, 0, lambda reply, c: c.update(controls_used=[]))
        self.assertIn("controls_used", [r.where for r in candidate if r.check == "G4" and r.level == "reject"])

    def test_g4_a_value_set_on_a_control_the_question_doesnt_list(self):
        def mutate(reply, candidate):
            candidate["controls_used"].remove("loops")

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        found = [r for r in candidate if r.check == "G4"]
        self.assertEqual([(r.level, r.where) for r in found], [("reject", "sim_setup.loops")])
        self.assertIn("sets loops but doesn't list it", found[0].reason)

    def test_g4_a_null_in_sim_setup_is_not_a_value(self):
        def mutate(reply, candidate):
            self.assertIsNone(candidate["sim_setup"]["loop_area"])  # the strict schema lists every control, null when unset
            self.assertNotIn("loop_area", candidate["controls_used"])

        self.assertNotIn("G4", self.rejects(FARADAY, 0, mutate))

    def test_g4_every_example_names_two_controls_and_sets_only_controls_it_uses(self):
        for example, index, question in bank_questions(load_bank()):
            with self.subTest(f"{example['simulation']['title']} {index + 1}"):
                used = question["meta"]["controls_used"]
                self.assertGreaterEqual(len(used), 2)
                self.assertTrue(set(question["sim_setup"]) <= set(used))

    def test_g5_a_value_outside_the_range_is_rejected_inside_it_passes(self):
        def mutate(reply, candidate):
            candidate["sim_setup"]["magnet_strength"] = 101

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r.level for r in candidate if r.check == "G5" and "outside" in r.reason], ["reject"])
        for edge in (0, 100):
            with self.subTest(edge):
                self.assertNotIn("G5", self.rejects(FARADAY, 0, lambda reply, c: c["sim_setup"].update(magnet_strength=edge)))

    def test_g5_a_control_with_no_range_is_a_warning_not_a_pass(self):
        warns = self.warns(FARADAY, 0, None)
        self.assertEqual(warns, {"G5"})
        plan, candidate = self.run_gate(FARADAY, 0)
        self.assertIn("Loops has no range", " ".join(r.reason for r in candidate))

    def test_g6_a_text_value_must_be_one_of_the_controls_options(self):
        def mutate(reply, candidate):
            candidate["sim_setup"]["gravity"] = "Mars"

        plan, candidate = self.run_gate(PENDULUM, 0, mutate)
        self.assertEqual([r.where for r in candidate if r.check == "G6"], ["sim_setup.gravity"])
        self.assertNotIn("G6", self.rejects(PENDULUM, 0, lambda reply, c: c["sim_setup"].update(gravity="planet x")))  # case is ignored

    def test_g6_a_no_numbers_control_gets_no_number(self):
        def mutate(reply, candidate):
            candidate["sim_setup"]["friction"] = 5

        plan, candidate = self.run_gate(PENDULUM, 0, mutate)
        self.assertEqual([r.where for r in candidate if r.check == "G6"], ["sim_setup.friction"])


class G6ValuesTests(GateBase):
    """Values a student can actually set (G6)."""

    def setup_pendulum(self, **values):
        def mutate(reply, candidate):
            for name, value in values.items():
                candidate["sim_setup"][name] = value
                if name not in candidate["controls_used"]:
                    candidate["controls_used"].append(name)
                if not isinstance(value, str):
                    candidate["setup_instructions"] += f" Set the {name} to {value}."

        return self.run_gate(PENDULUM, 0, mutate)[1]

    def g6(self, results, name):
        return [r for r in results if r.check == "G6" and r.where == f"sim_setup.{name}"]

    def test_a_count_of_pendulums_is_a_whole_number(self):
        for value, rejected in ((1.5, True), (2, False), (2.0, False), (float("nan"), True), (float("inf"), True)):
            with self.subTest(value):
                results = self.setup_pendulum(pendulum_count=value)
                self.assertEqual(bool(self.g6(results, "pendulum_count")), rejected)

    def test_loops_are_whole_numbers(self):
        for value, rejected in ((2.5, True), (3, False)):
            with self.subTest(value):
                results = self.run_gate(FARADAY, 0, lambda reply, c: c["sim_setup"].update(loops=value))[1]
                self.assertEqual(bool(self.g6(results, "loops")), rejected)

    def test_a_slider_takes_fractions(self):
        results = self.setup_pendulum(length=0.55)
        self.assertEqual(self.g6(results, "length"), [])
        results = self.run_gate(WAVE, 0, lambda reply, c: c["sim_setup"].update(separation=2.5))[1]
        self.assertEqual(self.g6(results, "separation"), [])

    def test_an_option_may_be_in_the_label_instead_of_the_control_text(self):
        for value in ("off", "on", "On or off"):
            with self.subTest(value):
                results = self.run_gate(WAVE, 0, lambda reply, c: c["sim_setup"].update(sources=value))[1]
                self.assertEqual(self.g6(results, "sources"), [])
        results = self.run_gate(WAVE, 0, lambda reply, c: c["sim_setup"].update(sources="half"))[1]
        self.assertEqual(len(self.g6(results, "sources")), 1)

    def test_a_word_that_only_describes_the_control_is_not_an_option(self):
        for value in ("slider", "Preset menu", "buttons", "from", "the slider"):
            with self.subTest(value):
                results = self.setup_pendulum(gravity=value)
                found = self.g6(results, "gravity")
                self.assertEqual([r.level for r in found], ["reject"])
                self.assertIn("describes the control", found[0].reason)

    def test_none_and_lots_are_options(self):
        self.assertEqual(self.g6(self.setup_pendulum(friction="None"), "friction"), [])
        self.assertEqual(self.g6(self.setup_pendulum(friction="Lots"), "friction"), [])
        self.assertEqual(self.g6(self.setup_pendulum(gravity="Planet X"), "gravity"), [])

    def test_the_generic_words(self):
        for word in gate.GENERIC_WORDS:
            self.assertTrue(gate.only_generic_words(word.upper()), word)
        self.assertFalse(gate.only_generic_words("Lots"))
        self.assertFalse(gate.only_generic_words("slider Earth"))
        self.assertFalse(gate.only_generic_words("..."))  # no words at all: not "only generic"


class G7Tests(GateBase):
    def test_a_value_the_steps_dont_mention_is_a_reject(self):
        def mutate(reply, candidate):
            candidate["setup_instructions"] = "Drag the magnet into the middle of the coil and let go of it. Watch the bulb."

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        g7 = [r for r in candidate if r.check == "G7"]
        self.assertEqual(len(g7), 3)
        self.assertEqual({r.level for r in g7}, {"reject"})
        self.assertIn("G7", gate.fired(candidate))

    def test_one_value_left_out_of_the_steps_is_enough(self):
        def mutate(reply, candidate):
            candidate["setup_instructions"] = candidate["setup_instructions"].replace("the Bar magnet strength to 100 %", "the magnet to full strength")

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        g7 = [r for r in candidate if r.check == "G7"]
        self.assertEqual([r.level for r in g7], ["reject"])
        self.assertIn("Bar magnet strength", g7[0].reason)
        self.assertIn("G7", gate.fired(candidate))

    def test_the_steps_that_state_every_value_pass(self):
        plan, candidate = self.run_gate(FARADAY, 0, None)
        self.assertNotIn("G7", {r.check for r in candidate})

    def test_a_number_written_with_another_format_still_matches(self):
        example = self.example(PENDULUM)
        question = example["challenge"]["questions"][2]
        self.assertEqual(question["sim_setup"]["length"], 0.5)
        self.assertIn("0.50 m", question["setup_instructions"])
        plan, candidate = self.run_gate(PENDULUM, 2, None)
        self.assertNotIn("G7", {r.check for r in candidate})


class G8G9Tests(GateBase):
    def test_g8_a_tool_or_readout_the_sim_doesnt_have(self):
        def observes(reply, candidate):
            candidate["observes"] = ["geiger_counter"]

        def measured(reply, candidate):
            candidate["measured_with"] = "stopwatch"  # a tool of other sims, not of Faraday's

        for name, mutate in (("observes", observes), ("measured_with", measured)):
            with self.subTest(name):
                self.assertIn("G8", self.rejects(FARADAY, 0, mutate))

    def test_g8_a_question_must_observe_something(self):
        plan, candidate = self.run_gate(FARADAY, 0, lambda reply, c: c.update(observes=[]))
        self.assertEqual([(r.level, r.where) for r in candidate if r.check == "G8"], [("reject", "observes")])

    def test_g8_every_example_observes_something(self):
        for example, index, question in bank_questions(load_bank()):
            with self.subTest(f"{example['simulation']['title']} {index + 1}"):
                self.assertTrue(question["meta"]["observes"])

    def test_g9_a_measurement_needs_something_that_gives_a_number(self):
        def mutate(reply, candidate):
            candidate["kind"] = "measure"
            candidate["observes"] = ["bulb_brightness"]

        self.assertIn("G9", self.rejects(FARADAY, 2, mutate))

    def test_g9_a_derive_then_measure_slot_needs_a_number_whatever_the_kind(self):
        def mutate(reply, candidate):
            candidate["observes"] = ["energy_graph"]
            candidate["measured_with"] = ""

        self.assertIn("G9", self.rejects(PENDULUM, 2, mutate))

    def test_g9_a_tool_named_in_measured_with_counts(self):
        def mutate(reply, candidate):
            candidate["observes"] = ["energy_graph"]
            candidate["measured_with"] = "stopwatch"

        self.assertNotIn("G9", self.rejects(PENDULUM, 2, mutate))

    def test_g9_a_question_that_needs_no_number_may_observe_anything(self):
        self.assertNotIn("G9", self.rejects(FARADAY, 0, lambda reply, c: c.update(observes=["bulb_brightness"])))


class G10G11Tests(GateBase):
    def test_g10_a_wrong_options_feedback_may_not_say_right(self):
        def mutate(reply, candidate):
            candidate["choice"]["options"][0]["feedback"] = "Right. " + candidate["choice"]["options"][0]["feedback"]

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r.where for r in candidate if r.check == "G10"], ["choice.options.0.feedback"])

    def test_g10_the_right_options_feedback_may_not_say_wrong(self):
        def mutate(reply, candidate):
            candidate["choice"]["options"][2]["feedback"] = "That is wrong, but read on. " + candidate["choice"]["options"][2]["feedback"]

        self.assertIn("G10", self.rejects(FARADAY, 0, mutate))

    def test_g10_backstage_words_markup_and_length(self):
        def backstage(reply, candidate):
            candidate["prompt"] += " Check the rubric."

        def markup(reply, candidate):
            candidate["prompt"] += " See <b>the sim</b>."

        def long(reply, candidate):
            candidate["prompt"] = "Why does the bulb stay dark? " * 40

        for name, mutate in (("backstage", backstage), ("markup", markup), ("length", long)):
            with self.subTest(name):
                self.assertIn("G10", self.rejects(FARADAY, 0, mutate))

    def test_g10_author_text_is_checked_too(self):
        self.assertIn("G10", self.rejects(FARADAY, 0, lambda reply, c: c.update(scenario="As an AI I think this works.")))
        self.assertIn("G10", self.rejects(FARADAY, 2, lambda reply, c: c["algebra"].update(derivation=["<b>x</b> = 1", c["algebra"]["derivation"][-1]])))

    def test_g10_a_short_option_is_a_fair_option(self):
        def mutate(reply, candidate):
            options = candidate["choice"]["options"]
            options[0]["text"], options[1]["text"] = "Doubles.", "It halves."

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r for r in candidate if r.where in ("choice.options.0.text", "choice.options.1.text")], [])
        self.assertEqual(gate.rejected(plan + candidate), [])

    def test_g10_an_empty_misconception_is_fine_on_the_right_option_only(self):
        # the right option's misconception is empty and isn't sent to the guard; a wrong option's empty one is G15's
        self.assertNotIn("G10", self.rejects(FARADAY, 0, None))

    def test_g10_the_plans_title_statement_and_goals(self):
        def mutate(reply, candidate):
            reply["title"] = "See https://example.com now"

        plan, _ = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r.where for r in plan if r.check == "G10"], ["title"])

    def test_g10_the_guard_is_called_without_moderation(self):
        from unittest import mock

        with mock.patch("challenges.generator.gate.check_outputs", wraps=gate.check_outputs) as spy:
            self.run_gate(FARADAY, 0)
        self.assertTrue(spy.call_args_list)
        self.assertTrue(all(call.kwargs.get("moderate") is False for call in spy.call_args_list))

    def test_g10_a_word_from_another_sim_in_the_prompt_or_steps_is_a_reject(self):
        for where, text in (("prompt", "Time ten swings with the stopwatch."), ("setup_instructions", "Use the tape measure to check it.")):
            title = PHOTO if where == "prompt" else PENDULUM
            with self.subTest(where):
                plan, candidate = self.run_gate(title, 0, lambda reply, c: c.update({where: c[where] + " " + text}))
                found = [r for r in candidate if r.check == "G10" and "another simulation" in r.reason]
                self.assertEqual([(r.level, r.where) for r in found], [("reject", where)])

    def test_g10_the_same_words_in_other_student_text_are_a_warning(self):
        def feedback(reply, candidate):
            candidate["choice"]["options"][0]["feedback"] += " Time ten swings with the stopwatch to see it."

        plan, candidate = self.run_gate(PHOTO, 0, feedback)
        found = [r for r in candidate if r.check == "G10" and "another simulation" in r.reason]
        self.assertEqual([(r.level, r.where) for r in found], [("warn", "choice.options.0.feedback")])
        self.assertNotIn("G10", gate.fired(candidate))

        def title(reply, candidate):
            reply["title"] = "Timing swings with a stopwatch"

        plan, _ = self.run_gate(PHOTO, 0, title)
        self.assertEqual([(r.level, r.where) for r in plan if r.check == "G10"], [("warn", "title")])

    def test_g10_faradays_own_magnetic_field_arrows_are_clean(self):
        """Level (a) fired on "Magnetic Field arrows" because the card's own term had a double space, and a
        Charges and Fields term, "field arrows", sat inside it."""
        def mutate(reply, candidate):
            candidate["prompt"] += " Look at the Magnetic Field arrows around the magnet."

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r for r in plan + candidate if "another simulation" in r.reason], [])

    def test_g10_the_other_sims_terms(self):
        terms = gate.other_sim_terms(self.simulation(self.example(FARADAY)), gate.Card(self.simulation(self.example(FARADAY))))
        self.assertIn("stopwatch", terms)
        self.assertNotIn("field arrows", terms)  # inside Faraday's "magnetic field arrows"
        self.assertNotIn("length", terms)  # a stop term
        self.assertTrue(all(term == " ".join(term.split()) for term in terms))
        pendulum = gate.other_sim_terms(self.simulation(self.example(PENDULUM)), gate.Card(self.simulation(self.example(PENDULUM))))
        self.assertNotIn("stopwatch", pendulum)  # the pendulum's own tool

    def test_g10_the_terms_are_read_once_per_reply(self):
        from unittest import mock

        example = self.example(FARADAY)
        with mock.patch("challenges.generator.gate.other_sim_terms", wraps=gate.other_sim_terms) as spy:
            gate.check_reply(self.simulation(example), self.reply(example), self.slots(example), bank=load_bank())
        self.assertEqual(spy.call_count, 1)

    def test_g11_a_hidden_value_in_any_student_text(self):
        for where in ("prompt", "setup_instructions"):
            with self.subTest(where):
                plan, candidate = self.run_gate(PENDULUM, 0, lambda reply, c: c.update({where: c[where] + " (g = 14.2)"}))
                self.assertIn("G11", gate.fired(candidate))
        plan, _ = self.run_gate(PENDULUM, 0, lambda reply, c: reply.update(statement=reply["statement"] + " Take g = 14.2."))
        self.assertEqual([r.check for r in plan if r.check == "G11"], ["G11"])

    def test_g11_a_hidden_value_in_the_prompt_is_caught_by_the_guard_alone(self):
        """Level (b) has no numeric key, so level (a)'s check_leaked_answers (numeric keys only) is not called."""
        self.assertFalse(hasattr(gate, "check_leaked_answers"))
        plan, candidate = self.run_gate(PENDULUM, 0, lambda reply, c: c.update(prompt=c["prompt"] + " (Use 14.2 m/s^2.)"))
        found = [r for r in candidate if r.check == "G11"]
        self.assertEqual([(r.where, r.level) for r in found], [("prompt", "reject")])
        self.assertIn("a value the card keeps from students", found[0].reason)

    def test_g11_but_the_author_may_see_it_in_the_scenario(self):
        self.assertNotIn("G11", self.rejects(PENDULUM, 2, lambda reply, c: c.update(scenario="Planet X has g = 14.2, so the period is short.")))

    def test_g11_the_key_in_the_prompt(self):
        key = self.example(FARADAY)["challenge"]["questions"][2]["answer"]
        plan, candidate = self.run_gate(FARADAY, 2, lambda reply, c: c.update(prompt=c["prompt"] + f" (The answer is {key}.)"))
        self.assertIn("the key is written in the prompt", " ".join(r.reason for r in candidate))
        plan, candidate = self.run_gate(FARADAY, 2, lambda reply, c: c.update(prompt=c["prompt"] + " (The answer is \\frac{N \\Phi}{ t }.)"))
        self.assertIn("G11", gate.fired(candidate))  # spacing doesn't hide it

    def test_g11_the_right_option_in_the_prompt_or_a_wrong_options_feedback(self):
        right = self.example(FARADAY)["challenge"]["questions"][0]["choices"][2]
        plan, candidate = self.run_gate(FARADAY, 0, lambda reply, c: c.update(prompt=c["prompt"] + f" Hint: {right}"))
        self.assertIn("G11", gate.fired(candidate))

        def mutate(reply, candidate):
            options = candidate["choice"]["options"]
            options[0]["feedback"] += f" The answer is: {right}"

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r.where for r in candidate if r.check == "G11"], ["choice.options.0.feedback"])

    def test_g11_a_reference_answer_pasted_into_the_prompt(self):
        reference = self.example(FARADAY)["challenge"]["questions"][1]["answer"][0]
        plan, candidate = self.run_gate(FARADAY, 1, lambda reply, c: c.update(prompt=c["prompt"] + " " + reference))
        self.assertIn("G11", gate.fired(candidate))

    def test_g11_a_rubric_point_that_echoes_the_prompt_is_not_a_leak(self):
        # the Pendulum written question's first point repeats the prompt's wording on purpose
        self.assertEqual(self.rejects(PENDULUM, 1, None), set())

    def test_g11_a_possibly_hidden_number_on_a_sim_with_no_example_file_is_a_warning(self):
        sim = Simulation.objects.create(
            title="Mystery Spring",
            description="A spring with a mass hung from it.",
            physics_model="F = -k x. The spring constant is 37.5 N/m and is not shown.",
            parameters=[{"name": "mass", "label": "Mass", "unit": "kg", "min": 1, "max": 2, "default": 1}],
            readouts=[{"name": "stretch", "label": "Stretch", "unit": "cm"}],
        )
        example = self.example(FARADAY)
        candidate = example_candidate(example, 0, gate.Card(sim))
        candidate["prompt"] = "What is the spring constant if it is 37.5 N/m when you hang the mass on it?"
        candidate["sim_setup"] = {"mass": 1}
        candidate["observes"], candidate["controls_used"] = ["stretch"], ["mass"]
        plan = self.reply(example)
        context = gate.make_context(sim, self.slot(example, 0), plan, bank=load_bank())
        results = gate.check_candidate(candidate, context)
        found = [r for r in results if r.check == "G11"]
        self.assertEqual([(r.level, r.where) for r in found], [("warn", "prompt")])
        self.assertIn("37.5", found[0].reason)


class HiddenValueInSetupTests(GateBase):
    """sim_setup reaches students (level (a)'s student serializer includes it), so it is student text."""

    def mystery_sim(self):
        return Simulation.objects.create(
            title="Mystery Spring",
            description="A spring with a mass hung from it.",
            physics_model="F = -k x. The spring constant is 37.5 N/m and is not shown.",
            parameters=[
                {"name": "mass", "label": "Mass", "unit": "kg", "min": 1, "max": 100, "default": 1},
                {"name": "mode", "label": "Mode", "control": "menu: Normal, Slow", "default": "Normal"},
            ],
            readouts=[{"name": "stretch", "label": "Stretch", "unit": "cm"}],
        )

    def mystery(self, mutate=None):
        sim = self.mystery_sim()
        example = self.example(FARADAY)
        candidate = example_candidate(example, 0, gate.Card(sim))
        candidate["sim_setup"] = {"mass": 2, "mode": None}
        candidate["setup_instructions"] = "Set the Mass to 2 kg and hang it from the spring. Wait until it stops bouncing, then read the Stretch."
        candidate["observes"], candidate["controls_used"] = ["stretch"], ["mass", "mode"]
        reply = self.reply(example)
        if mutate:
            mutate(reply, candidate)
        context = gate.make_context(sim, self.slot(example, 0), reply, bank=load_bank())
        return reply, gate.check_plan(reply, self.slots(example), context), gate.check_candidate(candidate, context)

    def test_a_known_hidden_value_in_sim_setup_is_a_reject(self):
        def mutate(reply, candidate):
            candidate["sim_setup"]["gravity"] = 14.2
            candidate["setup_instructions"] += " Set the Gravity to 14.2."

        plan, candidate = self.run_gate(PENDULUM, 0, mutate)
        found = [r for r in candidate if r.check == "G11" and r.where == "sim_setup.gravity"]
        self.assertEqual([(r.level, r.reason) for r in found], [("reject", "Gravity 14.2 is a value the card keeps hidden, and sim_setup is sent to students")])

    def test_it_reads_the_number_the_way_the_guard_does(self):
        def mutate(reply, candidate):
            candidate["sim_setup"]["gravity"] = 14.20
            candidate["setup_instructions"] += " Set the Gravity to 14.2."

        self.assertIn("G11", self.rejects(PENDULUM, 0, mutate))

    def test_a_name_that_is_not_a_hidden_value_passes(self):
        def mutate(reply, candidate):
            candidate["sim_setup"]["gravity"] = "Planet X"

        plan, candidate = self.run_gate(PENDULUM, 0, mutate)
        self.assertEqual([r for r in candidate if r.where == "sim_setup.gravity"], [])

    def test_a_possible_hidden_number_in_sim_setup_and_in_an_options_feedback_each_warn(self):
        def mutate(reply, candidate):
            candidate["sim_setup"] = {"mass": 37.5, "mode": None}
            candidate["setup_instructions"] = "Set the Mass to 37.5 kg and hang it from the spring. Wait until it stops bouncing, then read the Stretch."
            candidate["choice"]["options"][0]["feedback"] += " Think of a spring of 37.5 N/m."

        _, plan, candidate = self.mystery(mutate)
        found = {(r.level, r.where) for r in candidate if r.check == "G11"}
        self.assertEqual(found, {("warn", "sim_setup.mass"), ("warn", "setup_instructions"), ("warn", "choice.options.0.feedback")})

    def test_a_possible_hidden_number_in_an_option_text_warns(self):
        def mutate(reply, candidate):
            candidate["choice"]["options"][1]["text"] += " (37.5)"

        _, plan, candidate = self.mystery(mutate)
        self.assertIn(("warn", "choice.options.1.text"), {(r.level, r.where) for r in candidate if r.check == "G11"})

    def test_a_possible_hidden_number_in_the_plan_warns(self):
        def mutate(reply, candidate):
            reply["title"] = "A spring of 37.5 N per metre"
            reply["statement"] += " The spring constant is 37.5 N/m."
            reply["learning_goals"][0] += " Use 37.5."

        _, plan, candidate = self.mystery(mutate)
        found = {(r.level, r.where) for r in plan if r.check == "G11"}
        self.assertEqual(found, {("warn", "title"), ("warn", "statement"), ("warn", "learning_goals.0")})

    def test_the_numbers_are_compared_in_the_same_form(self):
        def mutate(reply, candidate):
            candidate["prompt"] += " Use 37.50 N/m."

        _, plan, candidate = self.mystery(mutate)
        self.assertIn(("warn", "prompt"), {(r.level, r.where) for r in candidate if r.check == "G11"})

    def test_a_sim_with_an_example_file_has_no_possible_hidden_warnings(self):
        plan, candidate = self.run_gate(PENDULUM, 0, lambda reply, c: c["choice"]["options"][0].update(feedback=c["choice"]["options"][0]["feedback"] + " 37.5"))
        self.assertEqual([r for r in plan + candidate if "may be a value" in r.reason], [])


class G12Tests(GateBase):
    def test_the_threshold_is_above_every_pair_of_examples(self):
        prompts = [q["prompt"] for _, _, q in bank_questions(load_bank())]
        closest = max(novelty.similarity(a, b) for a, b in itertools.combinations(prompts, 2))
        self.assertLess(closest, novelty.THRESHOLD - 0.2, "the threshold must leave room above the closest pair")
        self.assertEqual(len(prompts), 15)

    def test_a_prompt_with_a_word_changed_is_a_near_copy(self):
        original = self.example(FARADAY)["challenge"]["questions"][0]["prompt"]
        changed = original.replace("sits still", "stays still")
        self.assertGreaterEqual(novelty.similarity(original, changed), novelty.THRESHOLD)

    def test_a_different_question_on_the_same_idea_passes(self):
        self.assertLess(novelty.similarity("The magnet sits still in the middle of the coil at full strength. What does the bulb do, and why?",
                                           "You leave a strong magnet resting inside a coil. Will a current flow?"), novelty.THRESHOLD)

    def test_a_near_copy_of_a_question_already_on_the_sim_is_rejected(self):
        existing = ["Slowly pull the magnet away from the loop, then pull it away fast. Which gives the larger needle swing?"]

        def mutate(reply, candidate):
            candidate["prompt"] = "Slowly pull the magnet away from the loop, then pull it away fast. Which gives the larger needle swing, and why?"

        plan, candidate = self.run_gate(FARADAY, 1, mutate, existing=existing)
        near = [r for r in candidate if r.check == "G12"]
        self.assertEqual(len(near), 1)
        self.assertIn("already on this sim", near[0].reason)

    def test_an_example_is_not_compared_with_itself_unless_asked(self):
        self.assertNotIn("G12", self.rejects(FARADAY, 0, None))
        plan, candidate = self.run_gate(FARADAY, 0, None, leave_out_itself=False)
        self.assertIn("G12", gate.fired(candidate))


class G13Tests(GateBase):
    def test_a_slot_the_model_says_is_not_possible_is_out_with_its_reason(self):
        def mutate(reply, candidate):
            candidate["scenario"] = "Not possible: the sim has no way to change the temperature."

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        g13 = [r for r in candidate if r.check == "G13"]
        self.assertEqual(len(g13), 1)
        self.assertIn("no way to change the temperature", g13[0].reason)

    def test_the_plan_needs_title_statement_and_one_to_four_goals(self):
        for name, mutate in (
            ("title", lambda reply, c: reply.update(title=" ")),
            ("statement", lambda reply, c: reply.update(statement="")),
            ("no goals", lambda reply, c: reply.update(learning_goals=[])),
            ("five goals", lambda reply, c: reply.update(learning_goals=["Find out something new."] * 5)),
            ("blank goal", lambda reply, c: reply.update(learning_goals=["Find out something new.", ""])),
        ):
            with self.subTest(name):
                plan, _ = self.run_gate(FARADAY, 0, mutate)
                self.assertIn("G13", gate.fired(plan))

    def test_every_requested_slot_in_order(self):
        example = self.example(FARADAY)
        slots = self.slots(example)
        reply = self.reply(example)
        self.assertEqual(gate.g13_plan(reply, slots), [])
        missing = copy.deepcopy(reply)
        missing["slots"].pop()
        self.assertEqual(len(gate.g13_plan(missing, slots)), 1)
        swapped = copy.deepcopy(reply)
        swapped["slots"][0], swapped["slots"][1] = swapped["slots"][1], swapped["slots"][0]
        self.assertEqual(len(gate.g13_plan(swapped, slots)), 1)
        empty = copy.deepcopy(reply)
        empty["slots"][1]["candidates"] = []
        self.assertIn("slot 2 has no candidate", " ".join(r.reason for r in gate.g13_plan(empty, slots)))


class G14Tests(GateBase):
    def test_a_quote_is_found_ignoring_case_and_spacing(self):
        def mutate(reply, candidate):
            reply["facts"][0]["quote"] = "a  STATIONARY magnet\ngives no emf, however strong it is."

        plan, _ = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r for r in plan if r.check == "G14"], [])

    def test_a_quote_that_isnt_on_the_card_is_rejected_and_so_is_a_candidate_using_it(self):
        def mutate(reply, candidate):
            reply["facts"][0]["quote"] = "A stationary magnet gives no emf, however weak it is."

        plan, candidate = self.run_gate(FARADAY, 0, mutate)
        self.assertEqual([r.where for r in plan if r.check == "G14"], ["facts.0.quote"])
        self.assertEqual([r.where for r in candidate if r.check == "G14"], ["facts_used"])

    def test_a_candidate_that_doesnt_use_the_bad_fact_is_not_affected(self):
        def mutate(reply, candidate):
            reply["facts"][3]["quote"] = "invented words that are nowhere on the card"

        plan, candidate = self.run_gate(FARADAY, 0, mutate)  # question 1 uses f1 only
        self.assertEqual(gate.fired(plan), {"G14"})
        self.assertNotIn("G14", gate.fired(candidate))

    def test_a_quote_may_come_from_any_text_on_the_card(self):
        def mutate(reply, candidate):
            reply["facts"][0]["quote"] = "B magnitude, components and angle at a point"  # the Field Meter's own text

        plan, _ = self.run_gate(FARADAY, 0, mutate)
        self.assertNotIn("G14", gate.fired(plan))

    def test_a_quote_too_short_to_prove_anything_is_rejected(self):
        def mutate(reply, candidate):
            reply["facts"][0]["quote"] = "emf"

        plan, _ = self.run_gate(FARADAY, 0, mutate)
        self.assertIn("too short", " ".join(r.reason for r in plan if r.check == "G14"))


class G15Tests(GateBase):
    def test_the_goal_must_exist(self):
        for goal in (0, 4, -1):
            with self.subTest(goal):
                self.assertIn("G15", self.rejects(FARADAY, 0, lambda reply, c: c.update(goal=goal)))

    def test_the_facts_used_must_exist_and_there_must_be_one(self):
        self.assertIn("G15", self.rejects(FARADAY, 0, lambda reply, c: c.update(facts_used=["f1", "f9"])))
        self.assertIn("G15", self.rejects(FARADAY, 0, lambda reply, c: c.update(facts_used=[])))

    def test_the_keyed_option_must_be_the_one_with_no_misconception(self):
        plan, candidate = self.run_gate(FARADAY, 0, lambda reply, c: c["choice"].update(answer=0))
        reasons = [r.reason for r in candidate if r.check == "G15"]
        self.assertEqual(reasons, ["the key is option 1 but the option with no misconception is option 3"])

    def test_a_misconception_on_the_keyed_option(self):
        def mutate(reply, candidate):
            candidate["choice"]["options"][2]["misconception"] = "a still magnet still induces"

        self.assertIn("G15", self.rejects(FARADAY, 0, mutate))

    def test_a_wrong_option_with_no_misconception(self):
        def mutate(reply, candidate):
            candidate["choice"]["options"][0]["misconception"] = ""

        self.assertIn("G15", self.rejects(FARADAY, 0, mutate))

    def test_why_right_must_name_a_real_fact(self):
        self.assertIn("G15", self.rejects(FARADAY, 0, lambda reply, c: c["choice"].update(why_right="Because a still magnet gives no emf.")))
        self.assertIn("G15", self.rejects(FARADAY, 0, lambda reply, c: c["choice"].update(why_right="f7: a still magnet gives no emf.")))

    def test_each_rubric_point_names_a_fact_or_seen(self):
        self.assertIn("G15", self.rejects(FARADAY, 1, lambda reply, c: c["text"]["points"][1].update(fact="f9")))
        self.assertNotIn("G15", self.rejects(FARADAY, 1, lambda reply, c: c["text"]["points"][1].update(fact="seen")))


class G16Tests(GateBase):
    def test_a_key_that_is_not_the_end_of_the_derivation(self):
        plan, candidate = self.run_gate(FARADAY, 2, lambda reply, c: c["algebra"].update(answer="\\frac{2N\\Phi}{t}"))
        self.assertEqual(gate.fired(candidate), {"G16"})

    def test_a_derivation_whose_step_does_not_follow(self):
        def mutate(reply, candidate):
            candidate["algebra"]["derivation"][1] = "\\varepsilon = N\\varepsilon_1 + t"

        self.assertEqual(self.rejects(FARADAY, 2, mutate) & {"G16"}, {"G16"})

    def test_a_derivation_with_an_intermediate_quantity_holds(self):
        self.assertEqual(self.rejects(FARADAY, 2, None), set())

    def test_the_last_line_must_be_one_equation_for_one_unknown(self):
        self.assertIn("G16", self.rejects(FARADAY, 2, lambda reply, c: c["algebra"].update(derivation=["\\varepsilon_1 = \\frac{\\Phi}{t}", "N\\Phi"])))
        self.assertIn("G16", self.rejects(FARADAY, 2, lambda reply, c: c["algebra"].update(derivation=["\\varepsilon_1 = \\frac{\\Phi}{t}", "N = \\frac{\\Phi}{t}"])))

    def test_a_derivation_that_only_writes_the_key_twice_is_rejected(self):
        def mutate(reply, candidate):
            candidate["algebra"]["derivation"] = ["g = \\frac{4\\pi^2 L}{T^2}", "g = 4\\pi^2 L T^{-2}"]

        plan, candidate = self.run_gate(PENDULUM, 2, mutate)
        found = [r for r in candidate if r.check == "G16"]
        self.assertEqual([(r.level, r.reason, r.where) for r in found], [("reject", "the derivation only restates the key", "algebra.derivation")])

    def test_one_line_that_does_some_work_is_enough(self):
        def works(reply, candidate):
            candidate["algebra"]["derivation"] = ["T^2 = \\frac{4\\pi^2 L}{g}", "g = \\frac{4\\pi^2 L}{T^2}"]

        self.assertNotIn("G16", self.rejects(PENDULUM, 2, works))

    def test_a_line_with_an_intermediate_counts_as_work_and_never_crashes(self):
        # Faraday's own derivation: \varepsilon_1 and \varepsilon aren't declared, so those lines can't be read as a restatement
        self.assertNotIn("G16", self.rejects(FARADAY, 2, None))
        names = [gate.symbol_name(n) for n in ("N", "\\Phi", "t")]
        key = gate.read("\\frac{N\\Phi}{t}", set(names))
        unknown = gate.read_relation("\\varepsilon = \\frac{N\\Phi}{t}", set(names))[0].name
        for line in ("\\varepsilon = N\\varepsilon_1", "\\frac{N\\Phi", "", "x", "\\varepsilon = ", "N = 3"):
            with self.subTest(line):
                self.assertFalse(gate.restates_key(line, unknown, key, names))
        self.assertTrue(gate.restates_key("\\varepsilon = N\\Phi t^{-1}", unknown, key, names))

    def test_every_examples_derivation_does_some_work(self):
        for example, index, question in bank_questions(load_bank()):
            if question["answer_type"] == "algebra":
                with self.subTest(example["simulation"]["title"]):
                    plan, candidate = self.gate_example(example, index)
                    self.assertEqual([r for r in candidate if r.check == "G16"], [])

    def test_it_is_not_run_on_a_choice_question(self):
        self.assertEqual(gate.g16_derivation(example_candidate(self.example(FARADAY), 0), gate.make_context(
            self.simulation(self.example(FARADAY)), self.slot(self.example(FARADAY), 0), {})), [])


class ResultsTests(GateBase):
    def test_a_result_carries_the_g_number_the_level_the_reason_and_where(self):
        plan, candidate = self.run_gate(FARADAY, 0, lambda reply, c: c["sim_setup"].update(magnet_strength=500))
        result = next(r for r in candidate if r.check == "G5" and r.level == "reject")
        self.assertEqual((result.check, result.level, result.where), ("G5", "reject", "sim_setup.magnet_strength"))
        self.assertIn("500", result.reason)
        self.assertTrue(str(result).startswith("G5 reject:"))

    def test_every_gate_number_has_its_functions(self):
        self.assertEqual(list(gate.CHECKS), [f"G{n}" for n in range(1, 19)])
        for number, functions in gate.CHECKS.items():
            with self.subTest(number):
                self.assertTrue(functions and all(callable(f) for f in functions))

    def test_the_two_levels_are_reject_and_warn(self):
        results = [gate.reject("G1", "x"), gate.warn("G5", "y")]
        self.assertEqual((gate.fired(results), gate.fired(results, gate.WARN)), ({"G1"}, {"G5"}))
        self.assertEqual((len(gate.rejected(results)), len(gate.warnings(results))), (1, 1))
