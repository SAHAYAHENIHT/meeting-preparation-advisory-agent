"""
lookup_tools.py  -  Step 3, Prompt 3: information lookup tools.

These tools only READ the prepared files in the KnowledgeSource folder.
They never change those files, never guess a value, and always say where
each piece of information came from.

Every tool returns a dictionary with the same shape:
    {
      "found":    True / False,       # was at least one record found?
      "message":  "plain-language summary",
      "records":  [ ... ],            # the information (each has a "source")
      "warnings": [ ... ],            # rows or files that were skipped, and why
    }
"""

import csv
import re
from datetime import date
from pathlib import Path

# The KnowledgeSource folder sits next to the "src" folder.
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "KnowledgeSource"

ALLOWED_PRIORITIES = {"High", "Medium", "Low"}   # To be confirmed with trainer
ALLOWED_STATUSES = {"Open", "Done"}              # To be confirmed with trainer
DONE_STATUS = "Done"


# ----------------------------------------------------------------------
# Small helper functions (shared by all tools)
# ----------------------------------------------------------------------
def clean_project_id(project_id):
    """Trim spaces and use capital letters, so 'prj-7 ' matches 'PRJ-7'."""
    return str(project_id or "").strip().upper()


def parse_date(text):
    """Turn 'YYYY-MM-DD' into a date. Return None if it is not a valid date."""
    try:
        return date.fromisoformat(str(text).strip())
    except (ValueError, TypeError):
        return None


def _data_path(data_dir, *parts):
    return Path(data_dir or DEFAULT_DATA_DIR).joinpath(*parts)


def _result(found, message, records=None, warnings=None):
    return {"found": found, "message": message,
            "records": records or [], "warnings": warnings or []}


def read_csv_file(path, required_columns):
    """
    Read a CSV file (read-only).
    Lines starting with '#' are skipped (they hold the SYNTHETIC label).
    Returns (rows, error_message). Each row is a dict plus "_line" (line number).
    """
    path = Path(path)
    if not path.exists():
        return [], f"File not found: {path.name}"
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            lines = [(n, line) for n, line in enumerate(f, start=1)
                     if line.strip() and not line.lstrip().startswith("#")]
    except OSError as err:
        return [], f"Could not read {path.name}: {err}"
    if not lines:
        return [], f"{path.name} is empty."
    reader = csv.reader(line for _, line in lines)
    header = [h.strip() for h in next(reader)]
    missing = [c for c in required_columns if c not in header]
    if missing:
        return [], f"{path.name} is missing column(s): {', '.join(missing)}"
    rows = []
    for (line_no, _), values in zip(lines[1:], reader):
        row = {h: (values[i].strip() if i < len(values) else "") for i, h in enumerate(header)}
        row["_line"] = line_no
        rows.append(row)
    return rows, None


# ----------------------------------------------------------------------
# Tool 1: get_pending_actions
# ----------------------------------------------------------------------
def get_pending_actions(project_id, include_completed=False, data_dir=None):
    """
    List the actions for ONE project from action_tracker.csv.
    By default actions with status 'Done' are left out.
    """
    pid = clean_project_id(project_id)
    if not pid:
        return _result(False, "Project ID is missing. Please provide a project ID.")

    rows, error = read_csv_file(
        _data_path(data_dir, "action_tracker.csv"),
        ["action_id", "project_id", "description", "owner", "due_date", "priority", "status"])
    if error:
        return _result(False, error)

    records, warnings, project_rows = [], [], 0
    for row in rows:
        if clean_project_id(row["project_id"]) != pid:
            continue
        project_rows += 1
        source = f"action_tracker.csv, line {row['_line']}"
        problems = []
        if not row["action_id"]:
            problems.append("action_id is empty")
        if parse_date(row["due_date"]) is None:
            problems.append(f"due_date '{row['due_date']}' is not YYYY-MM-DD")
        if row["priority"] not in ALLOWED_PRIORITIES:
            problems.append(f"priority '{row['priority']}' is not recognised")
        if row["status"] not in ALLOWED_STATUSES:
            problems.append(f"status '{row['status']}' is not recognised")
        if problems:
            warnings.append(f"Skipped {source}: " + "; ".join(problems))
            continue
        if row["status"] == DONE_STATUS and not include_completed:
            continue
        records.append({
            "action_id": row["action_id"], "project_id": pid,
            "description": row["description"], "owner": row["owner"],
            "due_date": row["due_date"], "priority": row["priority"],
            "status": row["status"], "source": source})

    if project_rows == 0:
        return _result(False, f"No actions found for project {pid} in action_tracker.csv.",
                       warnings=warnings)
    if not records:
        return _result(False, f"Project {pid} has actions, but none match "
                              f"(completed actions are excluded).", warnings=warnings)
    return _result(True, f"Found {len(records)} action(s) for project {pid}.", records, warnings)


# ----------------------------------------------------------------------
# Tool 2: get_project_updates
# ----------------------------------------------------------------------
def get_project_updates(project_id, from_date=None, to_date=None, data_dir=None):
    """
    List the updates for ONE project from project_updates.csv.
    from_date and to_date are optional ('YYYY-MM-DD', both days included).
    """
    pid = clean_project_id(project_id)
    if not pid:
        return _result(False, "Project ID is missing. Please provide a project ID.")
    start = end = None
    if from_date:
        start = parse_date(from_date)
        if start is None:
            return _result(False, f"from_date '{from_date}' is not a valid date (use YYYY-MM-DD).")
    if to_date:
        end = parse_date(to_date)
        if end is None:
            return _result(False, f"to_date '{to_date}' is not a valid date (use YYYY-MM-DD).")
    if start and end and start > end:
        return _result(False, "from_date is later than to_date.")

    rows, error = read_csv_file(_data_path(data_dir, "project_updates.csv"),
                                ["project_id", "date", "update", "blocker"])
    if error:
        return _result(False, error)

    records, warnings, project_rows = [], [], 0
    for row in rows:
        if clean_project_id(row["project_id"]) != pid:
            continue
        project_rows += 1
        source = f"project_updates.csv, line {row['_line']}"
        d = parse_date(row["date"])
        if d is None:
            warnings.append(f"Skipped {source}: date '{row['date']}' is not YYYY-MM-DD")
            continue
        if row["blocker"] not in ("Y", "N"):
            warnings.append(f"Skipped {source}: blocker '{row['blocker']}' must be Y or N")
            continue
        if (start and d < start) or (end and d > end):
            continue
        records.append({"project_id": pid, "date": row["date"], "update": row["update"],
                        "blocker": row["blocker"] == "Y", "source": source})

    records.sort(key=lambda r: r["date"])
    if project_rows == 0:
        return _result(False, f"No updates found for project {pid} in project_updates.csv.",
                       warnings=warnings)
    if not records:
        return _result(False, f"Project {pid} has updates, but none in the date range requested.",
                       warnings=warnings)
    return _result(True, f"Found {len(records)} update(s) for project {pid}.", records, warnings)


# ----------------------------------------------------------------------
# Tool 3: get_meeting_notes
# ----------------------------------------------------------------------
_HEADINGS = {"DECISIONS", "ACTION UPDATES", "PENDING DECISIONS"}


def _parse_note_file(path):
    """Read one TXT note. Returns (note_dict, problem_text)."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as err:
        return None, f"Could not read {path.name}: {err}"

    project_id, meeting_date = "", ""
    sections = {name: [] for name in _HEADINGS}
    current = None
    for line in lines:
        text = line.strip()
        if text.lower().startswith("project id:"):
            project_id = clean_project_id(text.split(":", 1)[1])
        elif text.lower().startswith("meeting date:"):
            meeting_date = text.split(":", 1)[1].strip()
        elif text.upper() in _HEADINGS:
            current = text.upper()
        elif current and text:
            sections[current].append(text)

    if not project_id:
        return None, f"Skipped {path.name}: no 'Project ID:' line"
    if parse_date(meeting_date) is None:
        return None, f"Skipped {path.name}: 'Meeting date:' is missing or not YYYY-MM-DD"

    decisions = [t.lstrip("- ").strip() for t in sections["DECISIONS"]]
    pending = [t.lstrip("- ").strip() for t in sections["PENDING DECISIONS"]
               if not t.lstrip("- ").strip().lower().startswith("none")]
    action_updates = []
    for t in sections["ACTION UPDATES"]:
        parts = [p.strip() for p in t.split("|")]
        if len(parts) >= 2 and parts[0] and parts[1]:
            action_updates.append({"action_id": parts[0], "status": parts[1],
                                   "comment": parts[2] if len(parts) > 2 else "",
                                   "source": f"{path.name}, ACTION UPDATES"})
    return {"project_id": project_id, "meeting_date": meeting_date, "file": path.name,
            "decisions": decisions, "action_updates": action_updates,
            "pending_decisions": pending, "source": path.name}, None


def get_meeting_notes(project_id, on_or_before=None, data_dir=None):
    """
    Find previous meeting notes (TXT files) for ONE project.
    on_or_before (optional, 'YYYY-MM-DD'): ignore notes dated after this day.
    Notes are returned newest first.
    """
    pid = clean_project_id(project_id)
    if not pid:
        return _result(False, "Project ID is missing. Please provide a project ID.")
    limit = None
    if on_or_before:
        limit = parse_date(on_or_before)
        if limit is None:
            return _result(False, f"Date '{on_or_before}' is not valid (use YYYY-MM-DD).")

    folder = _data_path(data_dir, "meeting_notes")
    if not folder.is_dir():
        return _result(False, "The meeting_notes folder was not found.")

    records, warnings = [], []
    for path in sorted(folder.glob("*.txt")):
        note, problem = _parse_note_file(path)
        if problem:
            warnings.append(problem)
        elif note["project_id"] == pid and (limit is None or parse_date(note["meeting_date"]) <= limit):
            records.append(note)

    records.sort(key=lambda n: n["meeting_date"], reverse=True)
    if not records:
        return _result(False, f"No previous meeting notes found for project {pid}.", warnings=warnings)
    return _result(True, f"Found {len(records)} meeting note file(s) for project {pid}.", records, warnings)


# ----------------------------------------------------------------------
# Simple example:  py src/lookup_tools.py
# ----------------------------------------------------------------------
if __name__ == "__main__":
    for tool, args in [(get_pending_actions, ("PRJ-7",)),
                       (get_project_updates, ("PRJ-7",)),
                       (get_meeting_notes, ("PRJ-7",)),
                       (get_pending_actions, ("PRJ-99",))]:
        out = tool(*args)
        print(f"\n{tool.__name__}{args} -> found={out['found']}: {out['message']}")
        for rec in out["records"][:3]:
            print("   ", {k: v for k, v in rec.items() if k in ("action_id", "description", "date", "update", "meeting_date", "source")})
        for w in out["warnings"]:
            print("    WARNING:", w)
