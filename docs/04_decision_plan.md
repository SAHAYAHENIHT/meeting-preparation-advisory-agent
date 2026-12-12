# Decision Plan (Step 4, Prompt 1)
*Sources: project guide sheet, Project 18 blueprint, plan, data-source plan, synthetic guidelines PDF. Nothing here is approved yet. Items marked **TBC** = To be confirmed with trainer. The code in Prompt 2 implements TBC items only as clearly flagged "illustrative" settings — see section 8.*

## 1. Information needed
| Needed | Required? | If missing |
|---|---|---|
| Project ID | Required | Ask |
| Meeting date (YYYY-MM-DD) | Required | Ask |
| Meeting objective | Required | Ask |
| Duration in minutes (whole number > 0) | Required | Ask |
| Which previous meeting to use | Optional; **required** if several previous notes exist | Ask, listing the dates |
| Include completed actions? | Optional (default: no) | — |
| Action tracker, project updates (CSV) | Required files | Say the file problem; stop |
| Previous notes (TXT) | Optional | Say "no notes"; continue |

## 2. Rules and criteria
| # | Rule | Uses | Condition | If met, report | If not met, report |
|---|---|---|---|---|---|
| R1 | Blockers first | Project updates | blocker = Y, dated inside the update window (previous meeting date → meeting date; or all dates up to the meeting date if no notes) | "Blocker" item, group 1 | No blocker items |
| R2 | Overdue actions | Tracker | status not Done and due date < meeting date | "Overdue action", group 2 | None |
| R3 | Upcoming decisions | Selected notes | line under PENDING DECISIONS (not "None") — **TBC definition** | "Upcoming decision", group 3 | None |
| R4 | Other open actions | Tracker | status not Done, due date ≥ meeting date — **TBC** | group 4 | None |
| R5 | Progress updates | Project updates | blocker = N inside the window — **TBC** | group 5 | None |
| R6 | Order in group | Tracker | priority High→Medium→Low, then earlier due date, then action ID — **TBC** | Sorted | — |
| R7 | Duplicate topics | Tracker | two open actions, same description (ignoring case and spaces) — **TBC** | Merge into one item, list both IDs and owners, say it was merged | Items stay separate |
| R8 | Conflicting status | Notes vs tracker | same action ID, different status | Flag: both sources and both statuses, person decides; item stays on agenda | No conflict |
| R9 | Fit to duration | Duration, time boxes | total minutes ≤ duration − opening − closing | Item on agenda with minutes | Item and all lower-priority items deferred, reason "not enough time" |
| R10 | Boundaries | User request text | asks to send invitations or change tracker records | — | Decline; offer brief only |

**Time boxes (TBC — illustrative):** opening 3, closing 5, blocker 10, overdue 7, decision 8, other open action 5, progress update 3 minutes.

## 3. Missing, invalid or conflicting information
| Problem | What the agent does |
|---|---|
| Project ID / date / objective / duration missing | Status "needs information"; lists exactly what to provide. No guessing. |
| Date not YYYY-MM-DD, duration not a whole number > 0 | Status "needs information" with the reason. |
| Several previous notes, none chosen | Asks which; lists dates. |
| Chosen previous meeting not found | Asks again; lists dates. |
| No previous notes | Says so; continues with tracker and updates. |
| Project not in tracker or updates | "Cannot make a recommendation: no records." |
| A data row is invalid | Skips the row, lists it as a warning. |
| Notes and tracker disagree | Flags it; never chooses a status. |

## 4. Decision steps
Receive request → check boundaries (R10) → check inputs → read tracker and updates → choose previous notes → find actions, blockers, pending decisions → compare notes with tracker (R8) → merge duplicates (R7) → group and sort (R1–R6) → allocate time and defer (R9) → build result with evidence → **human review**.

## 5. Possible outcomes
| Outcome | When |
|---|---|
| **Recommendation** (proposed agenda) | Inputs valid, records found, at least one item fits |
| **Needs information** | Required input missing/invalid, or previous meeting must be chosen |
| **Cannot recommend** | No records for the project; or no suitable item; or meeting too short for any item |

A recommendation may still carry limitations (e.g. no notes, deferred items, conflicts).

## 6. Explanation and evidence shown
For every agenda item: reason, group, minutes, action IDs, tracker owner (as proposed discussion owner), and source (file + line, or notes file + section). Also: rules applied, deferred items with reasons, flagged conflicts, missing information, limitations, and unresolved TBC items.

## 7. Human review
- Always: a person reviews and approves the agenda. Output is labelled "proposal".
- A person chooses between conflicting statuses.
- A person confirms the TBC settings.
- The agent never sends invitations, changes tracker records, invents attendees/decisions/owners, or approves anything.

## 8. Questions to confirm with the trainer before relying on this
1. Are the time boxes (3/5/10/7/8/5/3) acceptable, or what should they be?
2. Is "upcoming decision = pending-decision line in the notes" right?
3. Should overdue actions come before decisions, or share one group?
4. Is the sort inside a group (priority, due date, ID) correct?
5. Should duplicate actions be merged or just noted?
6. Which date window defines "recent updates"? (Demo: previous meeting date → meeting date.)
7. Are "Open" and "Done" the only statuses?
8. Should all remaining items be deferred once one item does not fit (demo), or should smaller later items still be tried?
9. Should the agent always ask which notes to use when several exist (demo), or use the newest?
10. Should notes in DOCX format be supported?
