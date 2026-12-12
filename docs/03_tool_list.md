# Tool List (Step 3, Prompt 2)
*Uses the guide, plan, data-source plan and file review. Small list for a beginner. No code, no outside systems.*

| # | Tool | What it does (simple) | Input | Result | Uses | If info is missing or invalid |
|---|---|---|---|---|---|---|
| 1 | `get_pending_actions` | Lists the not-done actions for one project (can include done ones if asked) | project ID; optional include_completed | List of action ID, description, owner, due date, priority, status + source row | action_tracker.csv | Missing/blank ID → ask for it. Unknown project → "No actions found". Bad rows are skipped and reported. |
| 2 | `get_project_updates` | Lists updates for one project in a date range | project ID; optional from_date, to_date | List of date, update, blocker + source row | project_updates.csv | Missing ID → ask. Bad date → say so. None found → say so. |
| 3 | `get_meeting_notes` | Finds previous notes for the project and reads their decisions, action statuses, pending decisions | project ID; optional meeting date | Notes with file name, date, sections | meeting_notes/*.txt | No notes → say "no notes" and continue. Several notes and none chosen → ask which. |
| 4 | `find_conflicts` | Compares action statuses in notes with the tracker | actions from tool 1 (including done), notes from tool 3 | List of discrepancies, both sources named | tracker + notes | No notes → no comparison, say so. Never picks a status. |
| 5 | `prioritise_agenda_items` | Orders items: blockers → overdue → decisions → other (merges duplicates) | actions, updates, notes, meeting date | Ordered items with reason and source | Rules in guide + illustrative rules (TBC) | Missing meeting date → ask. Nothing to order → "no suitable item". |
| 6 | `allocate_agenda_time` | Gives minutes to each item and defers what does not fit | ordered items, duration | Agenda with minutes, deferred list with reasons | Time boxes (TBC) | Missing/invalid duration → ask. Too short → "cannot propose an agenda". |
| 7 | `save_meeting_brief` | Saves the brief to a local file | brief content | Brief ID, file path | Saved-briefs folder (TBC) | Failure → clear message, nothing overwritten. |

## Order of use
1 → 2 → 3 → 4 → 5 → 6 → (human review) → 7

## Essential for the first version
Tools **1, 2, 3, 5, 6, 7**. Tool 4 (conflict check) is also required by the guide's test scenarios, so keep it — it is small.
**Add later:** retrieval grading and query rewriting, conversation memory ("reduce to 20 minutes"), DOCX notes, PDF guideline retrieval.

## Needs a human
- Reviewing and approving the final agenda (always).
- Choosing between conflicting statuses.
- Choosing which previous meeting to use when unclear.
- Saving the brief (the person asks for it; saving does not approve anything).
- Sending invitations and changing tracker records — **not done by the agent at all**.

## To be confirmed
Time boxes; meaning of "upcoming decision"; notes layout; allowed status words; saved-brief folder; whether `get_meeting_notes` and `find_conflicts` are separate tools or part of the agenda tool (the guide names only four tools).
