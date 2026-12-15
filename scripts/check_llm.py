"""
check_llm.py  -  tells you whether the LLM (Gemini) is connected. Run from the project folder:

    py scripts/check_llm.py

It never prints your key. It makes ONE tiny call to the model.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import llm_layer  # noqa: E402

print("MEETING_AGENT_LLM is set:", bool(os.environ.get("MEETING_AGENT_LLM")))
print("GOOGLE_API_KEY is set:   ", bool(os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")))

llm, status = llm_layer.get_llm()
print("\nStatus:", status)
if llm is None:
    sys.exit(1)

try:
    reply = llm.invoke("Reply with the single word: ready")
    print("\nConnected. Model replied:", str(reply.content).strip()[:60])
except Exception as err:
    print(f"\nThe model could not be reached: {type(err).__name__}: {str(err)[:300]}")
    print("Common causes: wrong or expired key, model name retired, no internet, free-tier limit reached.")
    sys.exit(1)
