"""Signals that push Modelfile DB rows into Ollama.

The DB row is the source of truth. When a row is saved, we:
    1. Write modelfiles/<file_name> to disk (for inspection / debugging).
    2. Call `ollama create` via the HTTP API so the model is available for
       the next request.

When a row is deleted, we remove the disk file and the Ollama model.

Errors are logged but do NOT raise — admin saves and deletes must not break
because Ollama is momentarily unavailable. Use `manage.py sync_modelfiles` to
repair after such a failure.
"""

from __future__ import annotations

import logging
import os

from django.conf import settings
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Modelfile
from .ollama_client import OllamaError, get_client

logger = logging.getLogger(__name__)


def _write_to_disk(instance: Modelfile) -> None:
    settings.MODELFILES_DIR.mkdir(parents=True, exist_ok=True)
    path = settings.MODELFILES_DIR / instance.file_name
    path.write_text(instance.as_modelfile_text(), encoding="utf-8")


def _remove_from_disk(file_name: str) -> None:
    path = settings.MODELFILES_DIR / file_name
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


@receiver(post_save, sender=Modelfile)
def build_ollama_model(sender, instance: Modelfile, **kwargs):
    try:
        _write_to_disk(instance)
    except OSError:
        logger.exception("Failed to write Modelfile %s to disk", instance.file_name)

    try:
        get_client().create_model(
            name=instance.file_name,
            from_model=settings.OLLAMA_BASE_MODEL,
            system=instance.system,
        )
    except OllamaError:
        logger.exception(
            "Failed to build Ollama model %s — run `manage.py sync_modelfiles` "
            "once Ollama is reachable",
            instance.file_name,
        )


@receiver(post_delete, sender=Modelfile)
def delete_ollama_model(sender, instance: Modelfile, **kwargs):
    _remove_from_disk(instance.file_name)
    try:
        get_client().delete_model(instance.file_name)
    except OllamaError:
        logger.exception(
            "Failed to delete Ollama model %s — it may still exist in the "
            "Ollama service",
            instance.file_name,
        )
