"""
agent_graph.py  -  the LangGraph workflow that connects the existing parts.

The graph only ORGANISES the steps. All rules and calculations stay in Python
(decision_logic.py). Tools come from langchain_tools.py. Evidence comes from
evidence_retrieval.py. The LLM (optional) only reads text and explains the result.

Steps (nodes):
  receive_request   read the new message, merge it with what this conversation remembers,
                    apply edit commands such as "Reduce the meeting to 20 minutes"
  validate_request  check required information (existing validate_inputs)
        missing/invalid -> ask_clarification
  retrieve_evidence find sources, grade relevance, at most two query rewrites
        nothing relevant -> no_evidence (with a clarifying question)
  lookup            call the lookup tools
        nothing found -> no_evidence
  decide            call the existing Python decision function
  prepare_result    pass the decision through; check its sources are backed by evidence
  explain           optional LLM explanation, next action, trace

Every node adds a line to the TRACE, so you can see exactly what happened (and which tools ran).
Conversation memory is in-memory only (lost when the app restarts).
"""

import uuid
from datetime import datetime
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

import edit_requests
import evidence_retrieval
import llm_layer
import save_result
from decision_logic import prepare_meeting_agenda, validate_inputs
from langchain_tools import TOOLS_BY_NAME

REQUEST_FIELDS = ["project_id", "meeting_date", "objective", "duration_minutes",
                  "previous_meeting_date", "include_completed", "request_text"]


class AgentState(TypedDict, total=False):
    incoming: dict           # what the user just sent (a new request, a follow-up answer or an edit)
    request: dict            # everything this conversation has so far (remembered per thread)
    messages: list           # simple message history of this conversation
    edits: list              # edits the user asked for, in order
    brief_status: str        # "Not saved" or "Saved as BRIEF-..."
    trace: list              # what each step did (this run)
    llm_notes: list          # messages about the LLM (e.g. free text not read)
    inputs: dict             # cleaned inputs from validate_inputs
    problems: list           # what is missing or invalid
    missing_fields: list     # which fields the user should provide
    evidence_info: dict      # retrieved evidence, relevance labels, assumptions
    lookup: dict             # results of the lookup tools
    decision: dict           # result of prepare_meeting_agenda
    result: dict             # the final, clear result


def _log(state, step, detail, **extra):
    """Return the trace with one more line added."""
    entry = {"step": step, "detail": detail, "time": datetime.now().strftime("%H:%M:%S"), **extra}
    return list(state.get("trace") or []) + [entry]


# ----------------------------------------------------------------------
# Nodes
# ----------------------------------------------------------------------
def make_receive_request(llm):
    def receive_request(state: AgentState) -> dict:
        """Read the new message. 'request' is what this conversation (thread) already holds;
        'incoming' is what the user just sent. Empty values never erase what is remembered.
        The merged request is ALWAYS validated again afterwards, so memory can never override a rule."""
        incoming = dict(state.get("incoming") or {})
        edit_text = incoming.pop("edit_text", None)
        request = dict(state.get("request") or {})
        request.update({k: v for k, v in incoming.items() if v not in (None, "")})
        notes, edits = [], list(state.get("edits") or [])
        messages = list(state.get("messages") or [])

        # Optional: the LLM organises free text into fields (fields typed by the user always win).
        text = request.get("user_text")
        if text and llm is not None:
            fields, error = llm_layer.parse_user_text(llm, text)
            for k, v in fields.items():
                if request.get(k) in (None, ""):
                    request[k] = v
            if error:
                notes.append(error)
        elif text:
            notes.append("Free text was not read because no LLM is configured. Please fill in the fields.")

        # Edit commands for the current draft. Python reads them first; the LLM only helps if Python cannot.
        changes = {}
        if edit_text:
            changes = edit_requests.parse_edit_text(edit_text)
            if not changes and llm is not None:
                changes, error = llm_layer.parse_edit(llm, edit_text)
                if error:
                    notes.append(error)
            if changes:
                request.update(changes)
                edits.append({"text": edit_text, "changes": changes})
            else:
                notes.append(f"I did not understand the edit '{edit_text}'. Examples: 'Reduce the meeting to 20 minutes', "
                             f"'Remove completed actions'.")
            messages.append({"role": "user", "content": f"Edit: {edit_text}"})
        elif incoming:
            shown = {k: v for k, v in incoming.items() if v not in (None, "") and k != "user_text"}
            messages.append({"role": "user", "content": f"Request/answer: {shown}" if shown else "Request sent"})

        trace = [{"step": "receive_request", "time": datetime.now().strftime("%H:%M:%S"),
                  "detail": ("Edit applied: " + str(changes)) if changes else
                            f"Received fields: {sorted(k for k, v in incoming.items() if v not in (None, ''))}"}]
        return {"request": request, "messages": messages, "edits": edits, "trace": trace, "llm_notes": notes,
                "brief_status": state.get("brief_status") or "Not saved"}
    return receive_request


def validate_request(state: AgentState) -> dict:
    """Check that the required information is present and valid (existing function)."""
    r = state["request"]
    clean, problems = validate_inputs(r.get("project_id"), r.get("meeting_date"),
                                      r.get("objective"), r.get("duration_minutes"),
                                      r.get("previous_meeting_date"))
    required = ["project_id", "meeting_date", "objective", "duration_minutes"]
    missing = [f for f in required if not clean.get(f)]
    return {"inputs": clean, "problems": problems, "missing_fields": missing,
            "trace": _log(state, "validate_request", f"{len(problems)} problem(s)" if problems else "All required information is valid")}


def route_after_validation(state: AgentState) -> str:
    return "ask_clarification" if state["problems"] else "retrieve_evidence"


def retrieve_evidence_node(state: AgentState) -> dict:
    """Find evidence in the project files and check how relevant it is (at most two rewrites)."""
    found = evidence_retrieval.retrieve_evidence(state["inputs"], state["request"])
    counts = {}
    for e in found["evidence"]:
        counts[e["relevance"]] = counts.get(e["relevance"], 0) + 1
    update = {"evidence_info": found,
              "trace": _log(state, "retrieve_evidence", found["message"], queries=found["queries_tried"],
                            relevance_counts=counts, assumptions=found["assumptions"])}
    if found["project_id"] != state["inputs"]["project_id"]:
        # A rewrite corrected the project; remember it, and say so (see assumptions).
        update["inputs"] = {**state["inputs"], "project_id": found["project_id"]}
        update["request"] = {**state["request"], "project_id": found["project_id"]}
    return update


def route_after_evidence(state: AgentState) -> str:
    return "lookup" if state["evidence_info"]["relevant_found"] else "no_evidence"


def ask_clarification(state: AgentState) -> dict:
    """Required information is missing or invalid - say exactly what is needed."""
    return {"result": {
        "outcome": "NEEDS_INFORMATION",
        "message": "I need more information before I can prepare an agenda.",
        "questions": list(state["problems"]),
        "missing_fields": list(state["missing_fields"]),
        "recommendation": None, "human_review_needed": True,
        "human_review_note": "Nothing has been prepared, approved, sent or changed."},
        "trace": _log(state, "ask_clarification", "Asked for: " + ", ".join(state["missing_fields"] or ["a valid value"]))}


def lookup(state: AgentState) -> dict:
    """Use the lookup tools to retrieve relevant information. Every tool call is recorded in the trace."""
    pid = state["inputs"]["project_id"]
    calls = [("get_pending_actions_tool", "actions"), ("get_project_updates_tool", "updates"),
             ("get_meeting_notes_tool", "notes")]
    found, trace = {}, state.get("trace")
    log = list(trace or [])
    for tool_name, key in calls:
        args = {"project_id": pid}
        found[key] = TOOLS_BY_NAME[tool_name].invoke(args)
        log.append({"step": "tool_call", "tool": tool_name, "args": args, "found": found[key]["found"],
                    "detail": found[key]["message"], "time": datetime.now().strftime("%H:%M:%S")})
    return {"lookup": found, "trace": log}


def route_after_lookup(state: AgentState) -> str:
    found = state["lookup"]
    return "decide" if any(found[k]["found"] for k in found) else "no_evidence"


def no_evidence(state: AgentState) -> dict:
    """Nothing relevant was found - explain clearly, make no recommendation, and ask the user to clarify."""
    pid = state["inputs"]["project_id"]
    info = state.get("evidence_info") or {}
    details = ({k: v["message"] for k, v in state["lookup"].items()} if state.get("lookup")
               else {"evidence": info.get("message", "")})
    question = info.get("clarifying_question")
    return {"result": {
        "outcome": "NOT_ENOUGH_EVIDENCE",
        "message": f"There is not enough evidence to make a recommendation: no relevant open actions, updates "
                   f"or meeting notes were found for project {pid}.",
        "details": details,
        "questions": [question] if question else [],
        "missing_fields": ["project_id"] if question else [],
        "recommendation": None, "human_review_needed": True,
        "human_review_note": "Please check the project ID and the source files."},
        "trace": _log(state, "no_evidence", "No recommendation made: not enough relevant evidence")}


def decide(state: AgentState) -> dict:
    """Call the existing Python decision function (rules stay in Python)."""
    r = state["request"]
    decision = prepare_meeting_agenda(
        project_id=r.get("project_id"), meeting_date=r.get("meeting_date"),
        objective=r.get("objective"), duration_minutes=r.get("duration_minutes"),
        previous_meeting_date=r.get("previous_meeting_date"),
        include_completed=bool(r.get("include_completed")),
        request_text=r.get("request_text"))
    return {"decision": decision,
            "trace": _log(state, "decide", f"prepare_meeting_agenda -> {decision['status']}: {decision['message']}")}


def prepare_result(state: AgentState) -> dict:
    """Prepare a clear result. The decision function's result is passed through unchanged."""
    d = state["decision"]
    # Evidence check: every source the decision cites must be backed by retrieved, relevant-enough evidence.
    unsupported = evidence_retrieval.unsupported_sources(d, state["evidence_info"]["evidence"])
    if unsupported and d["status"] == "RECOMMENDATION":
        return {"result": {
            "outcome": "NOT_ENOUGH_EVIDENCE",
            "message": "No recommendation is shown because some cited sources could not be backed by "
                       "retrieved evidence: " + ", ".join(unsupported),
            "recommendation": None, "decision": d, "questions": [], "missing_fields": [],
            "human_review_needed": True, "human_review_note": d["human_review_note"]},
            "trace": _log(state, "prepare_result", "Withheld: unsupported sources " + ", ".join(unsupported))}
    outcome = {"RECOMMENDATION": "RECOMMENDATION",
               "NEEDS_INFORMATION": "NEEDS_INFORMATION",
               "CANNOT_RECOMMEND": "NOT_ENOUGH_EVIDENCE"}[d["status"]]
    return {"result": {"outcome": outcome, "message": d["message"],
                       "recommendation": d if d["status"] == "RECOMMENDATION" else None,
                       "decision": d,
                       "questions": d["missing_information"] if d["status"] == "NEEDS_INFORMATION" else [],
                       "missing_fields": (["previous_meeting_date"] if d["status"] == "NEEDS_INFORMATION" else []),
                       "human_review_needed": d["human_review_needed"],
                       "human_review_note": d["human_review_note"]},
            "trace": _log(state, "prepare_result", f"Result prepared: {outcome}")}


def next_action(result):
    """A plain-language next step for the person."""
    outcome = result["outcome"]
    if outcome == "RECOMMENDATION":
        return ("Review the proposed agenda, decide what to do about any flagged conflicts, edit it if you want "
                "(for example 'Reduce the meeting to 20 minutes'), then save the brief. A person must approve the agenda.")
    if outcome == "NEEDS_INFORMATION":
        return "Provide the missing information listed above, then send your answer."
    if result.get("questions"):
        return "Confirm the project ID (see the question above) and send your answer."
    return "Check the project ID, meeting date and source files, then try again."


def make_explain(llm, llm_status):
    def explain(state: AgentState) -> dict:
        """Last step: next action, alternatives, trace, and (if an LLM is configured) an explanation.
        The LLM cannot change anything in the result."""
        result = dict(state["result"])
        result["llm_status"] = llm_status
        result["llm_notes"] = list(state.get("llm_notes") or [])
        info = state.get("evidence_info") or {}
        result["retrieved_evidence"] = info.get("evidence", [])
        result["assumptions"] = info.get("assumptions", [])
        result["unreadable_documents"] = info.get("unreadable_documents", [])
        result["queries_tried"] = info.get("queries_tried", [])
        result["edits"] = list(state.get("edits") or [])
        result["brief_status"] = state.get("brief_status") or "Not saved"
        result["next_action"] = next_action(result)
        d = result.get("decision") or {}
        result["alternatives"] = [{"title": i["title"], "why_deferred": i["defer_reason"]}
                                  for i in d.get("deferred_items", [])] if result["outcome"] == "RECOMMENDATION" else []
        result["explanation"] = None
        if llm is not None:
            facts = {k: v for k, v in result.items() if k not in ("llm_status", "explanation", "retrieved_evidence")}
            text, note = llm_layer.explain_result(llm, facts)
            result["explanation"], result["llm_status"] = text, note
            if result.get("questions"):
                result["followup_question"] = llm_layer.phrase_followup(llm, result["questions"])
        trace = _log(state, "explain", "Explanation written by the LLM" if result["explanation"] else "No LLM explanation")
        result["trace"] = trace
        messages = list(state.get("messages") or []) + [{"role": "agent", "content": result["message"]}]
        return {"result": result, "trace": trace, "messages": messages}
    return explain


# ----------------------------------------------------------------------
# Build the graph
# ----------------------------------------------------------------------
_AUTO = object()


def build_graph(llm=_AUTO):
    """llm: leave out to read the configuration from the environment, or pass None to run without an LLM."""
    llm_status = "LLM not used."
    if llm is _AUTO:
        llm, llm_status = llm_layer.get_llm()
    elif llm is not None:
        llm_status = "LLM provided by the caller."
    g = StateGraph(AgentState)
    for name, fn in [("receive_request", make_receive_request(llm)), ("validate_request", validate_request),
                     ("ask_clarification", ask_clarification), ("retrieve_evidence", retrieve_evidence_node),
                     ("lookup", lookup), ("no_evidence", no_evidence), ("decide", decide),
                     ("prepare_result", prepare_result), ("explain", make_explain(llm, llm_status))]:
        g.add_node(name, fn)
    g.add_edge(START, "receive_request")
    g.add_edge("receive_request", "validate_request")
    g.add_conditional_edges("validate_request", route_after_validation,
                            {"ask_clarification": "ask_clarification", "retrieve_evidence": "retrieve_evidence"})
    g.add_conditional_edges("retrieve_evidence", route_after_evidence,
                            {"lookup": "lookup", "no_evidence": "no_evidence"})
    g.add_conditional_edges("lookup", route_after_lookup,
                            {"decide": "decide", "no_evidence": "no_evidence"})
    g.add_edge("decide", "prepare_result")
    for end_node in ("ask_clarification", "no_evidence", "prepare_result"):
        g.add_edge(end_node, "explain")
    g.add_edge("explain", END)
    # In-memory checkpointer: remembers each conversation (thread) while the app is running.
    # It is LOST when the app restarts. No database or file is used.
    return g.compile(checkpointer=InMemorySaver())


def new_thread_id():
    """A fresh ID for a new conversation. Different IDs never share information."""
    return uuid.uuid4().hex


def _config(thread_id):
    return {"configurable": {"thread_id": thread_id}}


def ask(graph, thread_id, incoming):
    """Send a new request, a follow-up answer or an edit ({'edit_text': '...'}) to ONE conversation."""
    return graph.invoke({"incoming": incoming}, config=_config(thread_id))["result"]


def save_current_brief(graph, thread_id, save_dir=None):
    """
    Save the current recommendation of this conversation. This is called by the APPLICATION when the
    person presses 'Save brief' - it is NOT an LLM tool. Saving does not approve anything.
    """
    state = graph.get_state(_config(thread_id)).values
    result = state.get("result") or {}
    if result.get("outcome") != "RECOMMENDATION":
        return {"saved": False, "message": "There is no recommendation to save yet."}
    d = result["decision"]
    keep = ("order", "title", "minutes", "reason", "owners", "action_ids", "priority", "due_date",
            "conflict", "notes", "sources")
    recommendation = {
        "status_note": "Proposal only - a person must review and approve.",
        "agenda": [{k: item[k] for k in keep} for item in d["agenda"]],
        "deferred_items": [{"title": i["title"], "reason": i["defer_reason"]} for i in d["deferred_items"]],
        "conflicts": [c["message"] for c in d["conflicts"]],
        "time_summary": d["time_summary"]}
    inputs = {k: v for k, v in d["inputs"].items() if v not in (None, "")}
    saved = save_result.save_meeting_brief(
        inputs, recommendation,
        evidence=[e["label"] for e in result["retrieved_evidence"] if e["relevance"] == "Relevant"],
        missing_information=d["missing_information"], limitations=d["limitations"], save_dir=save_dir)
    if saved["saved"]:
        graph.update_state(_config(thread_id), {"brief_status": f"Saved as {saved['brief_id']}"})
    return saved


if __name__ == "__main__":
    graph = build_graph()
    t1 = new_thread_id()
    print("1) only a project ID ->", ask(graph, t1, {"project_id": "PRJ-7"})["missing_fields"])
    r = ask(graph, t1, {"meeting_date": "2026-10-23", "objective": "Weekly sync", "duration_minutes": 60})
    print("2) rest of the details ->", r["outcome"], "-", r["message"][:60])
    r = ask(graph, t1, {"previous_meeting_date": "2026-10-08"})
    print("3) chose the notes ->", r["outcome"], "-", r["message"])
    r = ask(graph, t1, {"edit_text": "Reduce the meeting to 20 minutes"})
    print("4) edit ->", r["outcome"], "-", r["message"], "| edits:", r["edits"][-1]["changes"])
    print("   next action:", r["next_action"])
    print("   trace:", [t["step"] for t in r["trace"]])
