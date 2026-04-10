from django.contrib import admin

from .models import Modelfile, Submission


@admin.register(Modelfile)
class ModelfileAdmin(admin.ModelAdmin):
    list_display = ("file_name", "date_created")
    readonly_fields = ("date_created",)
    search_fields = ("file_name",)
    fields = ("file_name", "system", "date_created")


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "submitted_by",
        "submitted_at",
        "modelfile",
        "processed_by",
        "processed_at",
    )
    list_filter = ("submitted_at", "processed_at", "modelfile")
    search_fields = ("description", "response")
    readonly_fields = (
        "description",
        "submitted_by",
        "submitted_at",
        "modelfile",
        "system_snapshot",
        "response",
        "processed_by",
        "processed_at",
    )
