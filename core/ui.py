"""
core/ui.py  -  small text helpers for the screens.   (PHP: app/services/ui.php)
"""


def ui_label(status):
    """'claim_pending' -> 'Claim pending'"""
    text = str(status or "").replace("_", " ")
    return text[:1].upper() + text[1:]


def item_status_help(status, item_type):
    """One sentence that explains an item status (shown on the item page)."""
    if status == "open":
        if item_type == "found":
            return "Waiting for its owner. Anyone who thinks it is theirs can submit a claim."
        return "Still missing. If you have seen it, message the poster."
    texts = {
        "claim_pending": "Someone has claimed this item. A custodian is checking the claim.",
        "ready_for_handover": "A claim was approved. The item is waiting for an in-person handover.",
        "recovered": "This item is back with its owner.",
        "closed": "This listing was closed by its poster.",
        "removed": "This listing was removed by an administrator.",
    }
    return texts.get(status, "")


def claim_next(claim_status):
    """Short 'what happens next' line for a claim, shown in lists."""
    texts = {
        "pending": "Waiting for a custodian to review.",
        "under_review": "Waiting for a custodian to review.",
        "approved": "Approved. Bring your student ID for pickup.",
        "rejected": "Not approved. Open it to read why.",
        "withdrawn": "You withdrew this claim.",
    }
    return texts.get(claim_status, "")


def claim_steps(claim_status, handover):
    """
    The progress steps of a claim (the little timeline on the claim page).
    Returns a list of dicts: label, note, state  (state = done | current | todo | stop)
    """
    hs = handover.handover_status if handover else ""
    steps = [
        {"label": "Submitted", "note": "Your statement was sent.", "state": "done"},
        {"label": "Under review", "note": "A custodian checks your details.", "state": "todo"},
        {"label": "Approved", "note": "Your claim was accepted.", "state": "todo"},
        {"label": "Handover", "note": "Collect it with your student ID.", "state": "todo"},
    ]

    if claim_status in ("pending", "under_review"):
        steps[1]["state"] = "current"
    elif claim_status == "approved":
        steps[1]["state"] = "done"
        steps[2]["state"] = "done"
        if hs == "completed":
            steps[3]["state"] = "done"
            steps[3]["note"] = "Item handed over."
        else:
            steps[3]["state"] = "current"
            steps[3]["note"] = "Pickup is scheduled." if hs == "scheduled" else "A custodian will arrange pickup."
    elif claim_status == "rejected":
        steps[1].update(state="stop", label="Not approved", note="See the decision below.")
        steps = steps[:2]
    elif claim_status == "withdrawn":
        steps[1].update(state="stop", label="Withdrawn", note="You withdrew this claim.")
        steps = steps[:2]
    return steps
