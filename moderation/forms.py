from django import forms

from .models import REPORT_REASONS


class ReportForm(forms.Form):
    reason = forms.CharField(required=False)
    details = forms.CharField(required=False)

    def clean_reason(self):
        if self.cleaned_data["reason"] not in REPORT_REASONS:
            raise forms.ValidationError("Choose a reason.")
        return self.cleaned_data["reason"]

    def clean_details(self):
        if len(self.cleaned_data["details"]) > 1000:
            raise forms.ValidationError("Keep the details under 1000 characters.")
        return self.cleaned_data["details"]
