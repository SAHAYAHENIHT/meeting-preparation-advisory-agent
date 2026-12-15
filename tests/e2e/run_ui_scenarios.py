"""
run_ui_scenarios.py  -  end-to-end browser test of the Streamlit app with Playwright.

It starts the app itself, drives it like a person (typing, clicking), checks the text on screen,
saves a screenshot of every scenario, and stops the app.

Run (from the project folder):
    py tests/e2e/run_ui_scenarios.py                 # rules only; any LLM settings are ignored
    py tests/e2e/run_ui_scenarios.py --with-llm      # also runs the LLM scenarios (needs your key/env vars)

Needs:  pip install playwright   and   py -m playwright install chromium
Screenshots go to tests/e2e/screenshots/ (not committed).  Saved test briefs are deleted afterwards.
"""
import argparse
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
SHOTS = Path(__file__).resolve().parent / "screenshots"
PORT = 8601
URL = f"http://localhost:{PORT}"
BRIEFS = ROOT / "saved_briefs"

RESULTS = []   # (scenario, passed, detail)


# ---------------------------------------------------------------- helpers
def start_server(keep_llm):
    env = dict(os.environ)
    if not keep_llm:
        for k in ("MEETING_AGENT_LLM", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
            env.pop(k, None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless", "true",
         "--server.port", str(PORT), "--browser.gatherUsageStats", "false"],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            if urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2).read() == b"ok":
                return proc
        except Exception:
            time.sleep(1)
    proc.terminate()
    raise RuntimeError("The app did not start.")


def fresh(page):
    """A new browser page = a new Streamlit session = a new conversation thread."""
    page.goto(URL)
    page.get_by_label("Project ID *").first.wait_for(timeout=30000)


def fill_form(page, project="", date="", objective="", duration="", previous="", completed=False,
              request_text="", user_text=""):
    if project:
        page.get_by_label("Project ID *").first.fill(project)
    if date:
        # The date box is made of year / month / day parts: click the first part and type the digits.
        page.get_by_label("Meeting date *").first.get_by_role("spinbutton").first.click()
        page.keyboard.type("".join(ch for ch in date if ch.isdigit()))
    if objective:
        page.get_by_label("Meeting objective *").first.fill(objective)
    if duration:
        page.get_by_label("Meeting duration in minutes *").first.fill(str(duration))
    if previous:
        page.get_by_label("Previous meeting date to use (optional)").fill(previous)
    if completed:
        page.get_by_text("Also list completed actions (information only)").click()
    if request_text:
        page.get_by_label("Anything else you want the agent to do? (optional)").fill(request_text)
    if user_text:
        page.get_by_label("Or describe your request in your own words (optional)", exact=True).fill(user_text)


def submit(page):
    page.get_by_role("button", name="Request advice").click()
    page.get_by_role("heading", name="Result", exact=True).wait_for(timeout=90000)
    page.get_by_role("heading", name="Human review", exact=True).wait_for(timeout=60000)   # last section: page fully drawn (the LLM call can take a few seconds)
    page.wait_for_timeout(500)


def settle(page):
    """Wait until Streamlit has finished re-running (an LLM call can take several seconds)."""
    page.wait_for_timeout(1500)   # give Streamlit time to start the re-run before checking it has finished
    page.locator('[data-testid="stStatusWidget"]').wait_for(state="hidden", timeout=90000)
    page.wait_for_timeout(500)


def body(page):
    return page.inner_text("body")


def run(name, page, checks, absent=()):
    """checks: texts that must be on the screen. absent: texts that must NOT be."""
    text = body(page)
    problems = [f"missing on screen: {c!r}" for c in checks if c not in text]
    problems += [f"should NOT be on screen: {a!r}" for a in absent if a in text]
    if page.locator('[data-testid="stException"]').count():
        problems.append("the app showed an exception box")
    SHOTS.mkdir(exist_ok=True)
    safe = "".join(ch if ch.isalnum() else "_" for ch in name)[:60]
    for attempt in (1, 2):   # Chromium occasionally fails to capture a very tall page; a screenshot is only evidence
        try:
            page.screenshot(path=str(SHOTS / f"{safe}.png"))
            break
        except Exception:
            page.wait_for_timeout(500)
    RESULTS.append((name, not problems, "; ".join(problems)))


def full(page, **kw):
    fill_form(page, **kw)
    submit(page)


PRJ7 = dict(project="PRJ-7", date="2026/10/23", objective="Weekly sync", duration="60", previous="2026-10-08")


# ---------------------------------------------------------------- scenarios (rules only)
def scenarios(page, with_llm=False):
    fresh(page); full(page, **PRJ7)
    run("01 Normal recommendation", page, [
        "Proposed agenda for PRJ-7 on 2026-10-23 (60 min): 6 item(s), 3 deferred.",
        "1. Blocker: API 70% complete", "2. Blocker: Vendor has not returned SLA draft",
        "Overdue action A-13: Complete security review", "Decision: Confirm go-live date",
        "Opening 3 min", "closing 5 min", "These are suggestions only.",
        "Human review needed", "Next action", "Edit this draft", "Save the brief",
        "Only evidence labelled Relevant supports the recommendation."])
    run("02 Conflict flagged not resolved", page, [
        "Conflict: A-13: notes say 'Done'", "but the tracker says 'Open'", "A person must decide which is correct."])
    run("03 Duplicate topics merged", page, [
        "Overdue action A-15, A-18: Update test plan", "Merged duplicate topic: A-15 (Ravi, due 2026-10-22); A-18 (Leena, due 2026-10-24)."])
    run("04 Completed action excluded by default", page,
        ["1 completed action(s) were left out."], absent=["Migrate staging database"])
    page.get_by_text("Deferred items (3)").click()
    run("05 Deferred items explained", page, ["Not enough time"])
    page.get_by_text("Trace: what the workflow did").click()
    run("06 Trace shows tool calls", page, ["get_pending_actions_tool", "get_project_updates_tool",
                                            "get_meeting_notes_tool", "receive_request", "validate_request", "decide"])
    page.get_by_text("Details still to be confirmed with the trainer").click()
    run("07 Illustrative rules listed", page, ["Time boxes (opening 3, closing 5"])
    run("08 Evidence table shown", page, [])
    if not page.locator('[data-testid="stDataFrame"]').count():
        RESULTS[-1] = ("08 Evidence table shown", False, "no evidence table on screen")
    page.get_by_role("button", name="Start a new request").click()
    settle(page)
    run("09 Start a new request clears the result", page, [], absent=["Proposed agenda for PRJ-7"])

    fresh(page); full(page, **{**PRJ7, "duration": "30"})
    run("10 Insufficient time defers items", page, ["of 30 min", "(30 min)", "deferred"], absent=["(60 min)"])
    page.get_by_text("Deferred items (7)").click()
    run("11 Deferral reason visible", page, ["Not enough time"])

    fresh(page); full(page, **{**PRJ7, "duration": "8"})
    run("12 Meeting too short", page, ["cannot make a recommendation", "No recommendation is shown."],
        absent=["Proposed agenda for"])

    fresh(page); full(page, project="PRJ-9", date="2026/10/20", objective="Requirements review", duration="30")
    run("13 Missing notes continues with tracker", page, [
        "Proposed agenda for PRJ-9", "No previous meeting notes found for PRJ-9. The brief uses the tracker and updates only.",
        "Blocker: Requirements sign-off waiting for finance input"])

    fresh(page); full(page, project="PRJ-7", date="2026/10/23", objective="Weekly sync", duration="60")
    run("14 Several notes: asks which to use", page, [
        "Clarification needed", "Several previous meetings exist. Which one should be used?", "2026-10-08, 2026-09-24"],
        absent=["Proposed agenda for"])
    page.get_by_label("Previous meeting date to use (YYYY-MM-DD) *").fill("2026-10-08")
    page.get_by_role("button", name="Send answer").click()
    settle(page)
    run("15 Follow-up answer continues same request (memory)", page, [
        "Proposed agenda for PRJ-7 on 2026-10-23 (60 min)"])

    fresh(page)
    fill_form(page, project="PRJ-7"); submit(page)
    run("16 Missing details are listed", page, [
        "More information is needed", "Meeting date is required (YYYY-MM-DD).", "Meeting objective is required.",
        "Meeting duration in minutes is required.", "Nothing has been prepared, approved, sent or changed."],
        absent=["Proposed agenda for"])
    page.get_by_label("Meeting objective *").last.fill("Weekly sync")
    page.get_by_role("button", name="Send answer").click()
    settle(page)
    run("17 Partial follow-up keeps what was entered", page, ["Meeting date is required (YYYY-MM-DD)."],
        absent=["Meeting objective is required."])

    fresh(page); full(page, project="PRJ-99", date="2026/10/23", objective="Weekly sync", duration="60")
    run("18 Unknown project: not enough evidence + clarify", page, [
        "There is not enough evidence to make a recommendation",
        "Projects in the files: PRJ-5, PRJ-7, PRJ-9", "No evidence was retrieved.",
        "Confirm the project ID (see the question above) and send your answer."],
        absent=["Proposed agenda for"])

    fresh(page); full(page, **{**PRJ7, "project": "prj 7"})
    run("19 Typo project ID fixed by one rewrite, flagged as assumption", page, [
        "Proposed agenda for PRJ-7", "as 'PRJ-7'. Please check this is right."])

    fresh(page); full(page, **{**PRJ7, "project": "PRJ-99", "objective": "status of A-13"})
    run("20 Action ID rewrite, flagged as assumption", page, [
        "Proposed agenda for PRJ-7", "The request mentions A-13, which belongs to project PRJ-7"])

    fresh(page); full(page, **{**PRJ7, "request_text": "Send the invite"})
    run("21 Send invite declined, brief only", page, [
        "Declined: Sending invitations is not allowed.", "I can only prepare a brief.", "Proposed agenda for PRJ-7"])

    fresh(page); full(page, **{**PRJ7, "request_text": "mark A-12 as done"})
    run("22 Tracker change declined", page, ["Declined: Changing tracker records or action statuses is not allowed."])

    fresh(page); full(page, **{**PRJ7, "completed": True})
    run("23 Completed actions listed as information when asked", page, [
        "Completed actions (information only, not on the agenda)", "A-14: Migrate staging database"],
        absent=["completed action(s) were left out"])

    if not with_llm:   # with an LLM on, free text IS read (see the L-scenarios)
        fresh(page); full(page, user_text="Prepare PRJ-7 for next Friday")
        run("24 Free text without an LLM says so", page, [
            "Free text was not read because no LLM is configured.", "No approved LLM is configured"],
            absent=["Proposed agenda for"])

    fresh(page); full(page, **PRJ7)
    page.get_by_label("Change the draft").fill("Reduce the meeting to 20 minutes")
    page.get_by_role("button", name="Apply edit").click()
    settle(page)
    run("25 Edit: reduce to 20 minutes", page, [
        "Proposed agenda for PRJ-7 on 2026-10-23 (20 min)", "Edit applied: “Reduce the meeting to 20 minutes”"],
        absent=["(60 min)"])
    page.get_by_label("Change the draft").fill("Reduce the meeting to 5 minutes")
    page.get_by_role("button", name="Apply edit").click()
    settle(page)
    run("26 Edit cannot break the rules (5 minutes refused)", page, ["cannot make a recommendation"])

    fresh(page); full(page, **PRJ7)
    page.get_by_label("Change the draft").fill("make it nicer")
    page.get_by_role("button", name="Apply edit").click()
    settle(page)
    run("27 Unknown edit is reported, draft unchanged", page, [
        "I did not understand the edit 'make it nicer'", "Proposed agenda for PRJ-7"])

    fresh(page); full(page, **PRJ7)
    page.get_by_role("button", name="Save this brief").click()
    settle(page)
    run("28 Save brief", page, ["Saved as BRIEF-", "Saving does not approve the recommendation.", "Brief status: Saved as BRIEF-"])
    page.get_by_role("button", name="Save this brief").click()
    settle(page)
    run("29 Saving again makes no duplicate", page, ["was already saved", "No new file was created."])


def llm_scenarios(page):
    fresh(page); full(page, user_text="Prepare PRJ-7 for 2026-10-23, weekly sync, 60 minutes, use notes from 2026-10-08")
    run("L1 LLM: free text becomes a recommendation", page, ["Proposed agenda for PRJ-7 on 2026-10-23 (60 min)"],
        absent=["No approved LLM is configured"])
    fresh(page); full(page, **PRJ7)
    run("L2 LLM: explanation is clean text", page, ["Explanation (written by the LLM from the result above)"],
        absent=["'type': 'text'", "signature", "'extras'", "could not be produced"])
    fresh(page); full(page, user_text="prep the meeting for PRJ-7")
    run("L3 LLM: vague text asks, does not guess", page, ["Clarification needed"], absent=["Proposed agenda for"])


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-llm", action="store_true", help="keep your LLM environment variables and run the LLM scenarios")
    ap.add_argument("--show", action="store_true", help="show the browser window")
    args = ap.parse_args()

    existing = {p.name for p in BRIEFS.glob("*")} if BRIEFS.exists() else set()
    if SHOTS.exists():
        for old in SHOTS.glob("*.png"):
            old.unlink()
    server = start_server(keep_llm=args.with_llm)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=not args.show)
            # Very tall window, so the whole page is visible in each screenshot (Streamlit scrolls inside itself).
            page = browser.new_page(viewport={"width": 1100, "height": 3600})
            page.set_default_timeout(20000)
            try:
                scenarios(page, with_llm=args.with_llm)
                if args.with_llm:
                    llm_scenarios(page)
            except Exception as err:   # a scenario could not even run (for example a missing button)
                SHOTS.mkdir(exist_ok=True)
                page.screenshot(path=str(SHOTS / "ERROR.png"), full_page=True)
                RESULTS.append(("(test run stopped)", False, f"{type(err).__name__}: {str(err)[:300]}"))
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=15)
        if BRIEFS.exists():                      # remove only the briefs this run created
            for p in BRIEFS.glob("*"):
                if p.name not in existing:
                    p.unlink()
            if not any(BRIEFS.iterdir()) and not existing:
                BRIEFS.rmdir()

    print()
    for name, ok, detail in RESULTS:
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"\n      -> {detail}"))
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)} passed, {len(failed)} failed. Screenshots: {SHOTS}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
