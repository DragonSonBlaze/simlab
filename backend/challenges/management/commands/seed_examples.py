from django.core.management import call_command
from django.core.management.base import BaseCommand

from challenges.models import Challenge


class Command(BaseCommand):
    help = "Load the example challenges into an empty database."

    def handle(self, *args, **options):
        if Challenge.objects.exists():
            self.stdout.write("Challenges already exist; examples not loaded.")
            return
        call_command("loaddata", "examples")
