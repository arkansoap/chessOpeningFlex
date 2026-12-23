"""Find the missed tactics again in the scanned games, after a change of thresholds."""

from django.core.management.base import BaseCommand

from tactics.scan import rebuild_missed


class Command(BaseCommand):
    help = "Recalcule les tactiques manquées depuis les parties déjà analysées (sans moteur)."

    def handle(self, *args, **options):
        total = rebuild_missed()
        self.stdout.write(f"{total} tactique(s) manquée(s).")
