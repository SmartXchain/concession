"""Re-materialize every Modelfile row into the Ollama service.

Runs automatically on container startup via entrypoint.sh. Use manually after
restoring a DB backup, wiping the Ollama volume, or any time the Ollama
service's registered models drift from the DB.

Recovery is the whole point: the DB is the source of truth, and this command
is what makes that true. If it fails (e.g. Ollama isn't up yet), the entrypoint
logs a warning and keeps going; rerun this command once Ollama is healthy.
"""

from django.conf import settings
from django.core.management.base import BaseCommand

from submittals.models import Modelfile
from submittals.ollama_client import OllamaError, get_client


class Command(BaseCommand):
    help = "Re-materialize every Modelfile row into disk + the Ollama service."

    def handle(self, *args, **options):
        settings.MODELFILES_DIR.mkdir(parents=True, exist_ok=True)
        client = get_client()

        rows = list(Modelfile.objects.all())
        if not rows:
            self.stdout.write("No Modelfile rows to sync.")
            return

        self.stdout.write(f"Syncing {len(rows)} Modelfile(s) to Ollama...")
        failures = 0
        for mf in rows:
            self.stdout.write(f"  {mf.file_name}: ", ending="")
            try:
                (settings.MODELFILES_DIR / mf.file_name).write_text(
                    mf.as_modelfile_text(), encoding="utf-8"
                )
                client.create_model(
                    name=mf.file_name,
                    from_model=settings.OLLAMA_BASE_MODEL,
                    system=mf.system,
                )
            except (OllamaError, OSError) as exc:
                failures += 1
                self.stdout.write(self.style.ERROR(f"FAILED ({exc})"))
                continue
            self.stdout.write(self.style.SUCCESS("OK"))

        if failures:
            self.stdout.write(
                self.style.WARNING(
                    f"Completed with {failures} failure(s). "
                    "Rerun this command once Ollama is reachable."
                )
            )
        else:
            self.stdout.write(self.style.SUCCESS("All Modelfiles synced."))
