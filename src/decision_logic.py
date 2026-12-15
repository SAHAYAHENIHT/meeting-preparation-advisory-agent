"""
decision_logic.py  -  Step 4, Prompt 2: the decision rules as simple Python functions.

MAIN FUNCTION:  prepare_meeting_agenda(...)

It reads records with the lookup tools (lookup_tools.py), applies the rules in
docs/04_decision_plan.md, and returns ONE result dictionary.
All checks and calculations are plain Python. No AI model is used to decide anything.

It never changes the data, never sends anything, never approves anything.
The result is always a PROPOSAL that a person must review.
"""

import re
from datetime import timedelta

from lookup_tools import (clean_project_id, get_meeting_notes, get_pending_actions,
                          get_project_updates, parse_date)

# ----------------------------------------------------------------------
# SETTINGS  (all values below are ILLUSTRATIVE - To be confirmed with trainer.
# They come from the fictional meeting_guidelines.pdf, section 4.3.)
# ----------------------------------------------------------------------
OPENING_MINUTES = 3
CLOSING_MINUTES = 5
TIME_BOXES = {"Blocker": 10, "Overdue action": 7, "Upcoming decision": 8,
              "Other open action": 5, "Progress update": 3}
PRIORITY_RANK = {"High": 0, "Medium": 1, "Low": 2}

# Things the plan says are still "To be confirmed". They are listed in every result.
UNRESOLVED_ITEMS = [
    "Time boxes (opening 3, closing 5, blocker 10, overdue 7, decision 8, other action 5, update 3 min) are illustrative - confirm with trainer.",
    "Definition of 'upcoming decision' (a line under PENDING DECISIONS in the notes) is illustrative - confirm with trainer.",
    "Groups 4 (other open actions) and 5 (progress updates), and the order overdue-before-decisions, are illustrative - confirm with trainer.",
    "Order inside a group (priority, then due date, then action ID) is illustrative - confirm with trainer.",
    "Merging actions with the same description is illustrative - confirm with trainer.",
    "The 'recent updates' window (previous meeting date to meeting date) is illustrative - confirm with trainer.",
    "Once one item does not fit the time, all lower-priority items are deferred (illustrative).",
    "Only Open and Done statuses are recognised; DOCX notes are not supported yet.",
]

GUIDELINE_REFERENCE = ("meeting_guidelines.pdf, sections 4.1-4.5 (rules applied in code as "
                       "illustrative settings; the PDF is not read at run time)")

# Words that show the user asked for something the agent must never do.
_FORBIDDEN = [
    (r"\b(send|sending|email|e-mail|issue|schedule)\b.*\b(invite|invites|invitation|invitations)\b|\b(invite|invites|invitation|invitations)\b.*\b(send|sending)\b",
     "Sending invitations is not allowed. The agent only prepares a brief."),
    (r"\b(update|change|edit|modify|mark|close|set)\b.*\b(tracker|status|action|actions|done|completed)\b",
     "Changing tracker records or action statuses is not allowed. Only a person can do that."),
]


# ----------------------------------------------------------------------
# Small steps
# ----------------------------------------------------------------------
def check_request_boundaries(request_text):
    """Return a list of messages for anything in the request the agent must decline."""
    text = str(request_text or "").lower()
    return [message for pattern, message in _FORBIDDEN if re.search(pattern, text)]


def validate_inputs(project_id, meeting_date, objective, duration_minutes, previous_meeting_date=None):
    """Check the inputs. Returns (clean_inputs, list_of_problems). Nothing is guessed."""
    problems = []
    pid = clean_project_id(project_id)
    if not pid:
        problems.append("Project ID is required.")

    meeting = None
    if not str(meeting_date or "").strip():
        problems.append("Meeting date is required (YYYY-MM-DD).")
    else:
        meeting = parse_date(meeting_date)
        if meeting is None:
            problems.append(f"Meeting date '{meeting_date}' is not valid. Use YYYY-MM-DD.")

    obj = str(objective or "").strip()
    if not obj:
        problems.append("Meeting objective is required.")

    minutes = None
    if isinstance(duration_minutes, bool):
        pass
    elif isinstance(duration_minutes, int):
        minutes = duration_minutes
    elif isinstance(duration_minutes, str) and duration_minutes.strip().isdigit():
        minutes = int(duration_minutes.strip())
    if str(duration_minutes or "").strip() == "":
        problems.append("Meeting duration in minutes is required.")
    elif minutes is None or minutes <= 0:
        problems.append(f"Duration '{duration_minutes}' is not valid. Use a whole number of minutes above 0.")

    previous = None
    if str(previous_meeting_date or "").strip():
        previous = parse_date(previous_meeting_date)
        if previous is None:
            problems.append(f"Previous meeting date '{previous_meeting_date}' is not valid. Use YYYY-MM-DD.")

    clean = {"project_id": pid, "meeting_date": meeting.isoformat() if meeting else None,
             "objective": obj, "duration_minutes": minutes,
             "previous_meeting_date": previous.isoformat() if previous else None}
    return clean, problems


def choose_previous_notes(project_id, meeting_date, previous_meeting_date=None, data_dir=None):
    """
    Pick the previous meeting notes.
    Returns (note_or_None, question_or_None, all_notes, warnings).
    A question is returned when the person must choose.
    """
    day_before = (parse_date(meeting_date) - timedelta(days=1)).isoformat()
    found = get_meeting_notes(project_id, on_or_before=day_before, data_dir=data_dir)
    notes = found["records"]
    dates = [n["meeting_date"] for n in notes]

    if previous_meeting_date:
        for n in notes:
            if n["meeting_date"] == previous_meeting_date:
                return n, None, notes, found["warnings"]
        available = ", ".join(dates) if dates else "none"
        return None, (f"No notes found for {project_id} on {previous_meeting_date}. "
                      f"Available previous meetings: {available}."), notes, found["warnings"]
    if not notes:
        return None, None, notes, found["warnings"]
    if len(notes) == 1:
        return notes[0], None, notes, found["warnings"]
    return None, ("Several previous meetings exist. Which one should be used? "
                  f"Available: {', '.join(dates)}."), notes, found["warnings"]


def find_conflicts(note, tracker_actions):
    """
    Compare action statuses in the notes with the tracker.
    Different statuses are FLAGGED. The agent never chooses one.
    """
    if not note:
        return []
    by_id = {a["action_id"]: a for a in tracker_actions}
    conflicts = []
    for upd in note["action_updates"]:
        tracker = by_id.get(upd["action_id"])
        if tracker is None:
            conflicts.append({
                "action_id": upd["action_id"], "kind": "not_in_tracker",
                "notes_status": upd["status"], "tracker_status": None,
                "sources": [upd["source"]],
                "message": f"{upd['action_id']} appears in the notes ({upd['source']}) but not in the tracker for this project. A person should check."})
        elif tracker["status"].lower() != upd["status"].lower():
            conflicts.append({
                "action_id": upd["action_id"], "kind": "status_differs",
                "notes_status": upd["status"], "tracker_status": tracker["status"],
                "sources": [upd["source"], tracker["source"]],
                "message": (f"{upd['action_id']}: notes say '{upd['status']}' ({upd['source']}) but the tracker "
                            f"says '{tracker['status']}' ({tracker['source']}). A person must decide which is correct.")})
    return conflicts


def _normal(text):
    return re.sub(r"\s+", " ", str(text).strip().lower())


def merge_duplicate_actions(open_actions):
    """Merge open actions that have the same description. Returns a list of items (dicts)."""
    groups = {}
    for a in open_actions:
        groups.setdefault(_normal(a["description"]), []).append(a)
    merged = []
    for members in groups.values():
        members = sorted(members, key=lambda a: a["action_id"])
        owners = []
        for m in members:
            if m["owner"] not in owners:
                owners.append(m["owner"])
        merged.append({
            "action_ids": [m["action_id"] for m in members],
            "description": members[0]["description"],
            "owners": owners,
            "due_date": min(m["due_date"] for m in members),
            "priority": min((m["priority"] for m in members), key=PRIORITY_RANK.get),
            "sources": [m["source"] for m in members],
            "merged": len(members) > 1,
            "member_detail": [f"{m['action_id']} ({m['owner']}, due {m['due_date']})" for m in members],
        })
    return merged


def _action_sort_key(item):
    return (PRIORITY_RANK[item["priority"]], item["due_date"], item["action_ids"][0])


def build_agenda_items(meeting_date, open_actions, updates, note, conflicts):
    """Apply rules R1-R8: make the list of candidate items in priority order."""
    conflict_by_id = {c["action_id"]: c for c in conflicts}
    items = []

    def add(group, kind, title, reason, sources, **extra):
        items.append({"group": group, "type": kind, "title": title, "reason": reason,
                      "sources": sources, "action_ids": [], "owners": [], "priority": None,
                      "due_date": None, "conflict": None, "notes": [], **extra})

    # Group 1 - blockers (earliest first)
    for u in sorted((u for u in updates if u["blocker"]), key=lambda u: u["date"]):
        add(1, "Blocker", f"Blocker: {u['update']}",
            f"Blocker reported on {u['date']}. Blockers come first.", [u["source"]])

    # Groups 2 and 4 - actions (duplicates merged first)
    action_items = merge_duplicate_actions(open_actions)
    overdue = sorted((a for a in action_items if a["due_date"] < meeting_date), key=_action_sort_key)
    other = sorted((a for a in action_items if a["due_date"] >= meeting_date), key=_action_sort_key)

    def action_item(group, kind, a, reason):
        ids = ", ".join(a["action_ids"])
        notes = []
        if a["merged"]:
            notes.append("Merged duplicate topic: " + "; ".join(a["member_detail"]) + ".")
        hit = [conflict_by_id[i] for i in a["action_ids"] if i in conflict_by_id]
        add(group, kind, f"{kind} {ids}: {a['description']}", reason, a["sources"],
            action_ids=a["action_ids"], owners=a["owners"], priority=a["priority"],
            due_date=a["due_date"], notes=notes,
            conflict=" ".join(c["message"] for c in hit) or None)

    for a in overdue:
        action_item(2, "Overdue action", a,
                    f"Due {a['due_date']}, before the meeting date {meeting_date}, and not marked Done in the tracker.")

    # Group 3 - upcoming decisions (from the selected notes)
    if note:
        for text in note["pending_decisions"]:
            add(3, "Upcoming decision", f"Decision: {text}",
                f"Listed as a pending decision in the notes of {note['meeting_date']}.",
                [f"{note['file']}, PENDING DECISIONS"])

    for a in other:
        action_item(4, "Other open action", a,
                    f"Open action due {a['due_date']} (on or after the meeting date).")

    # Group 5 - progress updates (not blockers)
    for u in sorted((u for u in updates if not u["blocker"]), key=lambda u: u["date"]):
        add(5, "Progress update", f"Update: {u['update']}",
            f"Progress update dated {u['date']}.", [u["source"]])
    return items


def allocate_time(items, duration_minutes):
    """
    Give minutes to each item. When an item does not fit, it and every
    lower-priority item are deferred with a reason.
    """
    available = duration_minutes - OPENING_MINUTES - CLOSING_MINUTES
    agenda, deferred, used = [], [], 0
    stopped = False
    for item in items:
        minutes = TIME_BOXES[item["type"]]
        if not stopped and used + minutes <= available:
            used += minutes
            agenda.append({**item, "order": len(agenda) + 1, "minutes": minutes})
        elif stopped:
            deferred.append({**item, "minutes_needed": minutes,
                             "defer_reason": ("Not enough time: a higher-priority item was already deferred, "
                                              "so lower-priority items are deferred after it (illustrative rule).")})
        else:
            stopped = True
            deferred.append({**item, "minutes_needed": minutes,
                             "defer_reason": (f"Not enough time: needs {minutes} min, but only "
                                              f"{max(available - used, 0)} min were left, and higher-priority items come first.")})
    return agenda, deferred, {"meeting_minutes": duration_minutes, "opening_minutes": OPENING_MINUTES,
                              "closing_minutes": CLOSING_MINUTES, "available_for_items": available,
                              "minutes_used_by_items": used,
                              "total_planned_minutes": used + OPENING_MINUTES + CLOSING_MINUTES}


# ----------------------------------------------------------------------
# MAIN FUNCTION
# ----------------------------------------------------------------------
def _result(status, message, inputs, **extra):
    base = {"status": status,            # RECOMMENDATION / NEEDS_INFORMATION / CANNOT_RECOMMEND
            "message": message, "inputs": inputs,
            "recommendation": None, "agenda": [], "deferred_items": [], "conflicts": [],
            "rules_applied": [], "evidence": [], "missing_information": [], "limitations": [],
            "summary": {}, "time_summary": {}, "declined_requests": [],
            "unresolved_items": list(UNRESOLVED_ITEMS),
            "human_review_needed": True,
            "human_review_note": "This is a proposal. A person must review and decide. Nothing has been approved, sent or changed."}
    base.update(extra)
    return base


def prepare_meeting_agenda(project_id, meeting_date, objective, duration_minutes,
                           previous_meeting_date=None, include_completed=False,
                           request_text=None, data_dir=None):
    """
    Prepare a proposed meeting agenda for ONE project.

    Required: project_id, meeting_date ('YYYY-MM-DD'), objective, duration_minutes (whole number)
    Optional: previous_meeting_date ('YYYY-MM-DD')  - which earlier notes to use
              include_completed (True/False)        - also list completed actions (information only)
              request_text                           - anything else the user asked for
    Returns a result dictionary (see _result above for all keys).
    """
    declined = check_request_boundaries(request_text)
    inputs, problems = validate_inputs(project_id, meeting_date, objective, duration_minutes,
                                       previous_meeting_date)

    # --- Step 1: required information -----------------------------------
    if problems:
        return _result("NEEDS_INFORMATION", "I need more information before I can prepare an agenda.",
                       inputs, missing_information=problems, declined_requests=declined)

    pid, meeting = inputs["project_id"], inputs["meeting_date"]
    rules, limitations, missing, evidence_extra = [], [], [], []

    # --- Step 2: read records (existing lookup tools) -------------------
    actions_all = get_pending_actions(pid, include_completed=True, data_dir=data_dir)
    warnings = list(actions_all["warnings"])
    tracker_actions = actions_all["records"]
    open_actions = [a for a in tracker_actions if a["status"] != "Done"]
    done_actions = [a for a in tracker_actions if a["status"] == "Done"]

    # --- Step 3: previous notes -----------------------------------------
    note, question, all_notes, note_warnings = choose_previous_notes(
        pid, meeting, inputs["previous_meeting_date"], data_dir)
    warnings += note_warnings
    if question:
        return _result("NEEDS_INFORMATION", question, inputs,
                       missing_information=[question], declined_requests=declined,
                       limitations=warnings)
    if note is None:
        missing.append(f"No previous meeting notes found for {pid}. The brief uses the tracker and updates only.")
        limitations.append("No previous notes: earlier decisions, pending decisions and status conflicts could not be checked.")
    else:
        rules.append(f"Used previous notes dated {note['meeting_date']} ({note['file']}).")

    # --- Step 4: updates inside the window ------------------------------
    window_start = note["meeting_date"] if note else None
    updates_res = get_project_updates(pid, from_date=window_start, to_date=meeting, data_dir=data_dir)
    warnings += updates_res["warnings"]
    updates = updates_res["records"]
    if not updates:
        missing.append(f"No project updates found for {pid} in the window "
                       f"{window_start or 'start of records'} to {meeting}.")
    window_text = f"{window_start or 'the start of the records'} to {meeting}"
    limitations.append(f"Updates are taken from {window_text}. Earlier blockers are not shown (the data has no 'resolved' field).")

    # --- Step 5: nothing at all to work with ----------------------------
    pending_decisions = note["pending_decisions"] if note else []
    if not open_actions and not updates and not pending_decisions:
        why = actions_all["message"] if not tracker_actions else f"Project {pid} has no open actions."
        return _result("CANNOT_RECOMMEND",
                       f"I cannot make a recommendation: no suitable agenda item exists for {pid}. {why}",
                       inputs, missing_information=missing + [why], limitations=limitations + warnings,
                       declined_requests=declined)

    # --- Step 6: conflicts, items, time ----------------------------------
    conflicts = find_conflicts(note, tracker_actions)
    items = build_agenda_items(meeting, open_actions, updates, note, conflicts)
    available = inputs["duration_minutes"] - OPENING_MINUTES - CLOSING_MINUTES
    if available <= 0:
        return _result("CANNOT_RECOMMEND",
                       f"I cannot make a recommendation: a {inputs['duration_minutes']}-minute meeting leaves no time "
                       f"for items after opening ({OPENING_MINUTES} min) and closing ({CLOSING_MINUTES} min).",
                       inputs, conflicts=conflicts, missing_information=missing,
                       limitations=limitations + ["Time boxes are illustrative (to be confirmed)."] + warnings,
                       declined_requests=declined)

    agenda, deferred, time_summary = allocate_time(items, inputs["duration_minutes"])
    if not agenda:
        return _result("CANNOT_RECOMMEND",
                       "I cannot make a recommendation: even the highest-priority item does not fit in the time available.",
                       inputs, deferred_items=deferred, conflicts=conflicts, time_summary=time_summary,
                       missing_information=missing, limitations=limitations + warnings,
                       declined_requests=declined)

    # --- Step 7: explanation, evidence, summary --------------------------
    counts = {g: sum(1 for i in items if i["group"] == g) for g in range(1, 6)}
    rules += [
        f"R1 Blockers first: {counts[1]} blocker(s) found.",
        f"R2 Overdue actions (not Done, due before {meeting}): {counts[2]} found.",
        f"R3 Upcoming decisions (pending in notes): {counts[3]} found.",
        f"R4/R5 Other open actions: {counts[4]}; progress updates: {counts[5]}.",
        "R6 Sorted inside each group by priority, then due date, then action ID.",
        f"R7 Duplicate topics merged: {sum(1 for i in items if i['notes'])} item(s).",
        f"R8 Conflicts between notes and tracker flagged: {len(conflicts)}.",
        f"R9 Time: {time_summary['total_planned_minutes']} of {inputs['duration_minutes']} minutes planned "
        f"(opening {OPENING_MINUTES} + items {time_summary['minutes_used_by_items']} + closing {CLOSING_MINUTES}); "
        f"{len(deferred)} item(s) deferred.",
    ]
    if deferred:
        limitations.append(f"{len(deferred)} lower-priority item(s) were deferred because of the time limit - see deferred items.")
    if conflicts:
        limitations.append("Some sources disagree. Items with conflicts are on the agenda for a person to resolve; the agent did not choose a status.")
    if declined:
        limitations.append("Part of the request was declined (see declined requests).")

    sources = []
    for it in agenda + deferred:
        sources += it["sources"]
    for c in conflicts:
        sources += c["sources"]
    evidence = sorted(set(sources)) + [GUIDELINE_REFERENCE]

    summary = {"open_actions": len(open_actions),
               "overdue_actions": sum(1 for a in merge_duplicate_actions(open_actions) if a["due_date"] < meeting),
               "blockers_in_window": sum(1 for u in updates if u["blocker"]),
               "updates_in_window": len(updates),
               "pending_decisions": len(pending_decisions),
               "completed_actions_excluded": 0 if include_completed else len(done_actions)}
    if include_completed:
        summary["completed_actions"] = [f"{a['action_id']}: {a['description']} ({a['source']})" for a in done_actions]

    text = (f"Proposed agenda for {pid} on {meeting} ({inputs['duration_minutes']} min): "
            f"{len(agenda)} item(s), {len(deferred)} deferred.")
    return _result("RECOMMENDATION", text, inputs, recommendation=text, agenda=agenda,
                   deferred_items=deferred, conflicts=conflicts, rules_applied=rules,
                   evidence=evidence, missing_information=missing,
                   limitations=limitations + warnings, summary=summary,
                   time_summary=time_summary, declined_requests=declined)


# ----------------------------------------------------------------------
# Named agenda functions from the project blueprint (build steps 3).
# They reuse prepare_meeting_agenda / allocate_time, so no rule is written twice.
# ----------------------------------------------------------------------
_NO_LIMIT_MINUTES = 100000   # lets every item "fit", so we get the full priority order


def prioritise_agenda_items(project_id, meeting_date, previous_meeting_date=None, data_dir=None):
    """
    Order the candidate agenda items using the explicit rules (blockers first, then overdue
    actions, upcoming decisions, other open actions, progress updates). No time limit is applied.
    Returns {"status": "OK" or the reason it could not be done, "message", "items", "conflicts", ...}
    """
    r = prepare_meeting_agenda(project_id, meeting_date, "prioritisation only", _NO_LIMIT_MINUTES,
                               previous_meeting_date=previous_meeting_date, data_dir=data_dir)
    if r["status"] != "RECOMMENDATION":
        return {"status": r["status"], "message": r["message"], "items": [], "conflicts": r["conflicts"],
                "missing_information": r["missing_information"]}
    items = []
    for n, item in enumerate(r["agenda"], start=1):
        clean = {k: v for k, v in item.items() if k not in ("minutes", "order")}
        clean["priority_order"] = n
        items.append(clean)
    return {"status": "OK", "message": f"{len(items)} candidate item(s) in priority order.",
            "items": items, "conflicts": r["conflicts"], "missing_information": r["missing_information"],
            "limitations": r["limitations"]}


def allocate_agenda_time(items, duration_minutes):
    """
    Keep the proposed agenda inside the meeting duration. items come from prioritise_agenda_items.
    Returns {"status", "message", "agenda", "deferred_items", "time_summary"}.
    """
    if isinstance(duration_minutes, bool) or not isinstance(duration_minutes, int) or duration_minutes <= 0:
        return {"status": "NEEDS_INFORMATION", "message": "Duration must be a whole number of minutes above 0.",
                "agenda": [], "deferred_items": [], "time_summary": {}}
    unknown = [i.get("type") for i in items if i.get("type") not in TIME_BOXES]
    if unknown:
        return {"status": "NEEDS_INFORMATION", "message": f"Unknown item type(s): {sorted(set(map(str, unknown)))}.",
                "agenda": [], "deferred_items": [], "time_summary": {}}
    if duration_minutes - OPENING_MINUTES - CLOSING_MINUTES <= 0:
        return {"status": "CANNOT_RECOMMEND",
                "message": f"A {duration_minutes}-minute meeting leaves no time after opening and closing.",
                "agenda": [], "deferred_items": list(items), "time_summary": {}}
    agenda, deferred, summary = allocate_time(items, duration_minutes)
    return {"status": "OK", "message": f"{len(agenda)} item(s) planned, {len(deferred)} deferred.",
            "agenda": agenda, "deferred_items": deferred, "time_summary": summary}


# ----------------------------------------------------------------------
# Simple example:  py src/decision_logic.py
# ----------------------------------------------------------------------
def _print(result):
    print(f"STATUS: {result['status']}\n{result['message']}")
    for it in result["agenda"]:
        print(f"  {it['order']}. [{it['minutes']} min] {it['title']}")
        if it["conflict"]:
            print(f"       CONFLICT: {it['conflict']}")
    for it in result["deferred_items"]:
        print(f"  deferred: {it['title']} -> {it['defer_reason']}")
    for m in result["missing_information"]:
        print("  missing:", m)
    for d in result["declined_requests"]:
        print("  declined:", d)


if __name__ == "__main__":
    print("=== Normal case: PRJ-7, 60 minutes, notes chosen ===")
    _print(prepare_meeting_agenda("PRJ-7", "2026-10-23", "Weekly sync", 60, previous_meeting_date="2026-10-08"))
    print("\n=== Missing details ===")
    _print(prepare_meeting_agenda("PRJ-7", "", "", None))
