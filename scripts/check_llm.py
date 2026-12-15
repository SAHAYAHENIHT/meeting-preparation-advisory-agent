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
    if "NotFound" in type(err).__name__ or "not found" in str(err).lower():
        print("\nThe model name is not available to your key. Models your key can use for chat:")
        try:
            from google import genai
            key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
            for m in genai.Client(api_key=key).models.list():
                actions = getattr(m, "supported_actions", None) or []
                if "generateContent" in actions:
                    print("   ", str(m.name).replace("models/", ""))
            print('\nPick one and set:  $env:MEETING_AGENT_LLM = "google_genai:<name from the list>"')
        except Exception as err2:
            print(f"Could not list the models ({type(err2).__name__}). See Google AI Studio for the current model names.")
    sys.exit(1)
