# Meeting Preparation Advisory Agent — One-Page Project Plan
*(Step 1, Prompt 1. Source: Project Guide Sheet + Project 18 blueprint. Nothing invented; gaps marked "To be confirmed".)*

## 1. Intended user
Project coordinators, project team members and meeting organisers.

## 2. Problem
Meeting information is spread across the action tracker, project updates, old meeting notes and guidelines. Finding the important updates, pending actions and conflicts takes time.

## 3. Decision to support
The agent helps the user decide:
- which topics to discuss first,
- which actions need attention,
- what fits into the meeting time.

**The human makes the final decision.** Every agenda item is only a suggestion.

## 4. Expected benefit
- Saves preparation time.
- Puts scattered information in one place.
- Orders items the same way every time (same rules).
- Keeps the agenda inside the time limit.
- Shows where each fact came from (source references).

## 5. Inputs and outputs
| The user gives | The agent returns |
|---|---|
| Project ID | A prioritised agenda |
| Meeting date | Summary of pending actions and updates |
| Meeting objective | Suggested time for each item |
| Meeting duration | Flagged conflicts between sources |
| *(Agent reads)* action tracker, project updates, previous notes, meeting guidelines | A meeting brief with source references |

## 6. Information, rules and actions
**Information needed:** action descriptions, owners, due dates, priorities, statuses, project updates, blockers, previous decisions.

**Rules (from the guide):**
1. Blockers first.
2. Then overdue actions and upcoming decisions.
3. Fit the items into the meeting duration.
4. Flag sources that disagree.

**Sources:** CSV action tracker, CSV project updates, TXT/DOCX meeting notes, PDF meeting guidelines.

**Actions:** retrieve, compare, sort, prioritise, summarise, allocate time, save the brief.

## 7. Simple workflow
User request → Ask for required details → Retrieve records → Check relevance → Identify actions and updates → Compare sources → Prioritise agenda → Allocate time → Prepare sourced brief → **Human review**

| Situation | What the agent does |
|---|---|
| Required details missing | Asks the user for them. Does not guess. |
| Notes unavailable | Says so, continues with tracker and updates. |
| Information unclear or conflicting | Flags it. Does not pick one silently. |
| Not enough evidence | Flags it and says what is missing. |
| Agenda too long | Defers lower-priority items and explains why. |
| No suitable item | Says so clearly. |

## 8. Agent boundaries — the agent must NOT
- make final decisions
- invent attendees, decisions, commitments or owners
- silently resolve conflicts
- change tracker records or action statuses
- send invitations (a request like "Send the invite" is declined; it gives a brief only)
- treat agenda items as approved — a person must review them

## To be confirmed (ask your trainer)
1. Real files: will real tracker/updates/notes/guideline files be given, or should synthetic demo data be used?
2. How many minutes should each type of agenda item get? (The guide says "fit to duration" but gives no minutes.)
3. What counts as an "upcoming decision" — and where is it recorded?
4. Are meeting notes TXT only, or also DOCX?
5. Which status words does the tracker use besides Open and Done?
6. Which updates count as "recent" for a meeting (a date window)?
7. Where should the saved brief go, and in which format (TXT or Markdown)?
8. If several previous meetings exist and none is chosen, should the agent always ask?
