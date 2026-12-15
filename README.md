# Meeting Preparation Advisory Agent

An advisory (decision-support) tool that helps a project coordinator prepare for a meeting. It reads the action tracker, project updates and previous meeting notes, then **suggests a prioritised agenda that fits the meeting time**, with a source reference for every item.

> **The human makes the final decision.** Every agenda item is a proposal. The agent never sends invitations, edits the tracker, invents attendees, decisions or owners, or approves anything.

> **All data in this repository is SYNTHETIC DEMONSTRATION DATA — NOT REAL.** The guidelines PDF is a fictional document, not an approved policy.

## What it does
- Retrieves pending actions, project updates and previous meeting notes for one project.
- Orders agenda items with explicit rules: **blockers → overdue actions → upcoming decisions → other open actions → progress updates**.
- Merges duplicate actions (same description).
- Fits the agenda into the meeting duration and defers lower-priority items, explaining why.
- Flags conflicts between meeting notes and the tracker. It never silently picks a status.
- Asks for missing details instead of guessing.
- Optionally saves a brief locally (JSON + Markdown) without overwriting earlier ones.

## Project structure
```
meeting-preparation-advisory-agent/
├── app.py                      # Streamlit user interface
├── requirements.txt
├── src/
│   ├── lookup_tools.py         # read-only lookup functions (actions, updates, notes)
│   ├── langchain_tools.py      # 7 LangChain tools: 3 lookups, evidence, conflicts, agenda priority, agenda time
│   ├── edit_requests.py        # understands edits like "Reduce the meeting to 20 minutes"
│   ├── decision_logic.py       # rules and main function: prepare_meeting_agenda()
│   ├── evidence_retrieval.py   # finds and grades evidence (CSV, notes, PDF)
│   ├── llm_layer.py            # optional LLM helper (configured by environment variable)
│   ├── agent_graph.py          # LangGraph workflow + conversation memory
│   └── save_result.py          # save_meeting_brief(): used by the app's Save button, never by the LLM
├── KnowledgeSource/            # synthetic demo data (read-only)
│   ├── action_tracker.csv
│   ├── project_updates.csv
│   ├── meeting_notes/*.txt
│   └── meeting_guidelines.pdf  # fictional guidelines
├── tests/test_decision_logic.py
├── docs/                       # project plan, data-source plan, tool list, decision plan
└── saved_briefs/               # created when a brief is saved (not tracked by git)
```

## Setup
Requires **Python 3.10 or newer**.

```bash
# 1. Clone
git clone https://github.com/SAHAYAHENIHT/meeting-preparation-advisory-agent.git
cd meeting-preparation-advisory-agent

# 2. (Optional) create a virtual environment
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

# 3. Install
pip install -r requirements.txt
```
On Windows you can use `py` instead of `python`.

## How it works (LangChain + LangGraph)
The Streamlit screen sends each request to a LangGraph workflow (`src/agent_graph.py`):

```
request -> validate -> retrieve evidence -> lookup tools -> Python decision function -> result -> (optional LLM explanation)
              |               |                  |
   missing/invalid -> ask     none relevant -> "not enough evidence" (no recommendation)
```
- **Rules and calculations stay in Python** (`src/decision_logic.py`). The LLM never decides anything.
- **Seven LangChain tools** (`src/langchain_tools.py`): three read-only lookups, document/evidence retrieval, conflict check, agenda prioritisation and agenda time allocation. Each wraps an existing function. The save function and the full decision function are **not** tools, so an LLM can never save, approve, send or change anything.
- **Edit the draft in plain words:** "Reduce the meeting to 20 minutes", "Remove completed actions", "Use the notes from 2026-09-24". Python reads the edit, then the rules are re-applied.
- **Trace:** every run records each step and tool call (shown in the app under "Trace").
- **Save:** the "Save this brief" button writes a JSON + Markdown brief to `saved_briefs/`. Saving the same brief twice makes no duplicate, and saving never approves anything.
- **Workflow diagram:** see [docs/workflow_diagram.md](docs/workflow_diagram.md). **Test evidence:** [docs/test_evidence.md](docs/test_evidence.md).
- **Short-term memory:** each conversation has its own thread ID, so a follow-up answer continues the same request. It is kept in memory only and is **lost when the app restarts**. Use "Start a new request" for a fresh thread.
- **Evidence** (`src/evidence_retrieval.py`): every result shows its source file and line/section/page, labelled Relevant / Partly relevant / Not relevant. At most two simple query rewrites are tried (tidy the project-ID format, then use an action ID from the request); every rewrite is reported as an assumption. If nothing relevant is found, the app asks you which project you meant and lists the real project IDs from the files.
- **Optional LLM** (`src/llm_layer.py`): only reads free text into fields, phrases follow-up questions, and explains the Python result. Its output is checked by Python.

### Turning the LLM on with Groq (optional)
The app works without an LLM. To enable free-text input and written explanations with Groq:

1. Create an API key at https://console.groq.com/keys and check Groq's current free-tier limits.
2. Set two environment variables in the same PowerShell window where you start the app. **Never put the key in code, in a file in this folder, or in git.**
```powershell
$env:MEETING_AGENT_LLM = "groq:openai/gpt-oss-20b"   # model names change; scripts\check_llm.py lists what your key can use
$env:GROQ_API_KEY = "<your key>"
py scripts\check_llm.py                                    # should print: Connected
py -m streamlit run app.py
```
`pip install -r requirements.txt` already installs `langchain-groq`. Use a model that supports tool calling, because the app asks the model for structured output when reading free text. To use another approved provider instead, install its LangChain package and change `MEETING_AGENT_LLM` to `provider:model`; no other code changes are needed.

To keep the settings between sessions, save them with `setx MEETING_AGENT_LLM "groq:openai/gpt-oss-20b"` and `setx GROQ_API_KEY "<your key>"`, then reopen VS Code.

If the variables are not set, the app shows a clear message and continues without the LLM. If the key or model is wrong, the LLM step reports an error and the rules and recommendation still work.

## Run the app
```bash
python -m streamlit run app.py
```
Open the address shown in the terminal (usually http://localhost:8501).

### Sample input
| Field | Value |
|---|---|
| Project ID | `PRJ-7` |
| Meeting date | 2026-10-23 |
| Objective | `Weekly project sync` |
| Duration | `60` |
| Previous meeting date | `2026-10-08` |

Demo projects: `PRJ-7` (full example), `PRJ-9` (no notes), `PRJ-5` (small example).

More cases to try:
| Try | What you should see |
|---|---|
| Duration `30` | Lower-priority items deferred with a reason |
| Leave "previous meeting date" blank for PRJ-7 | The agent asks which meeting to use |
| `PRJ-9`, date 2026-10-20 | "No previous notes" stated; continues with tracker |
| Type `Send the invite` in the last box | Request declined; brief only |
| Only fill in Project ID | List of missing details |

## Use from Python (no UI)
```python
import sys; sys.path.insert(0, "src")
from decision_logic import prepare_meeting_agenda

result = prepare_meeting_agenda("PRJ-7", "2026-10-23", "Weekly sync", 60,
                                previous_meeting_date="2026-10-08")
print(result["status"], result["message"])
```
`status` is one of `RECOMMENDATION`, `NEEDS_INFORMATION`, `CANNOT_RECOMMEND`. The result also holds the agenda, deferred items, conflicts, rules applied, evidence, missing information, limitations and a human-review flag.

## Run the tests
```bash
pip install -r requirements-dev.txt
python -m pytest tests -v
python scripts/make_docs.py      # regenerates the workflow diagram and docs/test_evidence.md

# Browser (end-to-end) test of every screen with Playwright:
python -m playwright install chromium
python tests/e2e/run_ui_scenarios.py              # rules only
python tests/e2e/run_ui_scenarios.py --with-llm   # also the LLM scenarios (needs your env vars)
```

## Using your own data
Replace the files in `KnowledgeSource/` keeping the same layout:
- `action_tracker.csv`: `action_id,project_id,description,owner,due_date,priority,status` (dates `YYYY-MM-DD`; priority High/Medium/Low; status Open/Done)
- `project_updates.csv`: `project_id,date,update,blocker` (blocker `Y` or `N`)
- `meeting_notes/*.txt`: lines `Project ID:` and `Meeting date:`, then sections `DECISIONS`, `ACTION UPDATES` (`A-13 | Done | comment`) and `PENDING DECISIONS`
- Lines starting with `#` in CSV files are ignored.

## Known limitations / to be confirmed
These settings are **illustrative** and need confirmation from the course trainer:
- Time boxes: opening 3, closing 5, blocker 10, overdue 7, decision 8, other action 5, update 3 minutes
- Meaning of "upcoming decision" (a line under `PENDING DECISIONS` in the notes)
- Order of groups and sorting inside a group
- Merging duplicate actions, and the "recent updates" window
- Once one item does not fit, all lower-priority items are deferred

Other limits: only TXT notes (no DOCX yet); the guidelines PDF is searched as evidence but its rules are applied from settings in code; evidence search is simple keyword matching (no embeddings), with at most two query rewrites; no LLM provider is configured by default; no OCR; conversation memory is lost on restart.

## Documentation
See [docs/](docs/) for the project plan, data-source plan, tool list and decision plan.
