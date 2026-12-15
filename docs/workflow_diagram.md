# Workflow diagram

Generated from the real LangGraph by `scripts/make_docs.py` (so it matches the code).
GitHub draws the diagram below automatically.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	receive_request(receive_request)
	validate_request(validate_request)
	ask_clarification(ask_clarification)
	retrieve_evidence(retrieve_evidence)
	lookup(lookup)
	no_evidence(no_evidence)
	decide(decide)
	prepare_result(prepare_result)
	explain(explain)
	__end__([<p>__end__</p>]):::last
	__start__ --> receive_request;
	ask_clarification --> explain;
	decide --> prepare_result;
	lookup -.-> decide;
	lookup -.-> no_evidence;
	no_evidence --> explain;
	prepare_result --> explain;
	receive_request --> validate_request;
	retrieve_evidence -.-> lookup;
	retrieve_evidence -.-> no_evidence;
	validate_request -.-> ask_clarification;
	validate_request -.-> retrieve_evidence;
	explain --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```

## Reading the diagram
| Node | What it does |
|---|---|
| receive_request | Reads the new message, merges it with what this conversation remembers (thread memory), applies edit commands such as "Reduce the meeting to 20 minutes" |
| validate_request | Checks project ID, meeting date, objective and duration. Missing or invalid -> ask_clarification |
| retrieve_evidence | Searches the tracker, updates, notes and guidelines PDF; labels each result Relevant / Partly relevant / Not relevant; at most two query rewrites. Nothing relevant -> no_evidence |
| lookup | Calls the three lookup tools (every call is recorded in the trace) |
| decide | Calls the Python decision function (all rules and calculations are in Python) |
| prepare_result | Passes the decision through; withholds it if a cited source is not backed by evidence |
| ask_clarification / no_evidence | End with a clear question or a clear "not enough evidence" message. No recommendation |
| explain | Adds next action, alternatives (deferred items), trace and, if an LLM is configured, a checked explanation |

Saving a brief is **not** a node and **not** an LLM tool. The person presses "Save this brief" in the app.
