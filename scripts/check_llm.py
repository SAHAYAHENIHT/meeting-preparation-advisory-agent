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
print("A provider API key is set:", any(os.environ.get(k) for k in ("XAI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY")))

llm, status = llm_layer.get_llm()
print("\nStatus:", status)
if llm is None:
    sys.exit(1)

try:
    reply = llm.invoke("Reply with the single word: ready")
    print("\nConnected. Model replied:", llm_layer.reply_text(reply)[:60])
except Exception as err:
    print(f"\nThe model could not be reached: {type(err).__name__}: {str(err)[:300]}")
    print("Common causes: wrong or expired key, model name retired, no internet, free-tier limit reached.")
    spec = os.environ.get("MEETING_AGENT_LLM", "")
    if spec.startswith("groq") and os.environ.get("GROQ_API_KEY"):
        print("\nModels your Groq key can use (pick one chat model):")
        try:
            import json
            import urllib.request
            req = urllib.request.Request("https://api.groq.com/openai/v1/models",
                                         headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"], "User-Agent": "meeting-agent-check/1.0"})
            for m in sorted(x["id"] for x in json.load(urllib.request.urlopen(req, timeout=20))["data"]):
                print("   ", m)
            print('\nThen set:  $env:MEETING_AGENT_LLM = "groq:<name from the list>"')
        except Exception as err2:
            print(f"Could not list the models ({type(err2).__name__}). See https://console.groq.com/docs/models")
    else:
        print("Check the exact model name in your provider's documentation.")
    sys.exit(1)
