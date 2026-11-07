# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Forms for creating exams, questions, and test cases."""

from django import forms
from django.utils import timezone

from .models import Exam, ExamQuestion, QuestionTestCase

LANGUAGE_CHOICES = [
    ("python", "Python"),
    ("c", "C"),
    ("cpp", "C++"),
    ("java", "Java"),
]


class ExamCreateForm(forms.ModelForm):
    """Form to create an exam for a batch."""

    title = forms.CharField(
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "placeholder": "e.g. Data Structures Midterm Lab Exam",
                "autocomplete": "off",
            }
        ),
    )
    languages = forms.MultipleChoiceField(
        choices=LANGUAGE_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-checkbox"}),
        initial=["python", "c", "cpp", "java"],
        required=True,
    )

    class Meta:
        model = Exam
        fields = ["title", "semester"]
        widgets = {
            "semester": forms.Select(attrs={"class": "form-select"}),
        }

    def clean_title(self) -> str:
        title = (self.cleaned_data.get("title") or "").strip()
        if not title:
            return timezone.now().strftime("%b %d, %H:%M")
        return title

    def clean_languages(self) -> list[str]:
        langs = self.cleaned_data.get("languages", [])
        if not langs:
            raise forms.ValidationError("Select at least one allowed programming language.")
        return list(langs)

    def save(self, commit: bool = True) -> Exam:
        exam = super().save(commit=False)
        exam.allowed_languages = self.cleaned_data["languages"]
        if commit:
            exam.save()
        return exam


class ExamQuestionForm(forms.ModelForm):
    """Form for authoring question details."""

    class Meta:
        model = ExamQuestion
        fields = ["title", "description_markdown"]
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "form-input",
                    "placeholder": "e.g. Reverse an Array",
                    "autocomplete": "off",
                }
            ),
            "description_markdown": forms.Textarea(
                attrs={
                    "class": "form-textarea font-mono",
                    "rows": 10,
                    "placeholder": "Write the problem statement in Markdown...",
                }
            ),
        }


class QuestionTestCaseForm(forms.ModelForm):
    """Form for defining test cases with inputs and expected outputs."""

    class Meta:
        model = QuestionTestCase
        fields = ["input_data", "expected_output", "is_hidden"]
        widgets = {
            "input_data": forms.Textarea(
                attrs={
                    "class": "form-textarea font-mono",
                    "rows": 3,
                    "placeholder": "Standard input (leave blank if none)",
                }
            ),
            "expected_output": forms.Textarea(
                attrs={
                    "class": "form-textarea font-mono",
                    "rows": 3,
                    "placeholder": "Expected standard output",
                }
            ),
            "is_hidden": forms.CheckboxInput(attrs={"class": "form-checkbox"}),
        }
