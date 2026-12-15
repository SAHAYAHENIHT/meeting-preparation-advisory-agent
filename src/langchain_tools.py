"""
langchain_tools.py  -  Step 5, Prompt 1: the existing lookup functions as LangChain tools.

Only SAFE, READ-ONLY lookup functions are exposed here. Each tool is a thin wrapper:
it calls the existing function in lookup_tools.py and returns its result unchanged.
No lookup logic is rewritten.

NOT exposed on purpose (the LLM must never be able to call them):
  * save_meeting_brief   - saving stays under the control of the application / a person
  * prepare_meeting_agenda - the decision function is called by the workflow, not by the LLM
"""

from typing import Optional

from langchain_core.tools import tool

import lookup_tools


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


# The list the workflow (and later an LLM) is allowed to use.
LOOKUP_TOOLS = [get_pending_actions_tool, get_project_updates_tool, get_meeting_notes_tool]
TOOLS_BY_NAME = {t.name: t for t in LOOKUP_TOOLS}


if __name__ == "__main__":
    for t in LOOKUP_TOOLS:
        print(t.name, "->", list(t.args))
    print(get_pending_actions_tool.invoke({"project_id": "PRJ-7"})["message"])
