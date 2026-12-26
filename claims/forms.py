from django import forms


class ClaimForm(forms.Form):
    ownership_details = forms.CharField(required=False)
    proof_description = forms.CharField(required=False)

    def clean_ownership_details(self):
        text = self.cleaned_data["ownership_details"]
        if not 10 <= len(text) <= 2000:
            raise forms.ValidationError("Describe how you can prove it is yours (10 to 2000 characters).")
        return text

    def clean_proof_description(self):
        text = self.cleaned_data["proof_description"]
        if len(text) > 500:
            raise forms.ValidationError("Keep the file description under 500 characters.")
        return text
