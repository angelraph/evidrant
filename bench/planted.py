"""Does Evidrant find causes we planted, and does it stay quiet when there are none?

    python -m bench.planted --seeds 12

The Skeptic's limits were tuned on seeds 0 to 5. Published results use seeds 100 and up, which were not used for tuning.

Uses made-up data, because real data has no known right answer. No AI is called unless --ai is given.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from evidrant.agents.rules import RuleTeam
from evidrant.dataset import Comparison
from evidrant.engine import Engine
from evidrant.events import Store
from evidrant.practice import A, B, CHANNELS, REGIONS, WEEKDAY, practice
from evidrant.scheduler import choose, round_robin

CLOSED, FEE, RAIN, PARTNER = date(2026, 3, 12), 1.5, -0.02, 0.6
PRICE = {"Web": 24.0, "Store": 31.0, "Partner": 19.0}


def truth(ds) -> dict[str, float]:
    """The right split, from the recipe that made the data (before random noise), in cents."""
    keys = ["calendar", "driver:rain_mm", "missing_days", "price:channel=Web", "volume:channel=Partner"]
    rain = ds.drivers["rain_mm"]
    wet = [float(np.exp(RAIN * rain.reindex(p.days)).mean()) for p in (A, B)]
    days = [np.bincount(p.days.day_of_week, minlength=7).astype(float) for p in (A, B)]
    shut = np.eye(7)[CLOSED.weekday()]

    def value(on: set[str]) -> float:
        d = days["calendar" in on]
        if "missing_days" in on:
            d = d * (1 - shut / days[1])
        per = sum(CHANNELS[c] * (PARTNER if c == "Partner" and "volume:channel=Partner" in on else 1)
                  * (PRICE[c] + (FEE if c == "Web" and "price:channel=Web" in on else 0)) for c in CHANNELS) * sum(REGIONS.values())
        return 100 * per * float((d * WEEKDAY).sum()) * wet["driver:rain_mm" in on]
    from math import factorial as f
    n, out = len(keys), {}
    for i, k in enumerate(keys):
        t = 0.0
        for s in range(1 << n):
            if not s >> i & 1:
                on = {keys[j] for j in range(n) if s >> j & 1}
                z = len(on)
                t += f(z) * f(n - z - 1) / f(n) * (value(on | {k}) - value(on))
        out[k] = t
    return out


def one(job):
    seed, scenario, sched, ai = job
    planted = scenario == "planted"
    ds = practice(seed, wet=planted, **({} if planted else {"fee": 0.0, "partner": 1.0, "closed": ()}))
    cmp, store = Comparison(ds, A, B), Store()
    store.create("r", {})
    team = RuleTeam()
    if ai:
        from evidrant.agents.claude import ClaudeTeam
        team = ClaudeTeam()
    r = Engine(store, cmp, team, scheduler=choose if sched == "remainder" else round_robin).run("r")
    got = {c["key"]: c for c in r["causes"]}
    want = truth(ds) if planted else {}
    # Rain truly affects sales in every made-up dataset, so naming it is correct even when nothing else is planted.
    expected = set(want) | {"calendar", "driver:rain_mm"}
    return {"seed": seed, "scenario": scenario, "scheduler": sched, "rounds": r["rounds"], "usd": r["usd"],
            "adds_up": sum(c["cents"] for c in r["causes"]) + r["unexplained"] == r["change"],
            "found": sorted(set(got) & set(want)), "false": sorted(f"{k} ({got[k]['grade']})" for k in set(got) - expected),
            "error_cents": {k: round(abs((got[k]["cents"] if k in got else 0) - v)) for k, v in want.items()},
            "true_size_cents": round(sum(abs(v) for v in want.values())), "change_cents": r["change"], "unexplained_cents": r["unexplained"]}


def summary(rows):
    out = {}
    for s in ("remainder", "round_robin"):
        p = [r for r in rows if r["scheduler"] == s and r["scenario"] == "planted"]
        q = [r for r in rows if r["scheduler"] == s and r["scenario"] == "nothing"]
        if not p:
            continue
        out[s] = {"totals_exact": all(r["adds_up"] for r in p + q), "planted_found": f"{sum(len(r['found']) for r in p)} of {5 * len(p)}",
                  "amount_error": round(sum(sum(r["error_cents"].values()) for r in p) / sum(r["true_size_cents"] for r in p), 4),
                  "false_causes_when_planted": sum(len(r["false"]) for r in p), "false_causes_when_nothing_happened": sum(len(r["false"]) for r in q),
                  "false_called_proven": sum("(supported)" in f for r in p + q for f in r["false"]),
                  "datasets": len(p) + len(q), "agent_turns": sum(r["rounds"] for r in p + q), "usd": round(sum(r["usd"] for r in p + q), 4)}
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--seeds", type=int, default=12)
    a.add_argument("--first", type=int, default=100)
    a.add_argument("--name", default="rules")
    a.add_argument("--ai", action="store_true", help="Use Claude. This costs money.")
    o = a.parse_args()
    jobs = [(s, k, m, o.ai) for s in range(o.first, o.first + o.seeds) for k in ("planted", "nothing") for m in ("remainder", "round_robin")]
    t = time.time()
    with ProcessPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
        rows = list(pool.map(one, jobs))
    res = {"recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "agents": "claude" if o.ai else "fixed rules, no AI",
           "data": "made-up, seeds %d to %d" % (o.first, o.first + o.seeds - 1), "summary": summary(rows), "runs": rows}
    p = Path(__file__).parent / "results" / f"{o.name}.json"
    p.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res["summary"], indent=1), f"\n{time.time() - t:.0f}s", p)
    print([f for r in rows for f in r["false"]])


if __name__ == "__main__":
    main()
