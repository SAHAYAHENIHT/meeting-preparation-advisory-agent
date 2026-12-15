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
from langchain_tools import LOOKUP_TOOLS  # noqa: E402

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
    def test_only_lookup_tools_exposed(self):
        names = [t.name for t in LOOKUP_TOOLS]
        self.assertEqual(len(names), 3)
        self.assertFalse(any("save" in n or "agenda" in n for n in names))

    def test_tool_returns_existing_result(self):
        out = LOOKUP_TOOLS[0].invoke({"project_id": "PRJ-7"})
        self.assertTrue(out["found"])
        self.assertIn("source", out["records"][0])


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
