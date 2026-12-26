"""
core/templatetags/lf_tags.py  -  our own template tags and filters.
Use them in a template after:  {% load lf_tags %}
"""
from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from core import ui
from core.utils import first_name as _first_name, form_token_issue

register = template.Library()


# ---- filters:  {{ value|filter_name }} -------------------------------------------------------------
@register.filter
def ui_label(value):
    """'claim_pending' -> 'Claim pending'"""
    return ui.ui_label(value)


@register.filter
def first_name(value):
    """'Ali Hamza' -> 'Ali'"""
    return _first_name(value)


@register.filter
def status_help(status, item_type):
    """{{ item.item_status|status_help:item.report_type }}"""
    return ui.item_status_help(status, item_type)


@register.filter
def claim_next(claim_status):
    return ui.claim_next(claim_status)


# ---- tags:  {% tag_name %} -------------------------------------------------------------------------
@register.simple_tag(takes_context=True)
def aria_current(context, path, mode=""):
    """
    Marks the current menu link:  {% aria_current '/items' 'prefix' %}
    Prints ` aria-current="page"` when the visitor is on that page (the CSS highlights it).
    """
    here = context["request"].path.rstrip("/")
    target = path.rstrip("/")
    if mode == "prefix":
        hit = here == target or here.startswith(target + "/")
    else:
        hit = here == target
    return mark_safe(' aria-current="page"') if hit else ""


@register.simple_tag(takes_context=True)
def form_token(context):
    """Prints a hidden single-use token field (stops double submit). Put it inside a <form>."""
    token = form_token_issue(context["request"])
    return format_html('<input type="hidden" name="form_token" value="{}">', token)
