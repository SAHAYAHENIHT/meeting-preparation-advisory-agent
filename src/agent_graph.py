"""
agent_graph.py  -  Step 5: the LangGraph workflow that connects the existing parts.

Step 5, Prompt 2 (this version): no LLM, no memory.

The graph only ORGANISES the steps. All rules and calculations stay in
decision_logic.py (plain Python). The lookup tools come from langchain_tools.py.

Steps (nodes):
  receive_request -> validate_request -> [route]
        missing/invalid  -> ask_clarification -> END
        ok               -> lookup -> [route]
              nothing found at all -> no_evidence -> END
              something found      -> decide -> prepare_result -> END
"""

import uuid
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

import evidence_retrieval
import llm_layer
from decision_logic import prepare_meeting_agenda, validate_inputs
from langchain_tools import TOOLS_BY_NAME

REQUEST_FIELDS = ["project_id", "meeting_date", "objective", "duration_minutes",
                  "previous_meeting_date", "include_completed", "request_text"]


class AgentState(TypedDict, total=False):
    incoming: dict           # what the user just sent (a new request or a follow-up answer)
    request: dict            # everything this conversation has so far (remembered per thread)
    llm_notes: list          # messages about the LLM (e.g. free text not read)
    inputs: dict             # cleaned inputs from validate_inputs
    problems: list           # what is missing or invalid
    missing_fields: list     # which fields the user should provide
    evidence_info: dict      # retrieved evidence, relevance labels, assumptions
    lookup: dict             # results of the lookup tools
    decision: dict           # result of prepare_meeting_agenda
    result: dict             # the final, clear result


# ----------------------------------------------------------------------
# Nodes
# ----------------------------------------------------------------------
def make_receive_request(llm):
    def receive_request(state: AgentState) -> dict:
        """Step 1: receive the user's request. If the LLM is ready and the user typed free text,
        the LLM only organises it into fields; fields the user filled in directly always win."""
        # Step 5 / Prompt 4: memory. 'request' is what this conversation (thread) already holds;
        # 'incoming' is what the user just sent. Empty values never erase what is remembered.
        # The merged request is ALWAYS validated again afterwards.
        request = dict(state.get("request") or {})
        request.update({k: v for k, v in (state.get("incoming") or {}).items() if v not in (None, "")})
        update = {}
        text = request.get("user_text")
        if text and llm is not None:
            fields, error = llm_layer.parse_user_text(llm, text)
            for k, v in fields.items():
                if request.get(k) in (None, ""):
                    request[k] = v
            if error:
                update["llm_notes"] = [error]
        elif text:
            update["llm_notes"] = ["Free text was not read because no LLM is configured. Please fill in the fields."]
        return {"request": request, **update}
    return receive_request


def validate_request(state: AgentState) -> dict:
    """Step 2: check that the required information is present and valid (existing function)."""
    r = state["request"]
    clean, problems = validate_inputs(r.get("project_id"), r.get("meeting_date"),
                                      r.get("objective"), r.get("duration_minutes"),
                                      r.get("previous_meeting_date"))
    required = ["project_id", "meeting_date", "objective", "duration_minutes"]
    missing = [f for f in required if not clean.get(f)]
    return {"inputs": clean, "problems": problems, "missing_fields": missing}


def route_after_validation(state: AgentState) -> str:
    return "ask_clarification" if state["problems"] else "retrieve_evidence"


def retrieve_evidence_node(state: AgentState) -> dict:
    """Step 5 / Prompt 5: find evidence in the project files and check how relevant it is."""
    found = evidence_retrieval.retrieve_evidence(state["inputs"], state["request"])
    update = {"evidence_info": found}
    if found["project_id"] != state["inputs"]["project_id"]:
        # The one allowed query rewrite corrected the project ID format; remember it, and say so.
        update["inputs"] = {**state["inputs"], "project_id": found["project_id"]}
        update["request"] = {**state["request"], "project_id": found["project_id"]}
    return update


def route_after_evidence(state: AgentState) -> str:
    return "lookup" if state["evidence_info"]["relevant_found"] else "no_evidence"


def ask_clarification(state: AgentState) -> dict:
    """Route A: required information is missing or invalid - say exactly what is needed."""
    return {"result": {
        "outcome": "NEEDS_INFORMATION",
        "message": "I need more information before I can prepare an agenda.",
        "questions": list(state["problems"]),
        "missing_fields": list(state["missing_fields"]),
        "recommendation": None, "human_review_needed": True,
        "human_review_note": "Nothing has been prepared, approved, sent or changed."}}


def lookup(state: AgentState) -> dict:
    """Step 3: use the existing lookup tools to retrieve relevant information."""
    pid = state["inputs"]["project_id"]
    found = {
        "actions": TOOLS_BY_NAME["get_pending_actions_tool"].invoke({"project_id": pid}),
        "updates": TOOLS_BY_NAME["get_project_updates_tool"].invoke({"project_id": pid}),
        "notes": TOOLS_BY_NAME["get_meeting_notes_tool"].invoke({"project_id": pid}),
    }
    return {"lookup": found}


def route_after_lookup(state: AgentState) -> str:
    found = state["lookup"]
    return "decide" if any(found[k]["found"] for k in found) else "no_evidence"


def no_evidence(state: AgentState) -> dict:
    """Route B: nothing was found for this project - explain clearly, make no recommendation."""
    pid = state["inputs"]["project_id"]
    details = ({k: v["message"] for k, v in state["lookup"].items()} if state.get("lookup")
               else {"evidence": state["evidence_info"]["message"]})
    return {"result": {
        "outcome": "NOT_ENOUGH_EVIDENCE",
        "message": f"There is not enough evidence to make a recommendation: no relevant open actions, updates "
                   f"or meeting notes were found for project {pid}.",
        "details": details,
        "recommendation": None, "human_review_needed": True,
        "human_review_note": "Please check the project ID and the source files."}}


def decide(state: AgentState) -> dict:
    """Step 4: call the existing Python decision function (rules stay in Python)."""
    r = state["request"]
    decision = prepare_meeting_agenda(
        project_id=r.get("project_id"), meeting_date=r.get("meeting_date"),
        objective=r.get("objective"), duration_minutes=r.get("duration_minutes"),
        previous_meeting_date=r.get("previous_meeting_date"),
        include_completed=bool(r.get("include_completed")),
        request_text=r.get("request_text"))
    return {"decision": decision}


def prepare_result(state: AgentState) -> dict:
    """Step 5: prepare a clear result. The decision function's result is passed through unchanged."""
    d = state["decision"]
    # Evidence check: every source the decision cites must be backed by retrieved, relevant-enough evidence.
    unsupported = evidence_retrieval.unsupported_sources(d, state["evidence_info"]["evidence"])
    if unsupported and d["status"] == "RECOMMENDATION":
        return {"result": {
            "outcome": "NOT_ENOUGH_EVIDENCE",
            "message": "No recommendation is shown because some cited sources could not be backed by "
                       "retrieved evidence: " + ", ".join(unsupported),
            "recommendation": None, "decision": d, "questions": [], "missing_fields": [],
            "human_review_needed": True, "human_review_note": d["human_review_note"]}}
    outcome = {"RECOMMENDATION": "RECOMMENDATION",
               "NEEDS_INFORMATION": "NEEDS_INFORMATION",
               "CANNOT_RECOMMEND": "NOT_ENOUGH_EVIDENCE"}[d["status"]]
    return {"result": {"outcome": outcome, "message": d["message"],
                       "recommendation": d if d["status"] == "RECOMMENDATION" else None,
                       "decision": d,
                       "questions": d["missing_information"] if d["status"] == "NEEDS_INFORMATION" else [],
                       "missing_fields": (["previous_meeting_date"] if d["status"] == "NEEDS_INFORMATION" else []),
                       "human_review_needed": d["human_review_needed"],
                       "human_review_note": d["human_review_note"]}}


def make_explain(llm, llm_status):
    def explain(state: AgentState) -> dict:
        """Last step: the LLM (if configured) explains the result. It cannot change it."""
        result = dict(state["result"])
        result["llm_status"] = llm_status
        result["llm_notes"] = list(state.get("llm_notes") or [])
        info = state.get("evidence_info") or {}
        result["retrieved_evidence"] = info.get("evidence", [])
        result["assumptions"] = info.get("assumptions", [])
        result["unreadable_documents"] = info.get("unreadable_documents", [])
        result["queries_tried"] = info.get("queries_tried", [])
        result["explanation"] = None
        if llm is not None:
            facts = {k: v for k, v in result.items() if k not in ("llm_status", "explanation")}
            text, note = llm_layer.explain_result(llm, facts)
            result["explanation"], result["llm_status"] = text, note
            if result.get("questions"):
                result["followup_question"] = llm_layer.phrase_followup(llm, result["questions"])
        return {"result": result}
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
                     ("ask_clarification", ask_clarification), ("lookup", lookup),
                     ("retrieve_evidence", retrieve_evidence_node),
                     ("no_evidence", no_evidence), ("decide", decide),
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


def ask(graph, thread_id, incoming):
    """Send a new request or a follow-up answer to ONE conversation and return the result."""
    config = {"configurable": {"thread_id": thread_id}}
    return graph.invoke({"incoming": incoming}, config=config)["result"]


if __name__ == "__main__":
    graph = build_graph()
    t1 = new_thread_id()
    print("Conversation 1, first message (only a project ID):")
    r = ask(graph, t1, {"project_id": "PRJ-7"})
    print("  ", r["outcome"], r["missing_fields"])
    print("Conversation 1, follow-up answer (the rest of the details):")
    r = ask(graph, t1, {"meeting_date": "2026-10-23", "objective": "Weekly sync", "duration_minutes": 60})
    print("  ", r["outcome"], "-", r["message"])
    print("Conversation 1, follow-up answer (which previous meeting):")
    r = ask(graph, t1, {"previous_meeting_date": "2026-10-08"})
    print("  ", r["outcome"], "-", r["message"])
    print("Conversation 2 (new thread) starts empty:")
    r = ask(graph, new_thread_id(), {"objective": "Other meeting"})
    print("  ", r["outcome"], r["missing_fields"])
