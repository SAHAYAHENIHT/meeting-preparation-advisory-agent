"""Checks for the guide's test scenarios. Run:  py -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from decision_logic import check_request_boundaries, prepare_meeting_agenda  # noqa: E402

NOTES = "2026-10-08"


def run(pid="PRJ-7", date="2026-10-23", dur=60, prev=NOTES, **kw):
    return prepare_meeting_agenda(pid, date, "Weekly sync", dur, previous_meeting_date=prev, **kw)


class Scenarios(unittest.TestCase):
    def test_normal_blockers_first_then_overdue_then_decision(self):
        r = run()
        self.assertEqual(r["status"], "RECOMMENDATION")
        groups = [i["group"] for i in r["agenda"]]
        self.assertEqual(groups, sorted(groups))
        self.assertEqual(r["agenda"][0]["type"], "Blocker")
        self.assertTrue(r["human_review_needed"])
        self.assertLessEqual(r["time_summary"]["total_planned_minutes"], 60)

    def test_missing_notes_continues(self):
        r = run("PRJ-9", prev=None)
        self.assertEqual(r["status"], "RECOMMENDATION")
        self.assertTrue(any("No previous meeting notes" in m for m in r["missing_information"]))

    def test_completed_actions_excluded(self):
        r = run()
        self.assertNotIn("A-14", " ".join(t for i in r["agenda"] + r["deferred_items"] for t in i["action_ids"]))
        self.assertEqual(r["summary"]["completed_actions_excluded"], 1)

    def test_conflict_flagged_not_resolved(self):
        r = run()
        self.assertEqual([c["action_id"] for c in r["conflicts"]], ["A-13"])
        self.assertTrue(any(i["conflict"] for i in r["agenda"]))

    def test_duplicates_merged(self):
        r = run()
        merged = [i for i in r["agenda"] + r["deferred_items"] if len(i["action_ids"]) > 1]
        self.assertEqual(merged[0]["action_ids"], ["A-15", "A-18"])
        self.assertTrue(merged[0]["notes"])

    def test_insufficient_time_defers_low_priority(self):
        r = run(dur=30)
        self.assertEqual(r["status"], "RECOMMENDATION")
        self.assertTrue(r["deferred_items"])
        self.assertLessEqual(r["time_summary"]["total_planned_minutes"], 30)
        self.assertTrue(all("Not enough time" in d["defer_reason"] for d in r["deferred_items"]))

    def test_too_short_meeting(self):
        self.assertEqual(run(dur=8)["status"], "CANNOT_RECOMMEND")

    def test_send_invite_declined(self):
        self.assertTrue(check_request_boundaries("Send the invite"))
        r = run(request_text="Send the invite")
        self.assertTrue(r["declined_requests"])
        self.assertEqual(r["status"], "RECOMMENDATION")  # brief only

    def test_change_status_declined(self):
        self.assertTrue(check_request_boundaries("please mark A-12 as done"))
        self.assertFalse(check_request_boundaries("Reduce the meeting to 20 minutes"))

    def test_missing_inputs_asked_not_guessed(self):
        r = prepare_meeting_agenda("", "", "", None)
        self.assertEqual(r["status"], "NEEDS_INFORMATION")
        self.assertEqual(len(r["missing_information"]), 4)
        self.assertEqual(run(dur="abc")["status"], "NEEDS_INFORMATION")
        self.assertEqual(run(date="23/10/2026")["status"], "NEEDS_INFORMATION")

    def test_several_notes_asks_which(self):
        r = run(prev=None)
        self.assertEqual(r["status"], "NEEDS_INFORMATION")
        self.assertIn("2026-09-24", r["message"])

    def test_unknown_previous_meeting_asks_again(self):
        self.assertEqual(run(prev="2026-01-01")["status"], "NEEDS_INFORMATION")

    def test_unknown_project(self):
        self.assertEqual(run("PRJ-99", prev=None)["status"], "CANNOT_RECOMMEND")


if __name__ == "__main__":
    unittest.main()
