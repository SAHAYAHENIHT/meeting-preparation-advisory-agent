# Data-Source Plan (Step 2, Prompt 1)
*Uses only the Project Guide Sheet and the Project 18 blueprint. No real documents are assumed to exist.*

| # | Information, document or rule needed | Why the agent needs it | Likely format | Status | What I should do next |
|---|---|---|---|---|---|
| 1 | Action tracker (action_id, project_id, description, owner, due_date, priority, status) | To find pending and overdue actions | CSV | **Missing** (only a column blueprint exists) | Ask trainer for the real file; otherwise use synthetic demo data |
| 2 | Project updates (project_id, date, update, blocker) | To find updates and blockers (blockers go first) | CSV | **Missing** (blueprint only) | Same as above |
| 3 | Previous meeting notes (project ID, meeting date, decisions) | To find earlier decisions, pending decisions, and status claims to compare with the tracker | TXT (DOCX also named in guide) | **Missing** | Ask trainer for the real notes; otherwise create 2–3 synthetic TXT notes |
| 4 | Meeting guidelines (agenda structure, time boxes, decision logging) | To follow the agenda format and time rules | PDF | **Missing** | Ask trainer; otherwise create a clearly fictional PDF |
| 5 | User inputs: project ID, meeting date, objective, duration | To select records and size the agenda | Typed by user | Available at run time | Make sure the agent asks when any is missing |
| 6 | Priority rule: blockers → overdue actions + upcoming decisions | To order the agenda the same way every time | Rule in guide | **Available** | Use as written |
| 7 | Rule: fit items to the meeting duration; defer the rest | To keep the agenda within the time limit | Rule in guide | **Available** (but no minutes per item) | See row 8 |
| 8 | Minutes per agenda item type, and time kept for opening/closing | To allocate time | Part of guidelines PDF | **To be confirmed** | Ask trainer for the numbers |
| 9 | Meaning of "upcoming decision" and where it is recorded | To rank the second priority group | Notes or tracker | **To be confirmed** | Ask trainer |
| 10 | Order *inside* a group (e.g. High priority before Low, earlier due date first) | To sort consistently | Rule | **To be confirmed** (guide says "explicit due dates and priorities") | Ask trainer to confirm |
| 11 | Allowed status words and priority words | To check data is valid | Part of tracker | **To be confirmed** (only Open, Done, High, Medium, Low seen) | Ask trainer |
| 12 | Date window for "recent" updates | To choose which updates to show | Rule | **To be confirmed** | Ask trainer |
| 13 | Where and how the brief is saved | To meet the "save the brief" action | TXT or Markdown file | **To be confirmed** (guide: "text or Markdown") | Ask trainer; start with Markdown |

## Questions for my trainer
1. Will you give real files for rows 1–4, or may I create synthetic demo files?
2. How many minutes should a blocker, an overdue action, a decision and a normal item get? How long are opening and closing?
3. What counts as an "upcoming decision"? Where is it written down?
4. Are the notes TXT only, or should DOCX also work?
5. What are all the valid status and priority words?
6. How far back should "recent updates" go?
7. If two actions have the same topic, should they be merged or only noted?
8. Should the brief be saved as TXT or Markdown, and in which folder?
