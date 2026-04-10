"""Data model.

Mirrors the shape of an Ollama Modelfile that matters to this app:
    - file_name (also used as the Ollama model name)
    - system (the SYSTEM prompt)
    - date_created

The base model (FROM) is global, set via OLLAMA_BASE_MODEL env var, and
injected when we render a Modelfile row into an Ollama-compatible text blob.
"""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models


# Ollama model names must be lowercase alphanumeric with dots, underscores, or
# hyphens — no spaces, no uppercase. This matches what Ollama's /api/create
# accepts as the `model` field. file_name is used directly as the Ollama model
# name, so it has to satisfy this constraint.
_OLLAMA_NAME_RE = r"^[a-z0-9][a-z0-9._-]*$"
_OLLAMA_NAME_VALIDATOR = RegexValidator(
    regex=_OLLAMA_NAME_RE,
    message=(
        "Must be lowercase alphanumeric with dots, underscores, or hyphens; "
        "must start with a letter or digit; no spaces. This value is used "
        "directly as the Ollama model name."
    ),
)


class Modelfile(models.Model):
    file_name = models.CharField(
        max_length=255,
        unique=True,
        validators=[_OLLAMA_NAME_VALIDATOR],
        help_text=(
            "Used as the Ollama model name. Lowercase alphanumeric with dots, "
            "underscores, or hyphens. No spaces."
        ),
    )
    system = models.TextField(
        blank=True,
        help_text="SYSTEM prompt content. Leave blank to use the base model's default behavior.",
    )
    date_created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["file_name"]

    def __str__(self):
        return self.file_name

    def as_modelfile_text(self) -> str:
        """Render this row into text suitable for Ollama's /api/create."""
        lines = [f"FROM {settings.OLLAMA_BASE_MODEL}"]
        if self.system:
            # Triple-quoted SYSTEM block per Ollama's Modelfile syntax.
            lines.append(f'SYSTEM """{self.system}"""')
        return "\n".join(lines) + "\n"


class Submission(models.Model):
    """One concession request, from submission through processing."""

    description = models.TextField()
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="submitted_submissions",
    )
    submitted_at = models.DateTimeField(auto_now_add=True)

    modelfile = models.ForeignKey(
        Modelfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submissions",
    )
    # Snapshot of the Modelfile's `system` text at the moment of processing,
    # so later edits to the Modelfile never rewrite history.
    system_snapshot = models.TextField(blank=True)
    response = models.TextField(blank=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="processed_submissions",
    )
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"Submission #{self.pk}"

    @property
    def is_processed(self) -> bool:
        return self.processed_at is not None
