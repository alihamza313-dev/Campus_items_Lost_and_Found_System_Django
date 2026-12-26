"""
items/forms.py  -  validation of the "Report an item" / "Edit listing" form.
"""
from django import forms
from django.utils import timezone

from .models import CampusLocation, Category


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


class ItemForm(forms.Form):
    report_type = forms.CharField(required=False)
    title = forms.CharField(required=False)
    category_id = forms.CharField(required=False)
    location_id = forms.CharField(required=False)
    incident_date = forms.DateField(required=False, input_formats=["%Y-%m-%d"],
                                    error_messages={"invalid": "Enter a valid date."})
    description = forms.CharField(required=False)
    hidden_detail = forms.CharField(required=False)

    def __init__(self, *args, mode="create", item_type=None, **kwargs):
        """mode = 'create' or 'edit'.  When editing, item_type is the (unchangeable) type of the listing."""
        super().__init__(*args, **kwargs)
        self.mode = mode
        self.item_type = item_type

    @property
    def type(self):
        """'lost' or 'found' (from the listing when editing, from the form when creating)."""
        return self.item_type or self.cleaned_data.get("report_type")

    # ---- one clean_<field> method per field. They run automatically in is_valid() ----------------------
    def clean_report_type(self):
        value = self.cleaned_data["report_type"]
        if self.mode == "create" and value not in ("lost", "found"):
            raise forms.ValidationError("Choose whether the item is lost or found.")
        return value

    def clean_title(self):
        title = self.cleaned_data["title"]
        if not 3 <= len(title) <= 120:
            raise forms.ValidationError("Title must be 3 to 120 characters.")
        return title

    def clean_category_id(self):
        category_id = _to_int(self.cleaned_data["category_id"])
        if not Category.objects.filter(pk=category_id, is_active=True).exists():
            raise forms.ValidationError("Choose a category.")
        return category_id

    def clean_location_id(self):
        location_id = _to_int(self.cleaned_data["location_id"])
        if not CampusLocation.objects.filter(pk=location_id, is_active=True).exists():
            raise forms.ValidationError("Choose a campus location.")
        return location_id

    def clean_incident_date(self):
        date = self.cleaned_data["incident_date"]
        today = timezone.localdate()
        if date is None:
            raise forms.ValidationError("Enter a valid date.")
        if date > today:
            raise forms.ValidationError("The date cannot be in the future.")
        if (today - date).days > 365:
            raise forms.ValidationError("The date cannot be more than a year ago.")
        return date

    def clean_description(self):
        description = self.cleaned_data["description"]
        if not 10 <= len(description) <= 2000:
            raise forms.ValidationError("Description must be 10 to 2000 characters.")
        return description

    def clean_hidden_detail(self):
        text = self.cleaned_data["hidden_detail"]
        item_type = self.item_type or self.data.get("report_type")
        if item_type != "found":
            return ""                    # only found items may have a private detail
        if len(text) > 1000:
            raise forms.ValidationError("The private detail can be at most 1000 characters.")
        return text
