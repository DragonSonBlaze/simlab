"""Undo test data: delete challenges created while testing.

Dry run by default: it lists what would be deleted. Add --yes to delete.
  python manage.py cleanup_test_data                    # challenges titled "[e2e] ..." (the end-to-end test's)
  python manage.py cleanup_test_data --all-authored     # every challenge except the seeded examples
  python manage.py cleanup_test_data --all-authored --yes

Deleting a challenge also deletes its questions and their student attempts (database cascade).
The simulations and the seeded example challenges are never touched.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count

from challenges.models import Challenge

# Must match the title prefix in frontend/tests/e2e/author-flow.e2e.js.
E2E_PREFIX = "[e2e]"
SEED_FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "examples.json"


def seeded_challenge_ids():
    """The ids of the example challenges that seed_examples loads; these are kept."""
    rows = json.loads(SEED_FIXTURE.read_text())
    return {row["pk"] for row in rows if row["model"] == "challenges.challenge"}


class Command(BaseCommand):
    help = 'Delete test challenges ("[e2e] ..." titles, or every non-seeded one with --all-authored). Dry run unless --yes.'

    def add_arguments(self, parser):
        parser.add_argument("--all-authored", action="store_true", help="Delete every challenge except the seeded examples.")
        parser.add_argument("--yes", action="store_true", help="Actually delete (without it, only list).")

    def handle(self, *args, **options):
        if options["all_authored"]:
            targets = Challenge.objects.exclude(pk__in=seeded_challenge_ids())
        else:
            targets = Challenge.objects.filter(title__startswith=E2E_PREFIX)
        targets = targets.annotate(
            question_count=Count("questions", distinct=True),
            attempt_count=Count("questions__attempts", distinct=True),
        ).order_by("id")

        if not targets:
            self.stdout.write("Nothing to delete.")
            return
        for c in targets:
            self.stdout.write(f"  #{c.id} {c.title!r}: {c.question_count} questions, {c.attempt_count} attempts")

        if not options["yes"]:
            self.stdout.write(f"Dry run: {len(targets)} challenge(s) would be deleted. Add --yes to delete them.")
            return
        with transaction.atomic():
            count = len(targets)
            Challenge.objects.filter(pk__in=[c.pk for c in targets]).delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {count} challenge(s) with their questions and attempts."))
