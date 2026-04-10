"""Views.

Every view is `@login_required`. There are no role / group / permission
checks in code — distinctions between who can submit vs. who can process
are controlled at runtime through Django admin's users & groups UI.
"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import ModelfileSelectionForm, SubmissionForm
from .models import Submission
from .ollama_client import OllamaError, get_client


@login_required
def submit(request):
    if request.method == "POST":
        form = SubmissionForm(request.POST)
        if form.is_valid():
            submission = form.save(commit=False)
            submission.submitted_by = request.user
            submission.save()
            return redirect(
                reverse("submittals:submit_thanks", args=[submission.pk])
            )
    else:
        form = SubmissionForm()
    return render(request, "submittals/submit.html", {"form": form})


@login_required
def submit_thanks(request, pk):
    submission = get_object_or_404(Submission, pk=pk)
    return render(
        request, "submittals/submit_thanks.html", {"submission": submission}
    )


@login_required
def review_list(request):
    pending = Submission.objects.filter(processed_at__isnull=True)
    processed = Submission.objects.filter(processed_at__isnull=False)[:20]
    return render(
        request,
        "submittals/review_list.html",
        {"pending": pending, "processed": processed},
    )


@login_required
def review_detail(request, pk):
    submission = get_object_or_404(Submission, pk=pk)

    if request.method == "POST" and not submission.is_processed:
        form = ModelfileSelectionForm(request.POST)
        if form.is_valid():
            modelfile = form.cleaned_data["modelfile"]
            try:
                response_text = get_client().generate(
                    modelfile.file_name, submission.description
                )
            except OllamaError as exc:
                return render(
                    request,
                    "submittals/partials/error.html",
                    {"error": str(exc)},
                    status=502,
                )

            submission.modelfile = modelfile
            submission.system_snapshot = modelfile.system
            submission.response = response_text
            submission.processed_by = request.user
            submission.processed_at = timezone.now()
            submission.save()

            return render(
                request,
                "submittals/partials/result.html",
                {"submission": submission},
            )
    else:
        form = ModelfileSelectionForm()

    return render(
        request,
        "submittals/review_detail.html",
        {"submission": submission, "form": form},
    )
