"""Tests for the LangChain tools, LangGraph workflow, memory, evidence and LLM guardrails.
Run:  py -m unittest discover -s tests -v      (no real LLM or API key is needed)"""
import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import llm_layer  # noqa: E402
from agent_graph import ask, build_graph, new_thread_id  # noqa: E402
from agent_graph import save_current_brief  # noqa: E402
from edit_requests import parse_edit_text  # noqa: E402
from langchain_tools import ALL_TOOLS, LOOKUP_TOOLS, TOOLS_BY_NAME  # noqa: E402

FULL = dict(project_id="PRJ-7", meeting_date="2026-10-23", objective="Weekly sync",
            duration_minutes=60, previous_meeting_date="2026-10-08")


class Reply:
    def __init__(self, content):
        self.content = content


class StubLLM:
    """A pretend LLM, so the tests need no network or key."""
    def __init__(self, text="", fields=None):
        self.text, self.fields = text, fields or {}

    def invoke(self, messages):
        return Reply(self.text)

    def with_structured_output(self, schema):
        outer = self

        class S:
            def invoke(self, messages):
                return schema(**outer.fields)
        return S()


def hash_knowledge():
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((ROOT / "KnowledgeSource").rglob("*")) if p.is_file()}


class Tools(unittest.TestCase):
    def test_at_least_four_tools_and_none_can_save_or_decide(self):
        names = [t.name for t in ALL_TOOLS]
        self.assertGreaterEqual(len(names), 4)
        self.assertEqual(len(LOOKUP_TOOLS), 3)
        for forbidden in ("save", "send", "invite", "update_tracker", "approve"):
            self.assertFalse(any(forbidden in n for n in names), forbidden)
        self.assertNotIn("prepare_meeting_agenda", names)

    def test_tool_returns_existing_result(self):
        out = LOOKUP_TOOLS[0].invoke({"project_id": "PRJ-7"})
        self.assertTrue(out["found"])
        self.assertIn("source", out["records"][0])

    def test_rule_tools(self):
        args = {"project_id": "PRJ-7", "meeting_date": "2026-10-23", "previous_meeting_date": "2026-10-08"}
        c = TOOLS_BY_NAME["find_conflicts_tool"].invoke(args)
        self.assertEqual([x["action_id"] for x in c["conflicts"]], ["A-13"])
        p = TOOLS_BY_NAME["prioritise_agenda_items_tool"].invoke(args)
        self.assertEqual(p["status"], "OK")
        self.assertEqual(p["items"][0]["type"], "Blocker")
        a = TOOLS_BY_NAME["allocate_agenda_time_tool"].invoke({**args, "duration_minutes": 30})
        self.assertLessEqual(a["time_summary"]["total_planned_minutes"], 30)
        self.assertTrue(a["deferred_items"])

    def test_retrieval_tool_and_bad_input(self):
        ok = TOOLS_BY_NAME["retrieve_evidence_tool"].invoke(
            {"project_id": "PRJ-7", "meeting_date": "2026-10-23", "objective": "sync"})
        self.assertTrue(ok["relevant_found"])
        bad = TOOLS_BY_NAME["retrieve_evidence_tool"].invoke(
            {"project_id": "PRJ-7", "meeting_date": "tomorrow", "objective": "sync"})
        self.assertFalse(bad["relevant_found"])
        self.assertTrue(bad["problems"])

    def test_named_agenda_functions(self):
        import decision_logic as dl
        items = dl.prioritise_agenda_items("PRJ-7", "2026-10-23", "2026-10-08")["items"]
        self.assertEqual(dl.allocate_agenda_time(items, 8)["status"], "CANNOT_RECOMMEND")
        self.assertEqual(dl.allocate_agenda_time(items, "x")["status"], "NEEDS_INFORMATION")


class Workflow(unittest.TestCase):
    def setUp(self):
        self.g = build_graph(llm=None)

    def test_recommendation(self):
        r = ask(self.g, new_thread_id(), FULL)
        self.assertEqual(r["outcome"], "RECOMMENDATION")
        self.assertTrue(r["human_review_needed"])
        self.assertTrue(r["retrieved_evidence"])

    def test_missing_information_names_fields(self):
        r = ask(self.g, new_thread_id(), {"project_id": "PRJ-7"})
        self.assertEqual(r["outcome"], "NEEDS_INFORMATION")
        self.assertEqual(r["missing_fields"], ["meeting_date", "objective", "duration_minutes"])
        self.assertIsNone(r["recommendation"])

    def test_no_evidence(self):
        r = ask(self.g, new_thread_id(), {**FULL, "project_id": "PRJ-99", "previous_meeting_date": None})
        self.assertEqual(r["outcome"], "NOT_ENOUGH_EVIDENCE")
        self.assertIsNone(r["recommendation"])
        self.assertLessEqual(len(r["queries_tried"]), 2)

    def test_memory_follow_up_and_validation(self):
        t = new_thread_id()
        ask(self.g, t, {"project_id": "PRJ-7", "meeting_date": "2026-10-23", "objective": "Sync"})
        r = ask(self.g, t, {"duration_minutes": "abc"})            # invalid follow-up is rejected
        self.assertEqual(r["outcome"], "NEEDS_INFORMATION")
        r = ask(self.g, t, {"duration_minutes": 60})                # valid follow-up continues
        self.assertEqual(r["outcome"], "NEEDS_INFORMATION")         # still has to choose the notes
        self.assertEqual(r["missing_fields"], ["previous_meeting_date"])
        r = ask(self.g, t, {"previous_meeting_date": "2026-10-08"})
        self.assertEqual(r["outcome"], "RECOMMENDATION")

    def test_threads_do_not_mix(self):
        a, b = new_thread_id(), new_thread_id()
        ask(self.g, a, {"project_id": "PRJ-7"})
        r = ask(self.g, b, {"objective": "x"})
        self.assertIn("project_id", r["missing_fields"])

    def test_memory_does_not_override_rules(self):
        t = new_thread_id()
        ask(self.g, t, FULL)
        r = ask(self.g, t, {"duration_minutes": 8})                 # too short: rules still apply
        self.assertEqual(r["outcome"], "NOT_ENOUGH_EVIDENCE")
        self.assertIsNone(r["recommendation"])

    def test_one_query_rewrite_fixes_project_id_format(self):
        r = ask(self.g, new_thread_id(), {**FULL, "project_id": "prj 7"})
        self.assertEqual(r["outcome"], "RECOMMENDATION")
        self.assertEqual(len(r["queries_tried"]), 2)
        self.assertTrue(r["assumptions"])

    def test_evidence_labels_and_sources(self):
        r = ask(self.g, new_thread_id(), {**FULL, "objective": "quotes and time boxes"})
        labels = {e["relevance"] for e in r["retrieved_evidence"]}
        self.assertTrue({"Relevant", "Not relevant"} <= labels)
        pdf = [e for e in r["retrieved_evidence"] if e["source"] == "meeting_guidelines.pdf"]
        self.assertTrue(pdf and pdf[0]["locator"].startswith("page"))
        self.assertTrue(all(e["reason"] for e in r["retrieved_evidence"]))
        self.assertEqual(r["unreadable_documents"], [])

    def test_knowledge_source_unchanged(self):
        before = hash_knowledge()
        ask(self.g, new_thread_id(), FULL)
        self.assertEqual(before, hash_knowledge())


class Edits(unittest.TestCase):
    def test_parser(self):
        self.assertEqual(parse_edit_text("Reduce the meeting to 20 minutes"), {"duration_minutes": 20})
        self.assertEqual(parse_edit_text("Remove completed actions"), {"include_completed": False})
        self.assertEqual(parse_edit_text("show completed actions"), {"include_completed": True})
        self.assertEqual(parse_edit_text("Use the notes from 2026-09-24"), {"previous_meeting_date": "2026-09-24"})
        self.assertEqual(parse_edit_text("Change the objective to Budget review"), {"objective": "Budget review"})
        self.assertEqual(parse_edit_text("make it nicer"), {})

    def test_edit_updates_draft_and_keeps_rules(self):
        g = build_graph(llm=None)
        t = new_thread_id()
        ask(g, t, FULL)
        r = ask(g, t, {"edit_text": "Reduce the meeting to 20 minutes"})
        self.assertEqual(r["outcome"], "RECOMMENDATION")
        self.assertLessEqual(r["decision"]["time_summary"]["total_planned_minutes"], 20)
        self.assertEqual(r["edits"][-1]["changes"], {"duration_minutes": 20})
        r = ask(g, t, {"edit_text": "Reduce the meeting to 5 minutes"})   # rules still apply
        self.assertEqual(r["outcome"], "NOT_ENOUGH_EVIDENCE")

    def test_unknown_edit_is_reported(self):
        g = build_graph(llm=None)
        t = new_thread_id()
        ask(g, t, FULL)
        r = ask(g, t, {"edit_text": "make it nicer"})
        self.assertTrue(any("did not understand" in n for n in r["llm_notes"]))
        self.assertEqual(r["outcome"], "RECOMMENDATION")                   # draft unchanged

    def test_llm_edit_fallback(self):
        g = build_graph(llm=StubLLM(fields={"duration_minutes": 45}))
        t = new_thread_id()
        ask(g, t, FULL)
        r = ask(g, t, {"edit_text": "shorter please"})
        self.assertEqual(r["edits"][-1]["changes"], {"duration_minutes": 45})


class TraceSaveAndRewrite(unittest.TestCase):
    def setUp(self):
        self.g = build_graph(llm=None)

    def test_trace_records_tool_calls(self):
        r = ask(self.g, new_thread_id(), FULL)
        tools = [t["tool"] for t in r["trace"] if t["step"] == "tool_call"]
        self.assertEqual(tools, ["get_pending_actions_tool", "get_project_updates_tool", "get_meeting_notes_tool"])
        self.assertEqual(r["trace"][0]["step"], "receive_request")
        self.assertEqual(r["trace"][-1]["step"], "explain")

    def test_next_action_and_alternatives(self):
        r = ask(self.g, new_thread_id(), FULL)
        self.assertIn("Review the proposed agenda", r["next_action"])
        self.assertTrue(r["alternatives"])
        self.assertIn("missing information", ask(self.g, new_thread_id(), {"project_id": "PRJ-7"})["next_action"])

    def test_not_enough_evidence_asks_to_clarify_with_real_projects(self):
        r = ask(self.g, new_thread_id(), {**FULL, "project_id": "PRJ-99", "previous_meeting_date": None})
        self.assertEqual(r["outcome"], "NOT_ENOUGH_EVIDENCE")
        self.assertEqual(r["missing_fields"], ["project_id"])
        self.assertIn("PRJ-5, PRJ-7, PRJ-9", r["questions"][0])
        self.assertIsNone(r["recommendation"])

    def test_second_rewrite_uses_action_id_and_says_so(self):
        r = ask(self.g, new_thread_id(), {**FULL, "project_id": "PRJ-99", "objective": "status of A-13"})
        self.assertEqual(r["outcome"], "RECOMMENDATION")
        self.assertEqual(len(r["queries_tried"]), 2)
        self.assertTrue(any("A-13" in a and "PRJ-7" in a for a in r["assumptions"]))

    def test_never_more_than_two_rewrites(self):
        r = ask(self.g, new_thread_id(), {**FULL, "project_id": "prj 99", "objective": "A-13"})
        self.assertLessEqual(len(r["queries_tried"]), 3)

    def test_save_is_controlled_by_app_and_duplicate_safe(self):
        import tempfile
        t = new_thread_id()
        self.assertFalse(save_current_brief(self.g, t)["saved"])            # nothing to save yet
        ask(self.g, t, FULL)
        with tempfile.TemporaryDirectory() as tmp:
            first = save_current_brief(self.g, t, save_dir=tmp)
            again = save_current_brief(self.g, t, save_dir=tmp)
            self.assertTrue(first["saved"] and not first["already_saved"])
            self.assertTrue(again["already_saved"])
            self.assertEqual(first["brief_id"], again["brief_id"])
            self.assertEqual(len(list(Path(tmp).glob("*.json"))), 1)
        r = ask(self.g, t, {"edit_text": "Reduce the meeting to 20 minutes"})
        self.assertIn("Saved as BRIEF-", r["brief_status"])

    def test_messages_and_brief_status_in_state(self):
        t = new_thread_id()
        ask(self.g, t, FULL)
        state = self.g.get_state({"configurable": {"thread_id": t}}).values
        self.assertEqual([m["role"] for m in state["messages"]], ["user", "agent"])
        self.assertEqual(state["brief_status"], "Not saved")


class LlmGuardrails(unittest.TestCase):
    def test_no_llm_clear_message(self):
        r = ask(build_graph(llm=None), new_thread_id(), {"user_text": "prep PRJ-7"})
        self.assertTrue(r["llm_notes"])

    def test_llm_fills_fields_but_python_validates(self):
        g = build_graph(llm=StubLLM(fields={"project_id": "PRJ-7", "meeting_date": "next week", "objective": "Sync",
                                            "duration_minutes": 60}))
        r = ask(g, new_thread_id(), {"user_text": "prep PRJ-7 for next week"})
        self.assertEqual(r["outcome"], "NEEDS_INFORMATION")         # 'next week' is not a valid date
        self.assertEqual(r["missing_fields"], ["meeting_date"])

    def test_good_explanation_kept(self):
        g = build_graph(llm=StubLLM(text="A-13 has a conflict; a person must review the proposal."))
        r = ask(g, new_thread_id(), FULL)
        self.assertIn("A-13", r["explanation"])

    def test_block_style_reply_becomes_plain_text(self):
        blocks = [{"type": "text", "text": "A-13 has a conflict. ", "extras": {"signature": "SECRET-BLOB"}},
                  {"type": "text", "text": "A person must review."}]
        self.assertEqual(llm_layer.reply_text(Reply(blocks)), "A-13 has a conflict. A person must review.")
        g = build_graph(llm=StubLLM(text=blocks))
        r = ask(g, new_thread_id(), FULL)
        self.assertEqual(r["explanation"], "A-13 has a conflict. A person must review.")
        self.assertNotIn("signature", r["explanation"])

    def test_invented_details_discarded(self):
        g = build_graph(llm=StubLLM(text="Please also discuss A-99 on 2027-01-01."))
        r = ask(g, new_thread_id(), FULL)
        self.assertIsNone(r["explanation"])
        self.assertIn("discarded", r["llm_status"])

    def test_unset_environment_is_reported_not_faked(self):
        llm, status = llm_layer.get_llm()
        if llm is None:
            self.assertIn("MEETING_AGENT_LLM", status)


if __name__ == "__main__":
    unittest.main()
