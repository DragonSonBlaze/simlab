"""Run the evaluator (level (b), pass A and pass B) over the five example activities and print its report.

    python manage.py evaluate_examples --yes

Ten to fifteen calls to the model (one pass A and one pass B for each of the five activities, one candidate per
question, plus a third call for an activity whose leader pass B drops and whose twin must be audited) and about
fifteen cents: it won't start without --yes. Nothing is saved except the LLMCall rows that
llm.complete_json logs for every request. The examples are good activities, so this measures the evaluator, not
the generator: an example that isn't Strong, or a question dropped, is a finding about the audit.
"""

import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from challenges.generator.bank import load_bank
from challenges.generator.evaluate import evaluate_report
from challenges.generator.exampleruns import gate_example
from challenges.models import LLMCall, Simulation

DEFAULT_SEED = 20261122


def cost_of(rows):
    """USD for LLMCall rows, from the prices in settings."""
    total = 0.0
    for row in rows:
        price = settings.LLM_PRICES_PER_1M.get(row.model, {})
        total += (row.input_tokens * price.get("input", 0) + row.output_tokens * price.get("output", 0)) / 1_000_000
    return total


class Command(BaseCommand):
    help = "Run the evaluator (pass A and pass B) over the five example activities and print the report. Needs --yes: it calls the model."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="really make the calls (10 to 15, about fifteen cents)")
        parser.add_argument("--only", default="", help="only the examples whose simulation title contains this text")
        parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="the run's seed (the option shuffle)")
        parser.add_argument("--json", action="store_true", help="print each full report as JSON instead of the summary")

    def handle(self, *args, **options):
        examples = [e for e in load_bank() if options["only"].lower() in e["simulation"]["title"].lower()]
        if not examples:
            raise CommandError(f"No example activity has {options['only']!r} in its simulation title.")
        if not options["yes"]:
            self.stdout.write(
                f"This would run pass A and pass B over {len(examples)} example activities: {2 * len(examples)} to {3 * len(examples)} calls to the "
                f"model, about {15 * len(examples) // 5} cents. Nothing is saved but the LLMCall rows. Run it again with --yes."
            )
            return
        first_row = LLMCall.objects.order_by("-id").values_list("id", flat=True).first() or 0
        for example in examples:
            title = example["simulation"]["title"]
            simulation = Simulation.objects.filter(title=title).first()
            if simulation is None:
                self.stdout.write(self.style.WARNING(f"{title}: no simulation with this title in the database; skipped."))
                continue
            reply, slots, gated = gate_example(simulation, example, per_slot=1)
            made = evaluate_report(simulation, reply, slots, gated, seed=options["seed"])
            if options["json"]:
                self.stdout.write(json.dumps(made, indent=2, ensure_ascii=False))
            else:
                self.summary(title, made)
        rows = list(LLMCall.objects.filter(id__gt=first_row).order_by("id"))
        self.stdout.write(
            f"\n{len(rows)} calls ({sum(not r.ok for r in rows)} failed), {sum(r.input_tokens for r in rows)} tokens in, "
            f"{sum(r.output_tokens for r in rows)} out, about ${cost_of(rows):.3f}."
        )

    def summary(self, title, made):
        self.stdout.write(f"\n{title}: {made['status']}")
        if made["error"]:
            self.stdout.write(f"  error: {made['error']}")
        for slot in made["slots"]:
            line = f"  slot {slot['slot']} ({slot['answer_type']}): {slot['status']}"
            if slot["status"] == "kept":
                shown = "not evaluated" if not slot["evaluated"] else f"{slot['display']} {slot['overall']}"
                line += f", {shown} ({slot['chosen']})"
                if slot["evaluated"] and slot["display"] != "Strong":
                    line += f", set by {', '.join(slot['set_by'])}"
            else:
                line += "; " + "; ".join(slot["reasons"])
            self.stdout.write(line)
        for name in ("pass_a_failures", "pass_b_failures"):
            for failure in made[name]:
                self.stdout.write(f"  {name.replace('_failures', '').replace('_', ' ')} call {failure['call']} failed: {failure['error']}")
                if failure["reply_excerpt"]:
                    self.stdout.write(f"    last reply refused (cut short): {failure['reply_excerpt'][:300]}")
        challenge = made["challenge"]
        grade = "not graded" if challenge["grade"] is None else f"grade {challenge['grade']}"
        note = "; ".join(challenge["reasons"]) or ("" if challenge["evaluated"] else challenge["why_not_evaluated"])
        self.stdout.write(f"  challenge: {challenge['display']} ({grade})" + ("; " + note if note else ""))
        for pair in challenge["pairs"]:
            self.stdout.write(f"    pair {pair['ids']}: {pair['problem']}, {'flagged' if pair['flagged'] else 'quote not found'}")
        counts = made["counts"]
        self.stdout.write(f"  pass A comparisons: {counts['comparisons']}; pass B resolutions: {counts['resolutions']}")
        flags = [f"{c['id']}: {flag}" for c in made["candidates"] if c.get("flags") for flag in c["flags"]]
        for flag in flags:
            self.stdout.write(f"  flag {flag}")
        if counts["unverified_quotes"] or counts["grades_lower_than_their_checks"] or counts["texts_held_back"]:
            self.stdout.write(
                f"  unverified quotes {counts['unverified_quotes']}, grades lower than their checks {counts['grades_lower_than_their_checks']}, "
                f"texts held back {counts['texts_held_back']}"
            )
        versions = made["versions"]
        self.stdout.write(f"  prompts {versions['solve']['prompt']} / {versions['audit']['prompt']}, bank {versions['bank']}, seed {versions['seed']}")
