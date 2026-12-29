"""How often does the blind test find what was hidden, and how small a change can it see? Free: fixed rules, no AI.

    python -m bench.blind --tests 300

Uses the same random draw as "Surprise me" on the website. These seeds were never used to tune anything.
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from evidrant import blind
from evidrant.agents.rules import RuleTeam
from evidrant.dataset import Comparison
from evidrant.engine import Engine, fold
from evidrant.events import Store
from evidrant.practice import A, B
from evidrant.skeptic import blind_spots

BANDS = ((5, 9), (10, 14), (15, 19), (20, 30))


def one(seed: int) -> dict:
    r = blind.Recipe(seed=seed, hidden=blind.surprise(np.random.default_rng([seed, 9])))
    cmp, store = Comparison(blind.build(r), A, B), Store()
    rep = Engine(store, cmp, RuleTeam()).run("r")
    s = blind.score(r, rep)
    limit = {g["key"]: g["percent"] for g in blind_spots(cmp, fold(store.events("r"))[0].accepted)}
    return {"seed": seed, "adds_up": sum(c["cents"] for c in rep["causes"]) + rep["unexplained"] == rep["change"],
            "hidden": [{**h, "percent": getattr(x, "percent", None), "kind": x.kind, "smallest_visible": limit.get(h["key"])} for h, x in zip(s["hidden"], r.hidden)],
            "wrong": [{"key": a["key"], "grade": a["grade"]} for a in s["also"] if not a["real"]]}


def summary(rows: list[dict]) -> dict:
    hidden = [h for r in rows for h in r["hidden"]]
    rate = lambda hs: {"found": sum(h["found"] for h in hs), "hidden": len(hs)}
    hit = [h for h in hidden if h["found"]]
    return {"tests": len(rows), "totals_exact": all(r["adds_up"] for r in rows), **rate(hidden),
            "amount_error_when_found": round(sum(abs(h["cents"] - h["true_cents"]) for h in hit) / sum(abs(h["true_cents"]) for h in hit), 4),
            "by_size": {f"{a}-{b}%": rate([h for h in hidden if h["percent"] and a <= abs(h["percent"]) <= b]) for a, b in BANDS},
            "by_kind": {k: rate([h for h in hidden if h["kind"] == k]) for k in ("price", "volume", "closed", "rain")},
            "missed_and_not_warned": sum(not h["found"] and abs(h["percent"] or 100) > (h["smallest_visible"] or 0) for h in hidden),
            "wrong_causes": sum(len(r["wrong"]) for r in rows), "tests_with_a_wrong_cause": sum(bool(r["wrong"]) for r in rows),
            "wrong_called_proven": sum(w["grade"] == "supported" for r in rows for w in r["wrong"]),
            "nothing_hidden": sum(not r["hidden"] for r in rows), "nothing_hidden_and_a_wrong_cause": sum(bool(r["wrong"]) for r in rows if not r["hidden"])}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--tests", type=int, default=300)
    a.add_argument("--first", type=int, default=50_000)
    a.add_argument("--name", default="blind")
    o = a.parse_args()
    t = time.time()
    with ProcessPoolExecutor(3) as pool:
        rows = list(pool.map(one, range(o.first, o.first + o.tests), chunksize=5))
    res = {"recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "agents": "fixed rules, no AI",
           "data": f"made-up shops, seeds {o.first} to {o.first + o.tests - 1}", "summary": summary(rows), "runs": rows}
    p = Path(__file__).parent / "results" / f"{o.name}.json"
    p.write_text(json.dumps(res, separators=(",", ":")) + "\n", encoding="utf-8")
    print(json.dumps(res["summary"], indent=1), f"\n{time.time() - t:.0f}s")


if __name__ == "__main__":
    main()