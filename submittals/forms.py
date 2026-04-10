from django import forms

from .models import Modelfile, Submission


class SubmissionForm(forms.ModelForm):
    class Meta:
        model = Submission
        fields = ["description"]
        widgets = {
            "description": forms.Textarea(
                attrs={
                    "rows": 10,
                    "placeholder": "Describe the problem...",
                }
            ),
        }
        labels = {"description": "Problem description"}


class ModelfileSelectionForm(forms.Form):
    modelfile = forms.ModelChoiceField(
        queryset=Modelfile.objects.all(),
        empty_label="-- select a Modelfile --",
        label="Modelfile",
    )
