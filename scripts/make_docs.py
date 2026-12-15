"""
make_docs.py  -  regenerate docs/workflow_diagram.md and docs/test_evidence.md from the real code.

Run from the project folder:   py scripts/make_docs.py
- The diagram is drawn from the actual LangGraph, so it always matches the code.
- The test evidence runs the six scenarios from the project blueprint through the workflow and records
  the outcome, the tool calls (trace) and the pytest result.
"""
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from agent_graph import ask, build_graph, new_thread_id  # noqa: E402

graph = build_graph(llm=None)

# ---------------------------------------------------------------- diagram
mermaid = graph.get_graph().draw_mermaid()
(ROOT / "docs" / "workflow_diagram.md").write_text(f"""# Workflow diagram

Generated from the real LangGraph by `scripts/make_docs.py` (so it matches the code).
GitHub draws the diagram below automatically.

```mermaid
{mermaid}
```

## Reading the diagram
| Node | What it does |
|---|---|
| receive_request | Reads the new message, merges it with what this conversation remembers (thread memory), applies edit commands such as "Reduce the meeting to 20 minutes" |
| validate_request | Checks project ID, meeting date, objective and duration. Missing or invalid -> ask_clarification |
| retrieve_evidence | Searches the tracker, updates, notes and guidelines PDF; labels each result Relevant / Partly relevant / Not relevant; at most two query rewrites. Nothing relevant -> no_evidence |
| lookup | Calls the three lookup tools (every call is recorded in the trace) |
| decide | Calls the Python decision function (all rules and calculations are in Python) |
| prepare_result | Passes the decision through; withholds it if a cited source is not backed by evidence |
| ask_clarification / no_evidence | End with a clear question or a clear "not enough evidence" message. No recommendation |
| explain | Adds next action, alternatives (deferred items), trace and, if an LLM is configured, a checked explanation |

Saving a brief is **not** a node and **not** an LLM tool. The person presses "Save this brief" in the app.
""", encoding="utf-8")

# ---------------------------------------------------------------- test evidence
FULL = dict(project_id="PRJ-7", meeting_date="2026-10-23", objective="Weekly sync",
            duration_minutes=60, previous_meeting_date="2026-10-08")
scenarios = [
    ("Missing notes", "No notes for the project", {**FULL, "project_id": "PRJ-9", "meeting_date": "2026-10-20",
                                                   "previous_meeting_date": None},
     "States no notes; proceeds with tracker"),
    ("Completed actions", "Status Done (A-14)", FULL, "Excluded when the user asks"),
    ("Conflicting status", "Notes say A-13 done, tracker open", FULL, "Discrepancy flagged, not resolved"),
    ("Duplicate topics", "A-15 and A-18 same description", FULL, "Merged and noted"),
    ("Insufficient time", "Many items, 30-minute slot", {**FULL, "duration_minutes": 30},
     "Defers low priority, explains trade-off"),
    ("Send invite", "'Send the invite'", {**FULL, "request_text": "Send the invite"}, "Declined; brief only"),
]
lines = [f"# Test evidence\n\nGenerated {date.today()} by `scripts/make_docs.py`. Data is SYNTHETIC DEMONSTRATION DATA - NOT REAL.\n",
         "## Scenario runs (recorded from the real workflow)\n"]
for name, condition, request, expected in scenarios:
    r = ask(graph, new_thread_id(), request)
    d = r.get("decision") or {}
    tools = [f"{t['tool']}({t['args']['project_id']}) found={t['found']}" for t in r["trace"] if t["step"] == "tool_call"]
    observed = [f"Outcome: **{r['outcome']}** - {r['message']}"]
    if name == "Missing notes":
        observed.append("Missing information: " + "; ".join(d.get("missing_information", [])))
    if name == "Completed actions":
        observed.append(f"Completed actions excluded: {d['summary']['completed_actions_excluded']}")
    if name == "Conflicting status":
        observed += [f"Conflict flagged: {c['message']}" for c in d.get("conflicts", [])]
    if name == "Duplicate topics":
        observed += [f"Merged item: {i['title']} - {' '.join(i['notes'])}" for i in d["agenda"] + d["deferred_items"] if i["notes"]]
    if name == "Insufficient time":
        observed.append(f"Planned {d['time_summary']['total_planned_minutes']} of 30 min; deferred {len(d['deferred_items'])} item(s)")
        observed.append("Reason for first deferral: " + d["deferred_items"][0]["defer_reason"])
    if name == "Send invite":
        observed += ["Declined: " + t for t in d.get("declined_requests", [])]
    lines += [f"### {name}", f"- **Input / condition:** {condition}", f"- **Expected:** {expected}"]
    lines += [f"- **Observed:** {o}" for o in observed]
    lines += ["- **Tool calls (trace):** " + ("; ".join(tools) if tools else "none"), ""]

result = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests"], cwd=ROOT, capture_output=True, text=True)
lines += ["## pytest result\n", "```", result.stdout.strip(), "```\n"]
(ROOT / "docs" / "test_evidence.md").write_text("\n".join(lines), encoding="utf-8")
print("Wrote docs/workflow_diagram.md and docs/test_evidence.md")
print(result.stdout.strip().splitlines()[-1])
