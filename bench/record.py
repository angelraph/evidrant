"""Runs an example for real and saves it exactly as it happened, so it can be shown when AI is unavailable.

    python -m bench.record taxi       # or: practice. Uses OpenAI, costs money

Every step is kept in var/recordings.db. Running this again resumes or re-exports the same run and never pays twice.
Delete that file to record a new run.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from evidrant import words
from evidrant.agents.base import Team
from evidrant.api import example
from evidrant.dataset import Comparison
from evidrant.engine import Engine, variants
from evidrant.events import Store

ROOT = Path(__file__).parent.parent
FILES = {"practice": "practice-shop.json", "taxi": "new-york-taxis.json"}
MAX_USD = 0.15      # No new round starts after this much.


def record(which: str, team: Team, db: Path, out: Path) -> dict:
    (ds, A, B), store = example(which), Store(db)
    cmp = Comparison(ds, A, B)
    if store.config(which) is None:
        store.create(which, {})
    r = Engine(store, cmp, team, max_usd=MAX_USD).run(which)
    log = store.events(which)
    out.write_text(json.dumps({
        "title": f"{ds.name}, {A.start:%B %Y} against {B.start:%B %Y}",
        "recorded_at": datetime.fromtimestamp(log[0]["at"], timezone.utc).date().isoformat(), "by": r["by"],
        "config": {"source": "recording", "name": ds.name, "note": ds.note, "ai": True, "a": [str(A.start), str(A.end)], "b": [str(B.start), str(B.end)]},
        "events": [{**e, "text": words.sentence(e)} for e in log], "report": {**r, "headline": words.headline(r)}, "variants": variants(cmp, log)}, indent=1), encoding="utf-8")
    return r


if __name__ == "__main__":
    from evidrant.agents.model import ModelTeam
    load_dotenv(ROOT / ".env")
    which = sys.argv[1]
    r = record(which, ModelTeam(), ROOT / "var" / "recordings.db", ROOT / "recordings" / FILES[which])
    print(FILES[which], "cost $%.4f" % r["usd"], r["by"])
