"""
langchain_tools.py  -  the existing functions as LangChain tools (Step 5 Prompt 1, extended).

Every tool is a thin wrapper: it calls an existing function and returns its result unchanged.
No rule or lookup logic is written here.

READ-ONLY lookups:      get_pending_actions_tool, get_project_updates_tool, get_meeting_notes_tool
READ-ONLY evidence:     retrieve_evidence_tool           (finds sources, grades relevance)
RULE EVALUATION:        find_conflicts_tool              (notes vs tracker)
                        prioritise_agenda_items_tool     (explicit priority rules)
                        allocate_agenda_time_tool        (fit the agenda to the meeting time)

NOT exposed on purpose - an LLM must never be able to call these:
  * save_meeting_brief      - saving stays under the control of the application / a person
  * prepare_meeting_agenda  - the full decision is run by the workflow, not chosen by the LLM
No tool approves a decision, sends an invitation or changes a tracker record.
"""

from typing import Optional

from langchain_core.tools import tool

import decision_logic
import evidence_retrieval
import lookup_tools


# ---------------------------------------------------------------- lookups
@tool
def get_pending_actions_tool(project_id: str, include_completed: bool = False) -> dict:
    """List the actions for ONE project from the action tracker (completed actions are
    left out unless include_completed is true). Needs: project_id such as 'PRJ-7'.
    Returns found, message, records (each with its source file and line) and warnings."""
    return lookup_tools.get_pending_actions(project_id, include_completed=include_completed)


@tool
def get_project_updates_tool(project_id: str, from_date: Optional[str] = None,
                             to_date: Optional[str] = None) -> dict:
    """List project updates (with blocker flag) for ONE project. Needs: project_id.
    Optional from_date and to_date in YYYY-MM-DD. Returns found, message, records
    (each with its source file and line) and warnings."""
    return lookup_tools.get_project_updates(project_id, from_date=from_date, to_date=to_date)


@tool
def get_meeting_notes_tool(project_id: str, on_or_before: Optional[str] = None) -> dict:
    """Find previous meeting notes for ONE project: decisions, action statuses and pending
    decisions. Needs: project_id. Optional on_or_before date (YYYY-MM-DD). Newest first.
    Returns found, message, records (each with its source file) and warnings."""
    return lookup_tools.get_meeting_notes(project_id, on_or_before=on_or_before)


# ---------------------------------------------------------------- document retrieval
@tool
def retrieve_evidence_tool(project_id: str, meeting_date: str, objective: str,
                           previous_meeting_date: Optional[str] = None) -> dict:
    """Search the project files (tracker, updates, meeting notes, guidelines PDF) for evidence
    about ONE project and label each result Relevant / Partly relevant / Not relevant with a
    reason and its source (file and line, section or page). Needs: project_id, meeting_date
    (YYYY-MM-DD) and objective. Returns evidence, relevant_found, assumptions and unreadable documents."""
    inputs, problems = decision_logic.validate_inputs(project_id, meeting_date, objective, 1, previous_meeting_date)
    if problems:
        return {"relevant_found": False, "evidence": [], "problems": problems}
    return evidence_retrieval.retrieve_evidence(inputs, {"objective": objective})


# ---------------------------------------------------------------- rule evaluation
@tool
def find_conflicts_tool(project_id: str, meeting_date: str, previous_meeting_date: Optional[str] = None) -> dict:
    """Compare action statuses in the previous meeting notes with the action tracker and FLAG every
    difference (it never picks a status). Needs: project_id and meeting_date (YYYY-MM-DD). Optional
    previous_meeting_date to choose which notes to use. Returns the flagged conflicts with both sources."""
    inputs, problems = decision_logic.validate_inputs(project_id, meeting_date, "conflict check", 1, previous_meeting_date)
    if problems:
        return {"found": False, "conflicts": [], "problems": problems}
    note, question, _all, _warn = decision_logic.choose_previous_notes(
        inputs["project_id"], inputs["meeting_date"], inputs["previous_meeting_date"])
    if question:
        return {"found": False, "conflicts": [], "question": question}
    actions = lookup_tools.get_pending_actions(inputs["project_id"], include_completed=True)["records"]
    conflicts = decision_logic.find_conflicts(note, actions)
    return {"found": bool(conflicts), "conflicts": conflicts,
            "message": f"{len(conflicts)} conflict(s) flagged." if note else "No previous notes, so nothing to compare."}


@tool
def prioritise_agenda_items_tool(project_id: str, meeting_date: str, previous_meeting_date: Optional[str] = None) -> dict:
    """Order the candidate agenda items with the explicit rules: blockers first, then overdue actions,
    upcoming decisions, other open actions and progress updates (duplicates merged). Needs: project_id and
    meeting_date (YYYY-MM-DD). Returns the ordered items, each with a reason and its sources. No time limit applied."""
    return decision_logic.prioritise_agenda_items(project_id, meeting_date, previous_meeting_date)


@tool
def allocate_agenda_time_tool(project_id: str, meeting_date: str, duration_minutes: int,
                              previous_meeting_date: Optional[str] = None) -> dict:
    """Give minutes to the prioritised agenda items so the agenda fits the meeting duration, and defer
    lower-priority items with a reason. Needs: project_id, meeting_date (YYYY-MM-DD), duration_minutes."""
    ordered = decision_logic.prioritise_agenda_items(project_id, meeting_date, previous_meeting_date)
    if ordered["status"] != "OK":
        return {"status": ordered["status"], "message": ordered["message"], "agenda": [], "deferred_items": []}
    return decision_logic.allocate_agenda_time(ordered["items"], duration_minutes)


# The list the workflow (and an LLM, if one is ever allowed to choose tools) may use.
LOOKUP_TOOLS = [get_pending_actions_tool, get_project_updates_tool, get_meeting_notes_tool]
ANALYSIS_TOOLS = [retrieve_evidence_tool, find_conflicts_tool, prioritise_agenda_items_tool, allocate_agenda_time_tool]
ALL_TOOLS = LOOKUP_TOOLS + ANALYSIS_TOOLS
TOOLS_BY_NAME = {t.name: t for t in ALL_TOOLS}


if __name__ == "__main__":
    for t in ALL_TOOLS:
        print(t.name, "->", list(t.args))
    print(allocate_agenda_time_tool.invoke({"project_id": "PRJ-7", "meeting_date": "2026-10-23",
                                            "duration_minutes": 30, "previous_meeting_date": "2026-10-08"})["message"])
