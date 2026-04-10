from django.apps import AppConfig


class SubmittalsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "submittals"

    def ready(self):
        # Import signals so the post_save / post_delete handlers that push
        # Modelfile rows into Ollama get registered.
        from . import signals  # noqa: F401
