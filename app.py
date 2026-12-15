"""
app.py  -  Streamlit screen for the Meeting Preparation Advisory Agent.

Step 5, Prompt 6: the screen now talks to the LangGraph workflow (src/agent_graph.py).
This file only shows forms and displays what the workflow returns.
All validation, rules, evidence checks and human-review boundaries stay in the workflow.

Run:  py -m streamlit run app.py
"""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from agent_graph import ask, build_graph, new_thread_id, save_current_brief  # noqa: E402

st.set_page_config(page_title="Meeting Preparation Advisory Agent", page_icon="📋")


@st.cache_resource
def get_graph():
    """Build the workflow once. Its in-memory conversation store lives inside it."""
    return build_graph()


def start_new_request():
    st.session_state.thread_id = new_thread_id()      # a new thread = a new, separate conversation
    st.session_state.result = None
    st.session_state.save_message = None


if "thread_id" not in st.session_state:
    start_new_request()

st.title("📋 Meeting Preparation Advisory Agent")
st.info("This tool suggests an agenda. **A person makes the final decision.** "
        "It cannot send invitations or change the action tracker. "
        "Demo data is SYNTHETIC — NOT REAL.")

graph = get_graph()


def run(incoming):
    try:
        st.session_state.result = ask(graph, st.session_state.thread_id, incoming)
    except Exception as err:   # show a clear message instead of a crash
        st.session_state.result = None
        st.error(f"The workflow could not run ({type(err).__name__}: {err}). Please check the configuration.")


# ---------------------------------------------------------------- new request form
with st.form("meeting_form"):
    st.subheader("1. Tell me about the meeting")
    st.caption("Fields marked * are required.")
    project_id = st.text_input("Project ID *", placeholder="e.g. PRJ-7")
    meeting_date = st.date_input("Meeting date *", value=None)
    objective = st.text_input("Meeting objective *", placeholder="e.g. Weekly project sync")
    duration = st.number_input("Meeting duration in minutes *", min_value=1, step=5, value=None)

    st.subheader("2. Optional")
    previous = st.text_input("Previous meeting date to use (optional)", placeholder="YYYY-MM-DD")
    include_completed = st.checkbox("Also list completed actions (information only)")
    request_text = st.text_input("Anything else you want the agent to do? (optional)")
    user_text = st.text_area("Or describe your request in your own words (optional)",
                             help="Read only when an approved LLM is configured. Fields above always take priority.")
    submitted = st.form_submit_button("Request advice")

col1, col2 = st.columns([3, 1])
col2.button("Start a new request", on_click=start_new_request,
            help="Forgets this conversation and starts a fresh one.")

if submitted:
    run({"project_id": project_id,
         "meeting_date": meeting_date.isoformat() if meeting_date else "",
         "objective": objective, "duration_minutes": int(duration) if duration else None,
         "previous_meeting_date": previous.strip(), "include_completed": include_completed,
         "request_text": request_text, "user_text": user_text})

result = st.session_state.get("result")
if not result:
    st.stop()

outcome = result["outcome"]
decision = result.get("decision") or {}

# ---------------------------------------------------------------- LLM / configuration message
if result.get("llm_status"):
    if "configured" in result["llm_status"].lower() and "No approved" not in result["llm_status"]:
        st.caption(result["llm_status"])
    else:
        st.info(result["llm_status"])
for note in result.get("llm_notes", []):
    st.warning(note)

st.header("Result")
if outcome == "RECOMMENDATION":
    st.success(result["message"])
elif outcome == "NEEDS_INFORMATION":
    st.warning(f"More information is needed: {result['message']}")
else:
    st.error(result["message"])

# ---------------------------------------------------------------- clarification / follow-up
if result.get("missing_fields"):
    st.subheader("Clarification needed")
    if result.get("followup_question"):
        st.write(result["followup_question"])
    for q in result["questions"]:
        st.write("• " + q)
    st.caption("Your answer continues this same request. Press 'Start a new request' to begin a different one.")
    with st.form("followup_form"):
        answers = {}
        for field in result["missing_fields"]:
            if field == "project_id":
                answers[field] = st.text_input("Project ID *")
            elif field == "meeting_date":
                d = st.date_input("Meeting date *", value=None, key="fu_date")
                answers[field] = d.isoformat() if d else ""
            elif field == "objective":
                answers[field] = st.text_input("Meeting objective *", key="fu_obj")
            elif field == "duration_minutes":
                n = st.number_input("Meeting duration in minutes *", min_value=1, step=5, value=None, key="fu_dur")
                answers[field] = int(n) if n else None
            elif field == "previous_meeting_date":
                answers[field] = st.text_input("Previous meeting date to use (YYYY-MM-DD) *", key="fu_prev")
        if st.form_submit_button("Send answer"):
            run(answers)
            st.rerun()

for text in decision.get("declined_requests", []):
    st.error("Declined: " + text + " I can only prepare a brief.")

# ---------------------------------------------------------------- recommendation
st.subheader("Advice or recommendation")
if outcome == "RECOMMENDATION":
    ts = decision["time_summary"]
    st.caption(f"Opening {ts['opening_minutes']} min · items {ts['minutes_used_by_items']} min · "
               f"closing {ts['closing_minutes']} min · total {ts['total_planned_minutes']} of "
               f"{ts['meeting_minutes']} min. These are suggestions only.")
    for item in decision["agenda"]:
        st.markdown(f"**{item['order']}. {item['title']}** — {item['minutes']} min")
        details = [item["reason"]]
        if item["owners"]:
            details.append("Proposed discussion owner(s) (from tracker): " + ", ".join(item["owners"]))
        if item["priority"]:
            details.append(f"Priority: {item['priority']}")
        details += item["notes"]
        st.write("\n\n".join(details))
        if item["conflict"]:
            st.warning("Conflict: " + item["conflict"])
    if decision["deferred_items"]:
        with st.expander(f"Deferred items ({len(decision['deferred_items'])})"):
            for item in decision["deferred_items"]:
                st.write(f"**{item['title']}** — {item['defer_reason']}")
    summary = decision.get("summary", {})
    if summary.get("completed_actions"):
        st.subheader("Completed actions (information only, not on the agenda)")
        for line in summary["completed_actions"]:
            st.write("• " + line)
    elif summary.get("completed_actions_excluded"):
        st.caption(f"{summary['completed_actions_excluded']} completed action(s) were left out. "
                   f"Tick 'Also list completed actions' to see them.")
    if result.get("explanation"):
        st.subheader("Explanation (written by the LLM from the result above)")
        st.write(result["explanation"])

    # Edit the draft in plain words. The rules are re-applied; nothing is approved.
    st.subheader("Edit this draft")
    with st.form("edit_form"):
        edit_text = st.text_input("Change the draft", placeholder="e.g. Reduce the meeting to 20 minutes")
        st.caption("Examples: 'Reduce the meeting to 20 minutes' · 'Remove completed actions' · "
                   "'Use the notes from 2026-09-24' · 'Change the objective to Budget review'")
        if st.form_submit_button("Apply edit") and edit_text.strip():
            run({"edit_text": edit_text})
            st.rerun()
    for e in result.get("edits", []):
        st.caption(f"Edit applied: “{e['text']}” → {e['changes']}")

    # Saving is done by the app when YOU press the button. It does not approve or send anything.
    st.subheader("Save the brief")
    st.write(f"Brief status: **{result.get('brief_status', 'Not saved')}**")
    if st.button("Save this brief"):
        saved = save_current_brief(graph, st.session_state.thread_id)
        st.session_state.save_message = (saved["message"] + (f" File: {saved['path']}" if saved.get("path") else ""))
        st.session_state.result = {**result, "brief_status": f"Saved as {saved['brief_id']}" if saved.get("brief_id") and saved["saved"] else result.get("brief_status")}
        st.rerun()
    if st.session_state.get("save_message"):
        st.info(st.session_state.save_message)
else:
    st.write("No recommendation is shown. See the message above.")

st.subheader("Rules applied")
for line in decision.get("rules_applied") or ["No rules were applied yet."]:
    st.write("• " + line)

# ---------------------------------------------------------------- evidence
st.subheader("Evidence and source references")
evidence = result.get("retrieved_evidence") or []
if evidence:
    st.caption("Only evidence labelled Relevant supports the recommendation.")
    st.dataframe([{"Relevance": e["relevance"], "Source": e["source"], "Where": e["locator"],
                   "Why": e["reason"], "Excerpt": e["excerpt"]} for e in evidence], width="stretch")
else:
    st.write("No evidence was retrieved.")
for q in result.get("queries_tried", []):
    st.caption(f"Search used: {q}")
for doc in result.get("unreadable_documents", []):
    st.warning("Could not read: " + doc)

st.subheader("Assumptions")
for line in result.get("assumptions") or ["None."]:
    st.write("• " + line)

st.subheader("Missing information")
missing = decision.get("missing_information") or (result["questions"] if outcome == "NEEDS_INFORMATION" else [])
for line in missing or ["Nothing reported as missing."]:
    st.write("• " + line)
for c in decision.get("conflicts", []):
    st.warning(c["message"])

st.subheader("Limitations")
for line in decision.get("limitations") or ["None reported."]:
    st.write("• " + line)
st.caption("Conversation memory is kept only while the app is running. It is lost when the app restarts.")

st.subheader("Next action")
st.write(result.get("next_action", ""))

st.subheader("Human review")
st.warning(("Human review needed: " if result["human_review_needed"] else "") + result["human_review_note"])

with st.expander("Trace: what the workflow did, step by step (including tool calls)"):
    for t in result.get("trace", []):
        line = f"`{t['time']}` **{t['step']}**"
        if t.get("tool"):
            line += f" — `{t['tool']}({t['args']})` → found: {t['found']}"
        st.markdown(line + " — " + str(t["detail"]))

with st.expander("Details still to be confirmed with the trainer"):
    for line in decision.get("unresolved_items", []):
        st.write("• " + line)
