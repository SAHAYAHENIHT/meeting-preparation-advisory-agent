"""
save_result.py  -  Step 3, Prompt 4: save one completed advisory result.

What it does:
  * Saves ONE result in the local folder "saved_briefs" (nothing is sent anywhere).
  * Each result gets a unique ID built from its content, so submitting the
    SAME result again does not create a duplicate, and a DIFFERENT result
    never overwrites an earlier one.
  * Saving is only saving. It does not approve or carry out the recommendation.
  * It never touches the KnowledgeSource data.

Two files are written for each result:
  BRIEF-xxxxxxxxxxxx.json   (the full record - easy for programs to read)
  BRIEF-xxxxxxxxxxxx.md     (the same content - easy for people to read)
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path

DEFAULT_SAVE_DIR = Path(__file__).resolve().parent.parent / "saved_briefs"

STATUS_NOTE = ("PROPOSAL ONLY - saving this record does not approve or carry out "
               "anything. A person must review it.")


def _make_brief_id(content):
    """Same content -> same ID. Different content -> different ID."""
    text = json.dumps(content, sort_keys=True, ensure_ascii=False, default=str)
    return "BRIEF-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12].upper()


def _as_list(value):
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _to_markdown(record):
    lines = [f"# Meeting brief {record['brief_id']}", "",
             f"*Saved: {record['saved_at']}*", "", f"**{record['status_note']}**", "",
             "## Request / inputs"]
    lines += [f"- {k}: {v}" for k, v in record["inputs"].items()] or ["- (none)"]
    lines += ["", "## Recommendation"]
    rec = record["recommendation"]
    if isinstance(rec, (dict, list)):
        lines += ["```json", json.dumps(rec, indent=2, ensure_ascii=False), "```"]
    else:
        lines.append(str(rec))
    for title, key in (("Evidence / source references", "evidence"),
                       ("Missing information", "missing_information"),
                       ("Limitations", "limitations")):
        lines += ["", f"## {title}"]
        lines += [f"- {x}" for x in record[key]] or ["- (none)"]
    return "\n".join(lines) + "\n"


def save_meeting_brief(inputs, recommendation, evidence=None, missing_information=None,
                       limitations=None, save_dir=None):
    """
    Save one completed advisory result.

    inputs               dict   what the user asked (e.g. project ID, date, objective, duration)
    recommendation       dict / list / text   the proposed agenda or outcome
    evidence             list   source references used
    missing_information  list   anything that was missing
    limitations          list   known limits of the advice

    Returns a dictionary:
      {"saved": True/False, "already_saved": True/False,
       "brief_id": ..., "path": ..., "message": ...}
    """
    # 1. Check what we were given.
    if not isinstance(inputs, dict) or not inputs:
        return {"saved": False, "already_saved": False, "brief_id": None, "path": None,
                "message": "Nothing saved: 'inputs' must be a non-empty dictionary."}
    if recommendation in (None, "", [], {}):
        return {"saved": False, "already_saved": False, "brief_id": None, "path": None,
                "message": "Nothing saved: there is no recommendation or outcome to save."}

    content = {"inputs": inputs, "recommendation": recommendation,
               "evidence": _as_list(evidence),
               "missing_information": _as_list(missing_information),
               "limitations": _as_list(limitations)}

    # 2. Same content -> same ID (this is how accidental duplicates are avoided).
    brief_id = _make_brief_id(content)
    folder = Path(save_dir or DEFAULT_SAVE_DIR)
    json_path = folder / f"{brief_id}.json"
    md_path = folder / f"{brief_id}.md"

    try:
        folder.mkdir(parents=True, exist_ok=True)
        if json_path.exists():
            return {"saved": True, "already_saved": True, "brief_id": brief_id,
                    "path": str(json_path),
                    "message": f"This result was already saved as {brief_id}. "
                               f"No new file was created."}

        record = {"brief_id": brief_id,
                  "saved_at": datetime.now().isoformat(timespec="seconds"),
                  "status_note": STATUS_NOTE, **content}

        # Mode "x" means: create a new file, and fail if it already exists
        # (so an earlier result can never be overwritten).
        with open(json_path, "x", encoding="utf-8") as f:
            json.dump(record, f, indent=2, ensure_ascii=False, default=str)
        with open(md_path, "x", encoding="utf-8") as f:
            f.write(_to_markdown(record))
    except (OSError, TypeError, ValueError) as err:
        return {"saved": False, "already_saved": False, "brief_id": brief_id, "path": None,
                "message": f"Saving failed. Nothing was approved or carried out. Reason: {err}"}

    return {"saved": True, "already_saved": False, "brief_id": brief_id,
            "path": str(json_path),
            "message": f"Saved as {brief_id}. Saving does not approve the recommendation."}


# Simple example:  py src/save_result.py   (uses a temporary folder, so nothing is left behind)
if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        demo = dict(inputs={"project_id": "PRJ-7", "meeting_date": "2026-10-23",
                            "objective": "Weekly sync", "duration_minutes": 45},
                    recommendation="Example proposed agenda: 1) Blockers 2) Overdue actions",
                    evidence=["action_tracker.csv, line 3"],
                    limitations=["Demo example"], save_dir=tmp)
        print(save_meeting_brief(**demo))
        print(save_meeting_brief(**demo))                      # same again -> no duplicate
        demo["recommendation"] = "A different agenda"
        print(save_meeting_brief(**demo))                      # different -> new file
        print(save_meeting_brief(inputs={}, recommendation="x", save_dir=tmp))  # bad input
