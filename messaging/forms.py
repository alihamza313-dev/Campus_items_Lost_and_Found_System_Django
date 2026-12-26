from django import forms


class MessageForm(forms.Form):
    message_text = forms.CharField(required=False)

    def clean_message_text(self):
        text = self.cleaned_data["message_text"]
        if not 1 <= len(text) <= 2000:
            raise forms.ValidationError("Write a message of 1 to 2000 characters.")
        return text
