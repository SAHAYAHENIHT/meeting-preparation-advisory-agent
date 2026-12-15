"""
edit_requests.py  -  understand short edit commands for the current draft.

Examples:  "Reduce the meeting to 20 minutes"      -> duration_minutes = 20
           "Remove completed actions"              -> include_completed = False
           "Show completed actions"                -> include_completed = True
           "Use the notes from 2026-09-24"         -> previous_meeting_date = 2026-09-24
           "Change the objective to Budget review" -> objective = Budget review

This is plain Python (no LLM). It only turns the words into field changes; the workflow then
validates the changes and re-runs the approved rules. It never changes a rule or a tracker record.
If nothing is recognised, an empty dict is returned (the workflow may then ask the LLM, if configured).
"""

import re


def parse_edit_text(text):
    """Return a dict of field changes found in the text. Empty dict = not understood."""
    t = str(text or "").strip()
    low = t.lower()
    changes = {}

    if re.search(r"\b(remove|hide|exclude|drop|leave out)\b[^.]*\bcompleted\b", low):
        changes["include_completed"] = False
    elif re.search(r"\b(include|show|list|add)\b[^.]*\bcompleted\b", low):
        changes["include_completed"] = True

    m = re.search(r"\b(\d{1,3})\s*(?:min|mins|minutes?)\b", low)
    if m and re.search(r"\b(reduce|shorten|cut|change|make|set|extend|increase|lengthen|to|only)\b", low):
        changes["duration_minutes"] = int(m.group(1))

    m = re.search(r"\b(?:use|using|from|with)\b[^.]*\bnotes\b[^.]*?(\d{4}-\d{2}-\d{2})", low)
    if m:
        changes["previous_meeting_date"] = m.group(1)

    m = re.search(r"\bobjective\b\s*(?:to|:|is)\s*(.+)$", t, flags=re.IGNORECASE)
    if m and m.group(1).strip():
        changes["objective"] = m.group(1).strip().rstrip(".")
    return changes
