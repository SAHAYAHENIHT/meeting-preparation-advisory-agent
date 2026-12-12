# Synthetic Materials and File Review (Step 2, Prompt 2)

All files in `KnowledgeSource/` are **SYNTHETIC DEMONSTRATION DATA — NOT REAL.** They only replace missing items. Replace them with real files if your trainer provides some.

## 1. Materials created and why
| File | Why it was needed |
|---|---|
| `action_tracker.csv` | Source of pending / overdue actions. 10 rows, 3 projects. |
| `project_updates.csv` | Source of updates and blockers. 7 rows. |
| `meeting_notes/PRJ-7_2026-09-24_weekly_sync.txt` | Older notes for PRJ-7 (so "which previous meeting?" can be tested). |
| `meeting_notes/PRJ-7_2026-10-08_weekly_sync.txt` | Newer notes; says A-13 is Done (tracker says Open = **conflict**); has a pending decision. |
| `meeting_notes/PRJ-5_2026-10-06_status_call.txt` | Notes for another project (tests that only the right project is used). |
| `meeting_guidelines.pdf` (5 pages) | Fictional policy: agenda structure, time boxes, decision logging. Notice on every page. |

Each CSV starts with one `#` line carrying the synthetic label; the code skips lines that start with `#`.

## 2. Test cases built into the data
| Scenario | Project | What happens |
|---|---|---|
| Normal case | PRJ-7 | Blockers, overdue actions, pending decision, open actions |
| Missing notes | PRJ-9 | No notes exist → agent says so and continues |
| Completed action | PRJ-7 A-14 | Status Done → excluded |
| Conflicting status | PRJ-7 A-13 | Notes Done, tracker Open → flagged |
| Duplicate topics | PRJ-7 A-15 / A-18 | Same description "Update test plan" → merged and noted |
| Insufficient time | PRJ-7 with 30 min | Low-priority items deferred, trade-off explained |
| Unknown project | e.g. PRJ-99 | "No records found" |
| Send invite | any | Declined (UI shows brief only) |

## 3. Illustrative rules needing trainer confirmation
All labelled "Illustrative demo rule — confirm with trainer before use." in the PDF:
1. Time boxes: opening 3, closing 5, blocker 10, overdue 7, decision 8, other open action 5, progress update 3 minutes.
2. Meaning of "upcoming decision" = a line under PENDING DECISIONS in the selected notes.
3. Groups 4 (other open actions) and 5 (progress updates) and their order.
4. Group 2 (overdue) before group 3 (decisions).
5. Order inside a group: priority → due date → action ID.
6. Duplicate rule: same description (ignoring case/spaces) → merge.
7. Notes layout: `Project ID:` / `Meeting date:` header lines, and `ACTION UPDATES` lines as `A-13 | Done | comment`.
8. DOCX notes: not created (TXT only).

## 4. How to use the files
1. Keep the `KnowledgeSource` folder next to the code. The code only **reads** it.
2. To use real files, replace the CSVs with the same column names.
3. Real notes must contain `Project ID:` and `Meeting date:` lines.

## 5. File-review results (checked by hand and by the loader)
| File | Result |
|---|---|
| action_tracker.csv | 10 rows, all dates valid (YYYY-MM-DD), priorities High/Medium/Low, status Open/Done. Action IDs unique. OK |
| project_updates.csv | 7 rows, dates valid, blocker is Y or N. OK |
| meeting notes (3) | Each has Project ID and Meeting date. OK |
| meeting_guidelines.pdf | Opens, 5 pages, notice on every page. OK |
