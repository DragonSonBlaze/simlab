"""Re-check every stored question's metadata with today's output guard: `python manage.py recheck_metadata`.

No LLM call and no moderation request: the code checks run on the stored texts, every usable flag
and problems list is recomputed, and what moderation hid stays hidden. Save does the same for each
question it reuses; this does it for all of them at once, e.g. after a change to the guard.
"""

from django.core.management.base import BaseCommand

from challenges.authoring import QUESTION_FIELDS
from challenges.metadata import GENERATORS
from challenges.models import Question


def flatten(value, prefix=""):
    """{"options": [{"usable": True}]} -> {"options.0.usable": True}"""
    if isinstance(value, dict):
        return {k: v for key, item in value.items() for k, v in flatten(item, f"{prefix}{key}.").items()}
    if isinstance(value, list) and any(isinstance(item, (dict, list)) for item in value):
        return {k: v for i, item in enumerate(value) for k, v in flatten(item, f"{prefix}{i}.").items()}
    return {prefix.rstrip("."): value}


def changes(before, after):
    old, new = flatten(before), flatten(after)
    return [(key, old.get(key), new.get(key)) for key in sorted(set(old) | set(new)) if old.get(key) != new.get(key)]


class Command(BaseCommand):
    help = "Re-check all stored question metadata with today's output guard (no LLM call) and save what changed."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="print what would change, save nothing")

    def handle(self, *args, **options):
        checked = changed = 0
        questions = Question.objects.select_related("challenge__simulation").order_by("id")
        for question in questions:
            meta = question.metadata or {}
            generator = GENERATORS.get(question.answer_type)
            if generator is None or meta.get("status") != "ok" or not meta.get("data"):
                continue
            checked += 1
            fields = {field: getattr(question, field) for field in QUESTION_FIELDS}
            simulation = question.challenge.simulation if question.challenge_id else None
            data = generator.recheck(meta["data"], fields, simulation)
            found = changes(meta["data"], data)
            if not found:
                self.stdout.write(f"Q{question.id} ({question.answer_type}): unchanged")
                continue
            changed += 1
            self.stdout.write(f"Q{question.id} ({question.answer_type}): {len(found)} change(s)")
            for key, old, new in found:
                self.stdout.write(f"  {key}: {old!r} -> {new!r}")
            if not options["dry_run"]:
                question.metadata = {**meta, "data": data}
                question.save(update_fields=["metadata"])
        self.stdout.write(f"Checked {checked} question(s) with metadata; {changed} changed{' (dry run: nothing saved)' if options['dry_run'] else ''}.")
