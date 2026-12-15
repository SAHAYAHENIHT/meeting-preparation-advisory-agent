"""
evidence_retrieval.py  -  Step 5, Prompt 5: find evidence in the project files and check it.

* Reads (never writes) the files in KnowledgeSource, reusing lookup_tools for CSV and notes.
* The guidelines PDF is read with pypdf (text only - no OCR, no external service).
* Every piece of evidence keeps its source file and a locator (line, section or page).
* Python (not an LLM) labels each result  Relevant / Partly relevant / Not relevant  with a reason.
* Document text is only evidence. It can never change the approved rules or the workflow.
* If nothing relevant is found, ONE simple rewrite of the query is tried (same meaning).
  If that also finds nothing, the caller must say there is not enough evidence.
"""

import re
from pathlib import Path

from lookup_tools import (DEFAULT_DATA_DIR, _parse_note_file, clean_project_id, parse_date,
                          read_csv_file)

RELEVANT, PARTLY, NOT_RELEVANT = "Relevant", "Partly relevant", "Not relevant"
_STOP = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "will", "our", "meeting",
         "project", "weekly", "sync", "about", "please", "need", "prepare"}


def _tokens(text):
    return {t for t in re.findall(r"[a-z0-9][a-z0-9\-]*", str(text).lower()) if len(t) > 2 and t not in _STOP}


# ----------------------------------------------------------------------
# 1. Load everything as small chunks that remember where they came from
# ----------------------------------------------------------------------
def load_chunks(data_dir=None):
    """Return (chunks, unreadable_documents). Files are only read, never changed."""
    root = Path(data_dir or DEFAULT_DATA_DIR)
    chunks, unreadable = [], []

    rows, err = read_csv_file(root / "action_tracker.csv",
                              ["action_id", "project_id", "description", "owner", "due_date", "priority", "status"])
    if err:
        unreadable.append(err)
    for r in rows:
        chunks.append({"kind": "tracker", "file": "action_tracker.csv", "locator": f"line {r['_line']} ({r['action_id']})",
                       "project_id": clean_project_id(r["project_id"]), "record": r,
                       "label": f"action_tracker.csv, line {r['_line']}",
                       "text": f"{r['project_id']} {r['action_id']} {r['description']} {r['owner']} "
                               f"due {r['due_date']} {r['priority']} {r['status']}"})

    rows, err = read_csv_file(root / "project_updates.csv", ["project_id", "date", "update", "blocker"])
    if err:
        unreadable.append(err)
    for r in rows:
        chunks.append({"kind": "update", "file": "project_updates.csv", "locator": f"line {r['_line']}",
                       "project_id": clean_project_id(r["project_id"]), "record": r,
                       "label": f"project_updates.csv, line {r['_line']}",
                       "text": f"{r['project_id']} {r['date']} {r['update']} blocker {r['blocker']}"})

    folder = root / "meeting_notes"
    if folder.is_dir():
        for path in sorted(folder.glob("*.txt")):
            note, problem = _parse_note_file(path)
            if problem:
                unreadable.append(problem)
                continue
            sections = {"DECISIONS": note["decisions"], "PENDING DECISIONS": note["pending_decisions"],
                        "ACTION UPDATES": [f"{a['action_id']} {a['status']} {a['comment']}" for a in note["action_updates"]]}
            for name, lines in sections.items():
                if lines:
                    chunks.append({"kind": "note", "file": path.name, "locator": f"section {name}",
                                   "project_id": note["project_id"], "record": note,
                                   "label": f"{path.name}, {name}",
                                   "text": f"{note['project_id']} {note['meeting_date']} " + " ".join(lines)})
    else:
        unreadable.append("The meeting_notes folder was not found.")

    pdf = root / "meeting_guidelines.pdf"
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf))
        found_text = False
        version = None
        for n, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                found_text = True
                m = re.search(r"Version\s+([0-9][0-9.]*)", text)
                version = version or (m.group(1) if m else None)   # taken from the document's own cover page
                chunks.append({"kind": "guideline", "file": pdf.name, "locator": f"page {n}", "version": version,
                               "project_id": None, "record": None, "label": f"{pdf.name}, page {n}", "text": text})
        if not found_text:
            unreadable.append(f"{pdf.name} has no readable text (it may be a scanned document; OCR is not supported).")
    except Exception as err:
        unreadable.append(f"{pdf.name} could not be read ({type(err).__name__}).")
    return chunks, unreadable


# ----------------------------------------------------------------------
# 2. Search
# ----------------------------------------------------------------------
def search(query, chunks):
    """Keyword search: a chunk is returned if it shares at least one word with the query."""
    q = _tokens(query)
    hits = []
    for c in chunks:
        score = len(q & _tokens(c["text"]))
        if score:
            hits.append((score, c))
    hits.sort(key=lambda h: -h[0])
    return [c for _, c in hits]


# ----------------------------------------------------------------------
# 3. Check relevance (plain Python rules)
# ----------------------------------------------------------------------
def grade(chunk, project_id, meeting_date, chosen_note_date, window_start):
    """Return (label, reason) for one chunk."""
    if chunk["kind"] == "guideline":
        version = chunk.get("version")
        v = f" (document version {version}, fictional demo, not approved)" if version else ""
        return PARTLY, f"General guidance for all projects{v}; it is not evidence about this project."
    if chunk["project_id"] != project_id:
        return NOT_RELEVANT, f"It belongs to project {chunk['project_id']}, not {project_id}."

    if chunk["kind"] == "tracker":
        if chunk["record"]["status"] == "Done":
            return PARTLY, "Completed action: kept only to check for conflicts, not for the agenda."
        return RELEVANT, f"Open action for {project_id}."
    if chunk["kind"] == "update":
        d = chunk["record"]["date"]
        if d > meeting_date:
            return NOT_RELEVANT, f"Dated {d}, after the meeting date."
        if window_start and d < window_start:
            return PARTLY, f"Dated {d}, before the update window (earlier history)."
        return RELEVANT, f"Update dated {d} for {project_id}, inside the update window."
    # notes
    nd = chunk["record"]["meeting_date"]
    if nd >= meeting_date:
        return NOT_RELEVANT, f"Notes dated {nd} are not before the meeting date."
    if chosen_note_date and nd == chosen_note_date:
        return RELEVANT, f"Previous meeting notes dated {nd} for {project_id}."
    return PARTLY, f"Older notes dated {nd}; not the selected previous meeting."


def _canonical_project_id(text):
    """'prj 7', 'PRJ_7', 'prj7' -> 'PRJ-7'. Returns None if it does not look like that."""
    m = re.fullmatch(r"\s*([A-Za-z]+)[\s_\-]*(\d+)\s*", str(text or ""))
    return f"{m.group(1).upper()}-{m.group(2)}" if m else None


def _newest_note_date(chunks, project_id, meeting_date, preferred):
    dates = sorted({c["record"]["meeting_date"] for c in chunks
                    if c["kind"] == "note" and c["project_id"] == project_id and c["record"]["meeting_date"] < meeting_date})
    if preferred and preferred in dates:
        return preferred
    return dates[-1] if dates else None


def _run_search(project_id, request, chunks):
    meeting_date = request["meeting_date"]
    chosen = _newest_note_date(chunks, project_id, meeting_date, request.get("previous_meeting_date"))
    query = f"{project_id} {request.get('objective', '')} {request.get('request_text') or ''}"
    out = []
    topic_words = _tokens(request.get("objective", "")) | _tokens(request.get("request_text") or "")
    for c in search(query, chunks):
        label, reason = grade(c, project_id, meeting_date, chosen, chosen)
        topic = sorted(topic_words & _tokens(c["text"]))
        if topic and c["kind"] != "guideline":
            reason += f" Topic match: {', '.join(topic)}."
        out.append({"source": c["file"], "locator": c["locator"], "label": c["label"],
                    "excerpt": c["text"][:160], "relevance": label, "reason": reason})
    order = {RELEVANT: 0, PARTLY: 1, NOT_RELEVANT: 2}
    return sorted(out, key=lambda e: order[e["relevance"]]), query


def retrieve_evidence(inputs, request, data_dir=None):
    """
    inputs: cleaned, validated inputs (project_id, meeting_date, ...). request: the user's fields.
    Returns a dict: evidence (list), relevant_found (bool), project_id (possibly corrected),
    assumptions, unreadable_documents, queries_tried, message.
    """
    chunks, unreadable = load_chunks(data_dir)
    req = {**request, "meeting_date": inputs["meeting_date"], "objective": inputs["objective"],
           "previous_meeting_date": inputs.get("previous_meeting_date")}
    project_id = inputs["project_id"]
    evidence, query = _run_search(project_id, req, chunks)
    queries, assumptions = [query], []

    def has_relevant(found):
        return any(e["relevance"] == RELEVANT for e in found)

    # At most TWO rewrites, each keeping the user's meaning. Every rewrite is reported as an assumption.
    if not has_relevant(evidence):
        # Rewrite 1: tidy the project ID format ('prj 7' -> 'PRJ-7').
        fixed = _canonical_project_id(project_id)
        if fixed and fixed != project_id:
            retry, query2 = _run_search(fixed, req, chunks)
            queries.append(query2)
            if has_relevant(retry):
                evidence, project_id = retry, fixed
                assumptions.append(f"I read the project ID '{inputs['project_id']}' as '{fixed}'. Please check this is right.")
    if not has_relevant(evidence):
        # Rewrite 2: use an action ID mentioned in the request to find its project.
        mentioned = re.findall(r"\bA-\d+\b", " ".join(str(request.get(k) or "") for k in
                                                         ("objective", "request_text", "user_text")).upper())
        owners = {c["project_id"] for c in chunks if c["kind"] == "tracker" and c["record"]["action_id"] in mentioned}
        if len(owners) == 1 and next(iter(owners)) != project_id:
            guess = next(iter(owners))
            retry, query3 = _run_search(guess, req, chunks)
            queries.append(query3)
            if has_relevant(retry):
                evidence, project_id = retry, guess
                assumptions.append(f"The request mentions {', '.join(mentioned)}, which belongs to project {guess}, "
                                   f"so I searched {guess} instead of '{inputs['project_id']}'. Please check this is right.")

    relevant = has_relevant(evidence)
    known = sorted({c["project_id"] for c in chunks if c["project_id"]})
    msg = ("Relevant evidence found." if relevant else
           f"No relevant evidence was found for project {inputs['project_id']} "
           f"(searched {len(queries)} time{'s' if len(queries) > 1 else ''}; two rewrites is the maximum).")
    out = {"evidence": evidence, "relevant_found": relevant, "project_id": project_id,
           "assumptions": assumptions, "unreadable_documents": unreadable,
           "queries_tried": queries, "message": msg}
    if not relevant:   # ask the user to clarify, using only project IDs that really exist in the files
        out["clarifying_question"] = (f"I could not find evidence for project '{inputs['project_id']}'. "
                                      f"Which project did you mean? Projects in the files: {', '.join(known) or 'none'}.")
    return out


def unsupported_sources(decision, evidence):
    """After the decision: which cited sources are NOT backed by Relevant or Partly relevant evidence?"""
    ok = {e["label"] for e in evidence if e["relevance"] in (RELEVANT, PARTLY)}
    cited = set()
    for item in decision.get("agenda", []) + decision.get("deferred_items", []):
        cited.update(item["sources"])
    for c in decision.get("conflicts", []):
        cited.update(c["sources"])
    return sorted(s for s in cited if s not in ok)
