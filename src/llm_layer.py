"""
llm_layer.py  -  Step 5, Prompt 3: the LLM connection (optional helper only).

The LLM may ONLY:
  1. understand free text and put it into the project's fields   (parse_user_text)
  2. ask a clear follow-up question when something is missing    (phrase_followup)
  3. explain the result that the Python decision function returned (explain_result)

The LLM never applies rules, calculates, picks agenda items or makes a decision.
Its output is only a draft: fields from the LLM are re-validated by Python, and an
explanation is rejected if it mentions an action ID or date that is not in the result.

CONFIGURATION (nothing secret is stored in code):
  MEETING_AGENT_LLM   =  provider:model       (the provider and model your trainer approved)
  plus that provider's own API-key environment variable, set outside the code.
  The matching LangChain provider package must also be installed.
If any of this is missing, get_llm() says what is missing and the workflow runs without the LLM.
"""

import json
import os
import re
from typing import Optional

from pydantic import BaseModel, Field

ENV_VAR = "MEETING_AGENT_LLM"

SETUP_HELP = (
    f"No approved LLM is configured, so free-text understanding and the written explanation are switched off. "
    f"The rules and the recommendation still work. To switch the LLM on: (1) ask your trainer which provider and "
    f"model are approved, (2) install that provider's LangChain package, (3) set the environment variable "
    f"{ENV_VAR}=provider:model and the provider's API-key variable (outside the code), then restart the app.")


def get_llm():
    """Return (llm_or_None, status_message). Never prints or returns a credential."""
    spec = os.environ.get(ENV_VAR, "").strip()
    if not spec:
        return None, SETUP_HELP
    try:
        from langchain.chat_models import init_chat_model
        return init_chat_model(spec, temperature=0), f"LLM configured: {spec}"
    except Exception as err:   # missing package, unknown provider, bad setting
        return None, (f"The LLM setting '{spec}' could not be used ({type(err).__name__}: {str(err)[:150]}). "
                      f"{SETUP_HELP}")


class RequestFields(BaseModel):
    """Only what the user actually wrote. Leave a field empty if it is not stated."""
    project_id: Optional[str] = Field(None, description="Project ID such as PRJ-7")
    meeting_date: Optional[str] = Field(None, description="Meeting date as YYYY-MM-DD, only if clearly stated")
    objective: Optional[str] = Field(None, description="Meeting objective in the user's words")
    duration_minutes: Optional[int] = Field(None, description="Meeting length in minutes, only if clearly stated")
    previous_meeting_date: Optional[str] = Field(None, description="Date of the previous meeting to use, YYYY-MM-DD")


def parse_user_text(llm, text):
    """LLM job 1: organise free text into fields. Returns (fields_dict, error_message)."""
    try:
        structured = llm.with_structured_output(RequestFields)
        parsed = structured.invoke([
            ("system", "Extract meeting-preparation fields from the user's message. Use ONLY what the user "
                       "wrote. If a field is not stated, leave it empty. Never guess a date, project ID or duration."),
            ("human", text)])
        data = parsed.model_dump() if hasattr(parsed, "model_dump") else dict(parsed)
        return {k: v for k, v in data.items() if v not in (None, "")}, None
    except Exception as err:
        return {}, f"The LLM could not read the request ({type(err).__name__}). Please use the form fields."


class EditFields(BaseModel):
    """Only the changes the user clearly asked for. Leave a field empty if it is not mentioned."""
    duration_minutes: Optional[int] = Field(None, description="New meeting length in minutes")
    include_completed: Optional[bool] = Field(None, description="True to also list completed actions, False to remove them")
    previous_meeting_date: Optional[str] = Field(None, description="Date of the previous meeting notes to use, YYYY-MM-DD")
    objective: Optional[str] = Field(None, description="New meeting objective")


def parse_edit(llm, text):
    """LLM job 1b: read an edit command the Python parser did not recognise. Returns (changes, error)."""
    try:
        parsed = llm.with_structured_output(EditFields).invoke([
            ("system", "The user wants to change a draft meeting agenda. Extract ONLY the changes they clearly asked "
                       "for. Leave anything not mentioned empty. Never guess."),
            ("human", text)])
        data = parsed.model_dump() if hasattr(parsed, "model_dump") else dict(parsed)
        return {k: v for k, v in data.items() if v not in (None, "")}, None
    except Exception as err:
        return {}, f"The LLM could not read the edit ({type(err).__name__})."


def phrase_followup(llm, questions):
    """LLM job 2: ask a clear, polite follow-up question. Falls back to None on any problem."""
    try:
        reply = llm.invoke([
            ("system", "Turn the list of missing or invalid items into ONE short, polite follow-up question. "
                       "Mention only the items listed. Do not add new requirements."),
            ("human", "\n".join(f"- {q}" for q in questions))])
        return reply_text(reply) or None
    except Exception:
        return None


def reply_text(reply):
    """
    Get plain text out of a model reply. Some models (for example newer Gemini models) return a list of
    content blocks such as [{'type': 'text', 'text': '...', 'extras': {...}}] instead of a string.
    Only the text blocks are kept; internal fields such as signatures are dropped.
    """
    content = getattr(reply, "content", reply)
    if isinstance(content, str):
        return content.strip()
    parts = []
    for block in content if isinstance(content, list) else [content]:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type", "text") == "text":
            parts.append(str(block.get("text", "")))
    return "".join(parts).strip()


def _ids_and_dates(text):
    return set(re.findall(r"\bA-\d+\b", text)) | set(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text))


def explain_result(llm, result):
    """
    LLM job 3: explain the Python result in plain language.
    Returns (explanation_or_None, note). The explanation is rejected if it contains an
    action ID or date that is not in the result.
    """
    facts = json.dumps(result, ensure_ascii=False, default=str)
    try:
        reply = llm.invoke([
            ("system", "You explain the result of a meeting-preparation tool in plain language. Use ONLY the "
                       "JSON provided. Do not add facts, rules, sources, names, dates or action IDs that are not "
                       "in the JSON. If the outcome is NEEDS_INFORMATION or NOT_ENOUGH_EVIDENCE, say clearly "
                       "that no recommendation can be made and why. Say that a person must review the proposal. "
                       "Do not change the agenda or the minutes. Write short plain sentences. Do not repeat "
                       "labels (for example write 'Overdue action A-21: Sign off requirements document', not "
                       "'Overdue action: Overdue action A-21')."),
            ("human", facts)])
        text = reply_text(reply)
        if not text:
            return None, "The LLM returned an empty explanation."
    except Exception as err:
        return None, f"The LLM explanation could not be produced ({type(err).__name__})."
    extra = _ids_and_dates(text) - _ids_and_dates(facts)
    if extra:
        return None, ("The LLM explanation was discarded because it mentioned details that are not in the result: "
                      + ", ".join(sorted(extra)))
    return text, "Explanation written by the LLM from the Python result. Rules were applied in Python."
