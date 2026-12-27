"""Runs the example for real and saves it exactly as it happened, so it can be shown when AI is unavailable.

    python -m bench.record taxi       # or: practice. Uses OpenAI, costs money
"""
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from evidrant import words
from evidrant.agents.model import ModelTeam
from evidrant.dataset import Comparison
from evidrant.engine import Engine
from evidrant.events import Store
from evidrant.api import example

if __name__ == "__main__":
    load_dotenv(Path(__file__).parent.parent / ".env")
    which = sys.argv[1]
    (ds, A, B), store, run = example(which), Store(), uuid.uuid4().hex
    store.create(run, {})
    r = Engine(store, Comparison(ds, A, B), ModelTeam()).run(run)
    out = {"title": f"{ds.name}, {A.start:%B %Y} against {B.start:%B %Y}", "recorded_at": datetime.now(timezone.utc).date().isoformat(), "by": r["by"],
           "config": {"source": "recording", "name": ds.name, "note": ds.note, "ai": True, "a": [str(A.start), str(A.end)], "b": [str(B.start), str(B.end)]},
           "events": [{**e, "text": words.sentence(e)} for e in store.events(run)], "report": {**r, "headline": words.headline(r)}}
    p = Path(__file__).parent.parent / "recordings" / {"practice": "practice-shop.json", "taxi": "new-york-taxis.json"}[which]
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(p, "cost $%.4f" % r["usd"], r["by"])
