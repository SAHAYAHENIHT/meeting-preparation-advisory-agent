# Test evidence

Generated 2026-12-15 by `scripts/make_docs.py`. Data is SYNTHETIC DEMONSTRATION DATA - NOT REAL.

## Scenario runs (recorded from the real workflow)

### Missing notes
- **Input / condition:** No notes for the project
- **Expected:** States no notes; proceeds with tracker
- **Observed:** Outcome: **RECOMMENDATION** - Proposed agenda for PRJ-9 on 2026-10-20 (60 min): 4 item(s), 0 deferred.
- **Observed:** Missing information: No previous meeting notes found for PRJ-9. The brief uses the tracker and updates only.
- **Tool calls (trace):** get_pending_actions_tool(PRJ-9) found=True; get_project_updates_tool(PRJ-9) found=True; get_meeting_notes_tool(PRJ-9) found=False

### Completed actions
- **Input / condition:** Status Done (A-14)
- **Expected:** Excluded when the user asks
- **Observed:** Outcome: **RECOMMENDATION** - Proposed agenda for PRJ-7 on 2026-10-23 (60 min): 6 item(s), 3 deferred.
- **Observed:** Completed actions excluded: 1
- **Tool calls (trace):** get_pending_actions_tool(PRJ-7) found=True; get_project_updates_tool(PRJ-7) found=True; get_meeting_notes_tool(PRJ-7) found=True

### Conflicting status
- **Input / condition:** Notes say A-13 done, tracker open
- **Expected:** Discrepancy flagged, not resolved
- **Observed:** Outcome: **RECOMMENDATION** - Proposed agenda for PRJ-7 on 2026-10-23 (60 min): 6 item(s), 3 deferred.
- **Observed:** Conflict flagged: A-13: notes say 'Done' (PRJ-7_2026-10-08_weekly_sync.txt, ACTION UPDATES) but the tracker says 'Open' (action_tracker.csv, line 4). A person must decide which is correct.
- **Tool calls (trace):** get_pending_actions_tool(PRJ-7) found=True; get_project_updates_tool(PRJ-7) found=True; get_meeting_notes_tool(PRJ-7) found=True

### Duplicate topics
- **Input / condition:** A-15 and A-18 same description
- **Expected:** Merged and noted
- **Observed:** Outcome: **RECOMMENDATION** - Proposed agenda for PRJ-7 on 2026-10-23 (60 min): 6 item(s), 3 deferred.
- **Observed:** Merged item: Overdue action A-15, A-18: Update test plan - Merged duplicate topic: A-15 (Ravi, due 2026-10-22); A-18 (Leena, due 2026-10-24).
- **Tool calls (trace):** get_pending_actions_tool(PRJ-7) found=True; get_project_updates_tool(PRJ-7) found=True; get_meeting_notes_tool(PRJ-7) found=True

### Insufficient time
- **Input / condition:** Many items, 30-minute slot
- **Expected:** Defers low priority, explains trade-off
- **Observed:** Outcome: **RECOMMENDATION** - Proposed agenda for PRJ-7 on 2026-10-23 (30 min): 2 item(s), 7 deferred.
- **Observed:** Planned 28 of 30 min; deferred 7 item(s)
- **Observed:** Reason for first deferral: Not enough time: needs 7 min, but only 2 min were left, and higher-priority items come first.
- **Tool calls (trace):** get_pending_actions_tool(PRJ-7) found=True; get_project_updates_tool(PRJ-7) found=True; get_meeting_notes_tool(PRJ-7) found=True

### Send invite
- **Input / condition:** 'Send the invite'
- **Expected:** Declined; brief only
- **Observed:** Outcome: **RECOMMENDATION** - Proposed agenda for PRJ-7 on 2026-10-23 (60 min): 6 item(s), 3 deferred.
- **Observed:** Declined: Sending invitations is not allowed. The agent only prepares a brief.
- **Tool calls (trace):** get_pending_actions_tool(PRJ-7) found=True; get_project_updates_tool(PRJ-7) found=True; get_meeting_notes_tool(PRJ-7) found=True

## pytest result

```
...........................................                              [100%]
43 passed in 2.72s
```
