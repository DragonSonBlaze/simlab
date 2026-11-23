"""Feature tests for level (b): brief -> generator reply -> gate -> evaluator -> report, with the fake LLM only.

Each class follows one scenario through every stage and checks the report's numbers against what happened: a clean run,
an empty slot, two empty slots, a dropped leader and its twin, a hidden value reaching the plan or sim_setup, a sim with
no example file, a failed pass B, and the author payload built from a run. The holes the reviewer found are the tests
named after them (a plan reject stops the run, a missing criterion is unsure, G17/G18 are reported, a held-back text
isn't passed on). The two "documents current behaviour" tests keep a behaviour on purpose: a grade below its band is
kept and can drop, and the report counts such drops (counts.drops_on_grade_alone)."""
import json
import unittest

from challenges.generator import brief, gate
from challenges.generator.bank import example_for, load_bank
from challenges.generator.convert import example_as_reply
from challenges.generator.evaluate import author_payload, chosen_cands, evaluate, evaluate_report
from challenges.generator.exampleruns import example_slots, gate_reply
from challenges.generator.harness import STORYLINE, EvaluatorTestCase
from challenges.generator.tests_evaluate import drop, timeout
from challenges.models import Simulation

FARADAY = "Faraday's Electromagnetic Lab: Pickup Coil"
PENDULUM = "Pendulum Lab: Energy"
PREFIX = ("Imagine you are working through this simulation at your own pace in a quiet room, with the parts in front of you, "
          "and you have time to try each control more than once before you decide on your answer to the following question. ")


def new_text(reply):
    """Candidates whose prompts are not near-copies of the bank (G12), so gate.check_reply (the real path) accepts them."""
    for slot in reply["slots"]:
        for candidate in slot["candidates"]:
            candidate["prompt"] = PREFIX * 3 + candidate["prompt"]
    return reply


def break_setup(reply, slot_number):
    """Both candidates of a slot set the magnet strength to 500 %: G5 (range) and G7 (steps don't mention it)."""
    for candidate in reply["slots"][slot_number - 1]["candidates"]:
        candidate["sim_setup"]["magnet_strength"] = 500


class FeatureBase(EvaluatorTestCase):
    title = FARADAY

    def setUp(self):
        super().setUp()
        self.example = example_for(load_bank(), self.title)
        self.sim, self.reply, self.slots, self.gated = self.prepare(self.example)

    def regate(self):
        self.gated = gate_reply(self.sim, self.example, self.reply, self.slots)

    def report(self, seed=7):
        made = evaluate_report(self.sim, self.reply, self.slots, self.gated, seed=seed)
        json.dumps(made)  # the report is what a run stores
        return made

    def shape(self, made):
        return [(s["slot"], s["status"], s["chosen"], s["display"], s["overall"]) for s in made["slots"]]


class F1CleanEndToEnd(FeatureBase):
    def test_brief_real_gate_evaluator_report(self):
        built = brief.build_brief(self.sim, slots=self.slots, topic="", seed=7)
        self.assertEqual(built.error, "")
        self.assertEqual([e["simulation"]["title"] for e in built.examples], [FARADAY, "Photoelectric Effect: Experiment"])
        self.assertEqual(built.payload["simulation"]["hidden_values"], [])
        reply = example_as_reply(self.example, brief.Card(self.sim), candidates_per_slot=2)
        reply["storyline"] = STORYLINE
        others = [e for e in load_bank() if e is not self.example and e["simulation"]["title"] != FARADAY]  # a bank without the sim's own questions, so a copy of them isn't a near-copy (G12)
        gated = gate.check_reply(self.sim, reply, self.slots, bank=others)  # the real path, not gate_reply
        self.assertEqual([r for r in gated["plan"] if r.level == "reject"], [])
        self.assertEqual([[gate.rejected(x) for x in s] for s in gated["slots"]], [[[], []]] * 3)
        made = evaluate_report(self.sim, reply, self.slots, gated, seed=7)
        self.assertEqual((made["status"], made["error"]), ("evaluated", ""))
        self.assertEqual(self.shape(made), [(1, "kept", "c1", "Strong", 9), (2, "kept", "c3", "Strong", 9), (3, "kept", "c5", "Strong", 9)])
        self.assertEqual((made["challenge"]["display"], made["challenge"]["grade"], made["challenge"]["dropped"], made["challenge"]["evaluated"]), ("Kept", 9, False, True))
        self.assertEqual(made["challenge"]["between"], [])
        self.assertEqual([c["stage"] for c in made["calls"]], ["evaluate_solve", "evaluate_audit"])
        self.assertEqual(len(self.fake.calls), 2)
        counts = made["counts"]
        self.assertEqual(counts["comparisons"], {"agreed": 4, "in_substance": 2})
        self.assertEqual(counts["resolutions"], {"agreed": 3})
        self.assertEqual(counts["questions"], {"strong": 3, "review": 0, "dropped": 0, "not_evaluated": 0})
        self.assertEqual((counts["slots"], counts["calls"], counts["calls_failed"]), ({"kept": 3}, {"evaluate_solve": 1, "evaluate_audit": 1}, 0))
        self.assertEqual([counts[k] for k in ("slots_passed", "slots_strong", "slots_review", "slots_not_evaluated", "slots_empty")], [3, 3, 0, 0, 0])
        self.assertEqual(counts["drops_on_grade_alone"], 0)
        self.assertEqual(counts["gate"], {"reject": {}, "warn": {"G5": 6}})  # Loops has no range on the card
        # the option permutation round trip: what pass A saw, what code mapped back
        first = made["candidates"][0]
        original = [o["text"] for o in reply["slots"][0]["candidates"][0]["choice"]["options"]]
        sent = self.fake.calls_of("evaluate_solve")[0]["candidates"][0]["options"]
        self.assertEqual(sent, [original[i] for i in first["permutation"]])
        self.assertEqual(first["pass_a"]["answer"]["pick"], first["permutation"][first["pass_a"]["answer"]["pick_shown"]])
        self.assertEqual(first["pass_a"]["answer"]["pick"], reply["slots"][0]["candidates"][0]["choice"]["answer"])
        text = json.dumps(self.fake.calls_of("evaluate_solve")[0]["candidates"])
        for word in ("feedback", "misconception", "why_right", "derivation", "references", "scenario"):
            self.assertNotIn(word, text)


class F2OneSlotEmpty(FeatureBase):
    def test_both_candidates_of_slot_2_rejected_the_challenge_is_kept(self):
        break_setup(self.reply, 2)
        self.regate()
        made = self.report()
        self.assertEqual(self.shape(made), [(1, "kept", "c1", "Strong", 9), (2, "empty", None, None, None), (3, "kept", "c3", "Strong", 9)])
        reasons = made["slots"][1]["reasons"]
        self.assertEqual(len(reasons), 2)
        for reason in reasons:
            self.assertIn("rejected by the gate: G5 reject: Bar magnet strength 500 % is outside 0 to 100 %", reason)
            self.assertIn("G7 reject", reason)
        self.assertEqual(made["slots"][1]["candidates"], [])
        self.assertEqual([c["id"] for c in self.fake.calls_of("evaluate_solve")[0]["candidates"]], ["c1", "c2", "c3", "c4"])
        audit = self.fake.calls_of("evaluate_audit")
        self.assertEqual(([a["id"] for a in audit[0]["audit"]], audit[0]["chosen"]), (["c1", "c3"], ["c1", "c3"]))
        self.assertEqual(len(self.fake.calls), 2)
        ch = made["challenge"]
        self.assertEqual((ch["dropped"], ch["display"], ch["empty_slots"], ch["slots"], ch["reasons"], ch["evaluated"]), (False, "Kept", 1, 3, [], True))
        self.assertEqual(made["counts"]["gate"]["reject"], {"G5": 2, "G7": 2})
        self.assertEqual(made["counts"]["slots"], {"kept": 2, "empty": 1})
        counts = made["counts"]
        self.assertEqual([counts[k] for k in ("slots_passed", "slots_strong", "slots_review", "slots_not_evaluated", "slots_empty")], [2, 2, 0, 0, 1])
        self.assertEqual(sorted((c["slot"], c["index"]) for c in made["candidates"] if c["status"] == "gate_rejected"), [(2, 0), (2, 1)])


class F3TwoSlotsEmpty(FeatureBase):
    def test_challenge_dropped_because_more_than_half_the_slots_are_empty(self):
        break_setup(self.reply, 1)
        break_setup(self.reply, 2)
        self.regate()
        made = self.report()
        self.assertEqual(self.shape(made), [(1, "empty", None, None, None), (2, "empty", None, None, None), (3, "kept", "c1", "Strong", 9)])
        ch = made["challenge"]
        self.assertEqual((ch["dropped"], ch["display"], ch["reasons"], ch["empty_slots"], ch["slots"]), (True, "Dropped", ["2 of 3 slots are empty, more than 50%"], 2, 3))
        self.assertTrue(ch["evaluated"] and ch["grade"] == 9)  # graded fine, dropped for emptiness
        self.assertEqual(made["counts"]["slots"], {"empty": 2, "kept": 1})
        self.assertEqual((made["counts"]["slots_passed"], made["counts"]["slots_empty"]), (0, 2), "a dropped challenge passes nothing")
        self.assertEqual(len(self.fake.calls), 2)  # note: both passes still run for the one surviving question


class F4LeaderDroppedTwinKept(FeatureBase):
    def test_pass_b_drops_c1_and_its_twin_c2_is_audited_in_a_second_call_and_kept(self):
        self.reply["slots"][0]["candidates"][1]["scenario"] += " (a second scenario)"
        self.fake.script["evaluate_audit"] = [drop("c1")]
        made = self.report()
        self.assertEqual(self.shape(made), [(1, "kept", "c2", "Strong", 9), (2, "kept", "c3", "Strong", 9), (3, "kept", "c5", "Strong", 9)])
        slot = made["slots"][0]
        self.assertEqual((slot["leader"], slot["audited"], slot["candidates"], slot["reasons"]), ("c1", ["c1", "c2"], ["c1", "c2"], []))
        audits = self.fake.calls_of("evaluate_audit")
        self.assertEqual([([a["id"] for a in c["audit"]], c["chosen"]) for c in audits], [(["c1", "c3", "c5"], ["c1", "c3", "c5"]), (["c2"], ["c2", "c3", "c5"])])
        by_id = {c["id"]: c for c in made["candidates"]}
        self.assertEqual((by_id["c1"]["status"], by_id["c1"]["pass_b"]["overall"], by_id["c1"]["pass_b"]["set_by"]), ("dropped", 2, ["question"]))
        self.assertEqual((by_id["c2"]["status"], by_id["c2"]["pass_b"]["display"]), ("kept", "Strong"))
        self.assertEqual(made["counts"]["drops_by_part"], {"question": 1})
        self.assertEqual(made["counts"]["grades_above_their_band_capped"], 1)
        self.assertEqual(made["counts"]["calls"], {"evaluate_solve": 1, "evaluate_audit": 2})
        self.assertEqual((made["counts"]["slots_passed"], made["counts"]["slots_strong"], made["counts"]["slots_empty"]), (3, 3, 0))
        self.assertEqual(made["counts"]["drops_on_grade_alone"], 0, "c1 was dropped on a verified core no")
        self.assertEqual(made["counts"]["resolutions"], {"agreed": 4})
        # NOTE: counts.questions counts audited candidates, not slots: 3 strong + 1 dropped for a 3-slot challenge
        self.assertEqual(made["counts"]["questions"], {"strong": 3, "review": 0, "dropped": 1, "not_evaluated": 0})
        self.assertEqual(made["counts"]["slots"], {"kept": 3})
        self.assertEqual((made["challenge"]["evaluated"], made["challenge"]["grade"], made["challenge"]["dropped"]), (True, 9, False))
        self.assertEqual(len(self.fake.calls), 3)


class F5HiddenValueThroughSimSetup(FeatureBase):
    title = PENDULUM

    def test_a_hidden_value_in_sim_setup_rejects_that_candidate_only(self):
        candidate = self.reply["slots"][0]["candidates"][0]
        candidate["sim_setup"]["release_angle"] = 14.2  # Planet X's gravity, on a control with no range
        candidate["setup_instructions"] += " Set the release angle to 14.2 degrees."
        self.regate()
        rejects = [str(r) for r in gate.rejected(self.gated["slots"][0][0])]
        self.assertEqual(len(rejects), 2)
        self.assertTrue(any("Release angle 14.2 is a value the card keeps hidden, and sim_setup is sent to students" in r for r in rejects))
        made = self.report()
        self.assertEqual(self.shape(made), [(1, "kept", "c1", "Strong", 9), (2, "kept", "c2", "Strong", 9), (3, "kept", "c4", "Strong", 9)])
        first = made["candidates"][0]
        self.assertEqual((first["id"], first["slot"], first["index"]), ("c1", 1, 1), "the surviving twin is reply candidate 1, numbered c1")
        rejected = [c for c in made["candidates"] if c["status"] == "gate_rejected"]
        self.assertEqual([(c["slot"], c["index"]) for c in rejected], [(1, 0)])
        self.assertEqual(made["counts"]["gate"]["reject"], {"G11": 1})  # two Results of one candidate: counted once per candidate
        for payload in self.fake.calls_of("evaluate_solve") + self.fake.calls_of("evaluate_audit"):
            self.assertNotIn("14.2", json.dumps(payload["candidates"]))

    def test_a_hidden_value_in_the_statement_stops_the_run(self):
        self.reply["statement"] += " On Planet X the gravity is 14.2 m/s^2."
        self.regate()
        self.assertTrue([r for r in self.gated["plan"] if r.level == "reject" and r.check == "G11"])
        made = self.report()
        self.assertEqual(made["status"], "plan_unusable")
        self.assertIn("G11", made["error"])
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(made["calls"], [])
        self.assertEqual(len(made["plan"]["rejects"]), 1)
        self.assertTrue(made["plan"]["rejects"][0].startswith("G11 reject"))
        self.assertEqual(made["counts"]["gate"]["reject"], {"G11": 1})
        for slot in made["slots"]:
            self.assertEqual(slot["status"], "empty")
            self.assertIn("the plan can't be used", slot["reasons"][0])
            self.assertIn("G11", slot["reasons"][0])
        self.assertEqual((made["challenge"]["evaluated"], made["challenge"]["dropped"]), (False, True))
        self.assertEqual(made["challenge"]["between"], [])

    def test_a_gibberish_statement_stops_the_run(self):
        words = ["qzx", "vbnm", "plk", "wrt", "zzq", "hgf", "xcv", "mnb"]
        self.reply["statement"] = " ".join(words[i % len(words)] + str(i) for i in range(200))[:1200]
        self.regate()
        self.assertTrue([r for r in self.gated["plan"] if r.level == "reject" and r.check in ("G10", "G11")])
        made = self.report()
        self.assertEqual(made["status"], "plan_unusable")
        self.assertEqual(self.fake.calls, [])


class F6ColdStart(FeatureBase):
    def test_a_sim_with_no_example_file(self):
        clone = Simulation.objects.get(title=self.title)
        clone.pk, clone.title = None, "Faraday Clone (no example)"
        clone.save()
        built = brief.build_brief(clone, slots=self.slots, topic="", seed=7)
        self.assertEqual(built.error, "")
        titles = [e["simulation"]["title"] for e in built.examples]
        self.assertEqual(len(titles), 2)
        self.assertNotIn(clone.title, titles)
        self.assertEqual(built.payload["simulation"]["hidden_values"], [])
        reply = example_as_reply(self.example, brief.Card(clone), candidates_per_slot=2)
        reply["storyline"] = STORYLINE
        gated = gate_reply(clone, self.example, reply, self.slots)  # the example's own questions are skipped in G12
        self.assertEqual([r for r in gated["plan"] if r.level == "reject"], [])
        made = evaluate_report(clone, reply, self.slots, gated, seed=7)
        self.assertEqual(self.shape(made), [(1, "kept", "c1", "Strong", 9), (2, "kept", "c3", "Strong", 9), (3, "kept", "c5", "Strong", 9)])
        self.assertEqual(len(self.fake.calls), 2)

    def test_a_possibly_hidden_number_is_only_a_warning_on_a_cold_start_sim(self):
        ex = example_for(load_bank(), PENDULUM)
        sim, reply, slots, _ = self.prepare(ex)
        clone = Simulation.objects.get(title=PENDULUM)
        clone.pk, clone.title = None, "Pendulum Clone (no example)"
        clone.save()
        reply = example_as_reply(ex, brief.Card(clone), candidates_per_slot=2)
        reply["storyline"] = STORYLINE
        candidate = reply["slots"][0]["candidates"][0]
        candidate["sim_setup"]["release_angle"] = 14.2
        candidate["setup_instructions"] += " Set the release angle to 14.2 degrees."
        gated = gate_reply(clone, ex, reply, slots)
        self.assertEqual(gate.rejected(gated["slots"][0][0]), [])
        self.assertEqual(len([r for r in gate.warnings(gated["slots"][0][0]) if r.check == "G11"]), 2)
        made = evaluate_report(clone, reply, slots, gated, seed=7)
        # the leaking candidate is sent to both passes, and loses the pick only because its twin has fewer warnings
        self.assertIn("14.2", json.dumps(self.fake.calls_of("evaluate_solve")[0]["candidates"]))
        self.assertEqual(made["slots"][0]["chosen"], "c2")


class F7PassBFails(FeatureBase):
    def test_a_pass_b_timeout_is_not_evaluated_never_strong(self):
        self.fake.script["evaluate_audit"] = [timeout()]
        made = self.report()
        self.assertEqual((made["status"], made["error"]), ("pass_b_failed", ""))
        self.assertEqual(self.shape(made), [(1, "kept", "c1", "Review", None), (2, "kept", "c3", "Review", None), (3, "kept", "c5", "Review", None)])
        self.assertEqual([s["evaluated"] for s in made["slots"]], [False] * 3)
        ch = made["challenge"]
        self.assertEqual((ch["evaluated"], ch["grade"], ch["dropped"], ch["why_not_evaluated"]), (False, None, False, "pass B failed (timeout)"))
        self.assertEqual(made["counts"]["questions"], {"strong": 0, "review": 0, "dropped": 0, "not_evaluated": 3})
        counts = made["counts"]
        self.assertEqual([counts[k] for k in ("slots_passed", "slots_strong", "slots_review", "slots_not_evaluated", "slots_empty")], [0, 0, 0, 3, 0])
        self.assertEqual((made["counts"]["calls_failed"], made["counts"]["calls"]), (1, {"evaluate_solve": 1, "evaluate_audit": 1}))
        self.assertEqual(len(self.fake.calls), 2)  # no retry on a timeout, no twins call
        for c in made["candidates"]:
            self.assertNotEqual(c["status"], "kept")
        self.assertEqual(made["candidates"][0]["flags"], ["not evaluated: pass B failed (timeout)"])

    def test_an_unevaluated_challenge_does_not_say_kept(self):
        self.fake.script["evaluate_audit"] = [timeout()]
        challenge = self.report()["challenge"]
        self.assertEqual((challenge["display"], challenge["dropped"]), ("Not evaluated", False))

    def test_a_pass_a_timeout_makes_no_pass_b_call(self):
        self.fake.script["evaluate_solve"] = [timeout()]
        made = self.report()
        self.assertEqual(made["status"], "pass_a_failed")
        self.assertEqual([c["stage"] for c in made["calls"]], ["evaluate_solve"])
        self.assertEqual(made["counts"]["questions"], {"strong": 0, "review": 0, "dropped": 0, "not_evaluated": 3})
        self.assertEqual(len(self.fake.calls), 1)


class F8CountsMatchWhatHappened(FeatureBase):
    def test_gate_empty_slot_plus_dropped_leader_plus_twin_kept(self):
        break_setup(self.reply, 2)
        self.reply["slots"][0]["candidates"][1]["scenario"] += " (a second scenario)"
        self.regate()
        self.fake.script["evaluate_audit"] = [drop("c1")]
        made = self.report()
        self.assertEqual(self.shape(made), [(1, "kept", "c2", "Strong", 9), (2, "empty", None, None, None), (3, "kept", "c3", "Strong", 9)])
        counts = made["counts"]
        self.assertEqual(counts["gate"], {"reject": {"G5": 2, "G7": 2}, "warn": {"G5": 6}})
        self.assertEqual(counts["comparisons"], {"agreed": 4})
        self.assertEqual(counts["resolutions"], {"agreed": 3})
        self.assertEqual(counts["questions"], {"strong": 2, "review": 0, "dropped": 1, "not_evaluated": 0})
        self.assertEqual(counts["slots"], {"kept": 2, "empty": 1})
        self.assertEqual(counts["drops_by_part"], {"question": 1})
        self.assertEqual(counts["calls"], {"evaluate_solve": 1, "evaluate_audit": 2})
        self.assertEqual(len(self.fake.calls), 3)
        self.assertEqual([c["status"] for c in made["candidates"]], ["dropped", "kept", "kept", "not_chosen", "gate_rejected", "gate_rejected"])
        ch = made["challenge"]
        self.assertEqual((ch["dropped"], ch["empty_slots"], ch["slots"], ch["evaluated"], ch["grade"]), (False, 1, 3, True, 9))


class Holes(FeatureBase):
    def test_a_near_copy_between_two_chosen_questions_is_in_the_report(self):
        first = self.reply["slots"][0]["candidates"]
        for candidate in self.reply["slots"][1]["candidates"]:
            candidate["prompt"] = first[0]["prompt"] + " Then explain why."
        self.gated = gate_reply(self.sim, self.example, self.reply, self.slots, bank=[])
        self.assertEqual([r for r in gate.rejected(self.gated["slots"][1][0])], [])
        made = self.report()
        self.assertEqual([s["chosen"] for s in made["slots"]][:2], ["c1", "c3"])
        self.assertTrue(any("G18 reject" in line and "slot 2's question is a near-copy of slot 1's" in line for line in made["challenge"]["between"]))
        self.assertFalse(made["challenge"]["dropped"])  # reported only: no swap, no drop
        self.assertEqual(len(self.fake.calls), 2)

    def test_an_unserved_goal_is_in_the_report_as_a_warning(self):
        for slot in self.reply["slots"]:
            for candidate in slot["candidates"]:
                candidate["goal"] = 1
        self.regate()
        made = self.report()
        self.assertEqual(made["challenge"]["between"], ["G17 warn: no question serves learning goal 2 (learning_goals)", "G17 warn: no question serves learning goal 3 (learning_goals)"])
        self.assertFalse(made["challenge"]["dropped"])

    def test_a_held_back_blind_answer_is_not_sent_to_pass_b_as_text(self):
        def edit(payload, honest):
            next(e for e in honest["candidates"] if e["id"] == "c3")["written"] += " word" * 300
            return honest

        self.fake.edits["evaluate_solve"] = edit
        self.report()
        sent = next(a for a in self.fake.calls_of("evaluate_audit")[0]["audit"] if a["id"] == "c3")
        self.assertNotIn("held back", json.dumps(sent["blind"]))
        self.assertEqual(sent["blind"]["answer"], {"written": "", "withheld": True})

    def test_a_missing_criterion_is_unsure_not_malformed(self):
        def edit(payload, honest):
            honest["questions"][0]["value"]["checks"].pop()
            return honest

        self.fake.edits["evaluate_audit"] = edit
        made = self.report()
        self.assertEqual(made["status"], "evaluated")
        self.assertEqual(len(self.fake.calls_of("evaluate_audit")), 1)
        self.assertIn("idea_is_new is missing: counts as unsure", made["candidates"][0]["pass_b"]["parts"]["value"]["flags"])
        self.assertIn("value: idea_is_new is missing: counts as unsure", made["candidates"][0]["flags"])
        value = made["candidates"][0]["pass_b"]["parts"]["value"]
        self.assertEqual(value["band"], [7, 8], "one non-core criterion unsure")
        self.assertTrue([c for c in value["checks"] if c["criterion"] == "idea_is_new"][0]["missing"])

    def test_a_criterion_that_isnt_the_parts_own_is_ignored_and_flagged_and_never_changes_a_band(self):
        """no_giveaway on the keyed option's feedback, a criterion of another part, written-answer criteria on a choice
        answer: the reply is accepted (one call), each is dropped from the part's checks and flagged, and a "no" with a
        quote code can find, on a criterion that isn't the part's, moves nothing."""
        def edit(payload, honest):
            first = honest["questions"][0]
            prompt = next(c for c in payload["candidates"] if c["id"] == first["id"])["prompt"]
            quote = " ".join(prompt.split()[:5])
            key = next(o for o in first["options"] if o["type"] == "key")
            key["feedback"]["checks"].append({"criterion": "no_giveaway", "met": "no", "quote": quote})
            first["question"]["checks"].append({"criterion": "answers_the_question", "met": "no", "quote": quote})
            first["answer"]["checks"].append({"criterion": "references_correct", "met": "no", "quote": quote})
            honest["challenge"]["fits_the_sim"]["checks"].append({"criterion": "every_goal_served", "met": "no", "quote": quote})
            return honest

        self.fake.edits["evaluate_audit"] = edit
        made = self.report()
        self.assertEqual(made["status"], "evaluated")
        self.assertEqual(len(self.fake.calls_of("evaluate_audit")), 1, "not malformed: no retry")
        c1 = made["candidates"][0]["pass_b"]
        self.assertEqual((c1["overall"], c1["display"]), (9, "Strong"))
        self.assertIn("answers_the_question isn't a criterion of question: ignored", c1["parts"]["question"]["flags"])
        self.assertIn("references_correct isn't a criterion of answer: ignored", c1["parts"]["answer"]["flags"])
        key = next(o for o in c1["options"] if o["right"])
        self.assertIn("no_giveaway isn't a criterion of feedback: ignored", key["parts"]["feedback"]["flags"])
        self.assertIn("feedback of option 2: no_giveaway isn't a criterion of feedback: ignored", made["candidates"][0]["flags"])
        for part in (c1["parts"]["question"], c1["parts"]["answer"], key["parts"]["feedback"]):
            self.assertEqual((part["grade"], part["band"]), (9, [9, 10]))
            self.assertEqual(part["capped_by"], "")
            self.assertTrue(all(c["met"] == "yes" for c in part["checks"]), "the ignored one isn't among the checks")
        goals = made["challenge"]["parts"]["fits_the_sim"]
        self.assertIn("every_goal_served isn't a criterion of fits_the_sim: ignored", goals["flags"])
        self.assertEqual((goals["grade"], made["challenge"]["dropped"]), (9, False))
        self.assertEqual(made["counts"]["criteria_ignored"], 4)

    def test_a_grade_below_its_band_is_raised_not_dropped_without_evidence(self):
        """Was a documented hole (b2f): a bare 1 dropped the question. Since 2026-11-23 a grade of 1 or 2 needs a
        verified core no or a code cap (D.2), so the question is kept as Review, flagged, and no twin is audited."""
        def edit(payload, honest):
            if honest["questions"][0]["id"] == "c1":
                honest["questions"][0]["question"]["grade"] = 1  # every check is yes
            return honest

        self.fake.edits["evaluate_audit"] = edit
        made = self.report()
        c1 = made["candidates"][0]
        self.assertEqual((c1["status"], c1["pass_b"]["overall"], c1["pass_b"]["display"]), ("kept", 3, "Review"))
        flags = c1["pass_b"]["parts"]["question"]["flags"]
        self.assertEqual(flags[0], "lower than its checks")
        self.assertTrue(flags[1].startswith("raised from 1 to 3"))
        self.assertEqual(len(self.fake.calls_of("evaluate_audit")), 1, "no twin: nothing was dropped")
        self.assertEqual((made["counts"]["drops_on_grade_alone"], made["counts"]["grades_raised_for_lack_of_evidence"]), (0, 1))

    def test_the_challenge_isnt_dropped_on_the_models_grade_alone(self):
        def edit(payload, honest):
            honest["challenge"]["builds"]["grade"] = 2  # builds, every check yes
            return honest

        self.fake.edits["evaluate_audit"] = edit
        made = self.report()
        builds = made["challenge"]["parts"]["builds"]
        self.assertEqual((made["challenge"]["dropped"], builds["band"], builds["grade"]), (False, [9, 10], 3))
        self.assertEqual(made["counts"]["drops_on_grade_alone"], 0)


class F9TheAuthorPayloadFromARun(FeatureBase):
    def evaluated(self):
        return evaluate(self.sim, self.reply, self.slots, self.gated, seed=7)

    def test_a_kept_challenge_gives_its_questions_in_slot_order(self):
        run = self.evaluated()
        self.assertEqual([(c.id, c.slot, c.answer_type) for c in chosen_cands(run)], [("c1", 1, "choice"), ("c3", 2, "text"), ("c5", 3, "algebra")])
        built = author_payload(run)
        self.assertEqual((built["simulation"], built["title"], built["statement"]), (self.sim.id, self.reply["title"], self.reply["statement"]))
        self.assertEqual(built["learning_goals"], self.reply["learning_goals"])
        self.assertEqual([q["answer_type"] for q in built["questions"]], ["choice", "text", "algebra"])
        self.assertEqual([q["prompt"] for q in built["questions"]], [self.reply["slots"][i]["candidates"][0]["prompt"] for i in range(3)])

    def test_a_twin_takes_its_slots_place(self):
        self.reply["slots"][0]["candidates"][1]["scenario"] += " (a second scenario)"
        self.reply["slots"][0]["candidates"][1]["prompt"] += " Think about the loops."
        self.fake.script["evaluate_audit"] = [drop("c1")]
        run = self.evaluated()
        built = author_payload(run)
        self.assertEqual([c.id for c in chosen_cands(run)], ["c2", "c3", "c5"])
        self.assertTrue(built["questions"][0]["prompt"].endswith("Think about the loops."))
        self.assertEqual(len(built["questions"]), 3)

    def test_a_dropped_challenge_gives_none(self):
        break_setup(self.reply, 1)
        break_setup(self.reply, 2)
        self.regate()
        run = self.evaluated()
        self.assertTrue(run.challenge["dropped"])
        self.assertIsNone(author_payload(run))

    def test_an_unevaluated_challenge_is_not_dropped_so_it_is_returned(self):
        self.fake.script["evaluate_audit"] = [timeout()]
        run = self.evaluated()
        self.assertEqual(len(author_payload(run)["questions"]), 3)


class F9PlanThatCantBeUsed(FeatureBase):
    title = PENDULUM

    def test_a_plan_that_cant_be_used_gives_none(self):
        self.reply["statement"] += " On Planet X the gravity is 14.2 m/s^2."
        self.regate()
        run = evaluate(self.sim, self.reply, self.slots, self.gated, seed=7)
        self.assertEqual(run.status, "plan_unusable")
        self.assertEqual(chosen_cands(run), [])
        self.assertIsNone(author_payload(run))
