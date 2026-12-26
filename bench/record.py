"""Runs the example for real and saves it exactly as it happened, so it can be shown when AI is unavailable.

    python -m bench.record            # uses OpenAI, costs money
"""
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from evidrant import words
from evidrant.agents.model import ModelTeam
from evidrant.dataset import Comparison
from evidrant.engine import Engine
from evidrant.events import Store
from evidrant.practice import A, B, practice

if __name__ == "__main__":
    load_dotenv(Path(__file__).parent.parent / ".env")
    ds, store, run = practice(), Store(), uuid.uuid4().hex
    store.create(run, {})
    r = Engine(store, Comparison(ds, A, B), ModelTeam()).run(run)
    out = {"title": "Practice shop, March 2025 against March 2026", "recorded_at": datetime.now(timezone.utc).date().isoformat(), "by": r["by"],
           "config": {"source": "recording", "name": ds.name, "note": ds.note, "ai": True, "a": [str(A.start), str(A.end)], "b": [str(B.start), str(B.end)]},
           "events": [{**e, "text": words.sentence(e)} for e in store.events(run)], "report": {**r, "headline": words.headline(r)}}
    p = Path(__file__).parent.parent / "recordings" / "practice-shop.json"
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(p, "cost $%.4f" % r["usd"], r["by"])
