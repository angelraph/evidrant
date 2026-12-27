"""Checks the OpenAI key without showing it and without spending anything.

    python -m bench.check_key
"""
import os
import sys
from pathlib import Path

import openai
from dotenv import load_dotenv

from evidrant.agents.model import MODEL

if __name__ == "__main__":
    load_dotenv(Path(__file__).parent.parent / ".env")
    key = os.environ.get("OPENAI_API_KEY", "")
    print("key present:", bool(key), "| looks right:", key.startswith("sk-") and " " not in key)
    if not key:
        sys.exit(1)
    try:
        print("model available:", openai.OpenAI(timeout=20).models.retrieve(MODEL).id)
    except openai.APIStatusError as e:
        print("refused:", e.status_code, e.code)
        sys.exit(1)
    except openai.APIConnectionError:
        print("could not reach OpenAI")
        sys.exit(1)
