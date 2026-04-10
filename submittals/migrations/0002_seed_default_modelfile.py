"""Seed the single placeholder Modelfile row.

The row has an empty `system` field so it behaves as the base model's default
(i.e. "the default Modelfile from Ollama"). Engineers replace/extend this as
real customer Modelfiles are defined via Django admin.
"""

from django.db import migrations


DEFAULT_FILE_NAME = "concession-default"


def create_default(apps, schema_editor):
    Modelfile = apps.get_model("submittals", "Modelfile")
    Modelfile.objects.get_or_create(
        file_name=DEFAULT_FILE_NAME,
        defaults={"system": ""},
    )


def delete_default(apps, schema_editor):
    Modelfile = apps.get_model("submittals", "Modelfile")
    Modelfile.objects.filter(file_name=DEFAULT_FILE_NAME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("submittals", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_default, delete_default),
    ]
