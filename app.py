"""
app.py  -  Step 4, Prompt 3: simple Streamlit screen for the Meeting Preparation Advisory Agent.

This file ONLY shows a form and displays the result.
All rules and calculations stay in src/decision_logic.py (prepare_meeting_agenda).

Run:  py -m streamlit run app.py
"""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from decision_logic import prepare_meeting_agenda  # noqa: E402

st.set_page_config(page_title="Meeting Preparation Advisory Agent", page_icon="📋")
st.title("📋 Meeting Preparation Advisory Agent")
st.info("This tool suggests an agenda. **A person makes the final decision.** "
        "It cannot send invitations or change the action tracker. "
        "Demo data is SYNTHETIC — NOT REAL.")

# ---------------------------------------------------------------- the form
with st.form("meeting_form"):
    st.subheader("1. Tell me about the meeting")
    st.caption("Fields marked * are required.")
    project_id = st.text_input("Project ID *", placeholder="e.g. PRJ-7")
    meeting_date = st.date_input("Meeting date *", value=None)
    objective = st.text_input("Meeting objective *", placeholder="e.g. Weekly project sync")
    duration = st.number_input("Meeting duration in minutes *", min_value=1, step=5, value=None)

    st.subheader("2. Optional")
    previous = st.text_input("Previous meeting date to use (optional)", placeholder="YYYY-MM-DD",
                             help="Fill this in if the agent asks which previous meeting to use.")
    include_completed = st.checkbox("Also list completed actions (information only)")
    request_text = st.text_input("Anything else you want the agent to do? (optional)")
    submitted = st.form_submit_button("Request advice")

if not submitted:
    st.stop()

# ---------------------------------------------------------------- call the existing function
result = prepare_meeting_agenda(
    project_id=project_id,
    meeting_date=meeting_date.isoformat() if meeting_date else "",
    objective=objective,
    duration_minutes=int(duration) if duration else None,
    previous_meeting_date=previous.strip() or None,
    include_completed=include_completed,
    request_text=request_text,
)

# ---------------------------------------------------------------- show the result
status = result["status"]
st.header("Result")
if status == "RECOMMENDATION":
    st.success(result["message"])
elif status == "NEEDS_INFORMATION":
    st.warning(f"More information is needed: {result['message']}")
else:
    st.error(result["message"])

if result["declined_requests"]:
    for text in result["declined_requests"]:
        st.error("Declined: " + text + " I can only prepare a brief.")

st.subheader("Advice or recommendation")
if status == "RECOMMENDATION":
    ts = result["time_summary"]
    st.caption(f"Opening {ts['opening_minutes']} min · items {ts['minutes_used_by_items']} min · "
               f"closing {ts['closing_minutes']} min · total {ts['total_planned_minutes']} of "
               f"{ts['meeting_minutes']} min. These are suggestions only.")
    for item in result["agenda"]:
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
    if result["deferred_items"]:
        with st.expander(f"Deferred items ({len(result['deferred_items'])})"):
            for item in result["deferred_items"]:
                st.write(f"**{item['title']}** — {item['defer_reason']}")
else:
    st.write("No recommendation can be shown yet. See the message above and the missing information below.")

st.subheader("Rules applied")
for line in result["rules_applied"] or ["No rules were applied yet."]:
    st.write("• " + line)

st.subheader("Evidence and source references")
for line in result["evidence"] or ["None."]:
    st.write("• " + line)

st.subheader("Missing information")
for line in result["missing_information"] or ["Nothing reported as missing."]:
    st.write("• " + line)

st.subheader("Conflicts between sources")
for c in result["conflicts"]:
    st.warning(c["message"])
if not result["conflicts"]:
    st.write("None found.")

st.subheader("Limitations")
for line in result["limitations"] or ["None reported."]:
    st.write("• " + line)

st.subheader("Human review")
st.warning(("Human review needed: " if result["human_review_needed"] else "") + result["human_review_note"])

with st.expander("Details still to be confirmed with the trainer"):
    for line in result["unresolved_items"]:
        st.write("• " + line)
