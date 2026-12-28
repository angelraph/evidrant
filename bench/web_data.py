"""Writes the small data files the website is built with. Free, no AI.

    python -m bench.web_data

- web/src/data/daily.json   real revenue per day for the moving picture on the first page
- web/src/data/first.json   the January example, worked out by fixed rules, so the first page is never empty
- web/src/data/agents.json  what each agent may do, with its own words from the recorded taxi run
- web/src/data/bench.json   the summary of bench/results/rules.json
- web/src/data/blind.json   the summary of bench/results/blind.json
- web/src/data/examples.json  the answers of the recorded AI runs, for the Examples page
- web/public/saved/*.json   the recorded AI runs, with the answers for rejecting causes added
"""
import json
from pathlib import Path

from evidrant import words
from evidrant.agents.rules import RuleTeam
from evidrant.agents.tools import SCOPE, TOOLS
from evidrant.api import example
from evidrant.dataset import Comparison
from evidrant.engine import Engine, report, variants
from evidrant.events import Store

ROOT = Path(__file__).parent.parent
SRC, SAVED = ROOT / "web" / "src" / "data", ROOT / "web" / "public" / "saved"


def first() -> dict:
    ds, a, b = example("taxi")
    cmp, store = Comparison(ds, a, b), Store()
    r = Engine(store, cmp, RuleTeam()).run("r")
    ev = store.events("r")
    for e in ev:
        e["at"] = 0       # The time would change the file on every build.
    return {"config": {"source": "taxi", "name": ds.name, "note": ds.note, "ai": False, "a": [str(a.start), str(a.end)], "b": [str(b.start), str(b.end)]},
            "events": [{**e, "text": words.sentence(e)} for e in ev], "report": {**r, "headline": words.headline(r)}, "variants": variants(cmp, ev)}


def daily() -> dict:
    d = example("taxi")[0].daily()
    return {"start": str(d.index[0].date()), "cents": [int(x) for x in d["cents"]], "trips": [int(x) for x in d["n"]]}


JOBS = {
    "price": ("Price", "Finds where the average amount per sale moved, and whether a recorded fee changed.", "A price change or a recorded fee"),
    "demand": ("Demand", "Checks whether something outside the business, such as weather, changed how much was sold.", "An outside factor"),
    "mix": ("Mix", "Finds which groups sold more or less, and groups that appeared or vanished. It shows where, not why.", "A rise or fall in a group's sales"),
    "quality": ("Data Quality", "Looks for days with no records and for days far outside the normal range.", "Missing days or unusual days"),
}


def agents() -> list[dict]:
    log = json.loads((ROOT / "recordings" / "new-york-taxis.json").read_text(encoding="utf-8"))["events"]
    note = lambda a: next(e["data"]["note"] for e in log if e["type"] == "found" and e["data"]["agent"] == a and e["data"]["note"])
    out = [{"id": a, "name": n, "job": job, "tools": " ".join(TOOLS[t][1] for t in SCOPE[a]), "claims": claims, "by": "OpenAI when AI is on, otherwise fixed rules", "said": note(a)}
           for a, (n, job, claims) in JOBS.items()]
    out.insert(0, {"id": "calendar", "name": "Calendar", "job": "Counts whether one period had more busy or quiet weekdays than the other.", "tools": "The calendar.",
                   "claims": "Different calendar days", "by": "Fixed rules, always. Counting days needs no AI", "said": ""})
    doubt = next(e["data"]["verdict"]["would_change_our_mind"] for e in log if e["type"] == "judged" and e["data"]["key"].startswith("price:") and e["data"]["verdict"]["grade"] == "supported")
    return [*out, {"id": "skeptic", "name": "Skeptic", "job": "Challenges every claim. Code runs the tests first. The Skeptic then checks that the wording says no more than the evidence shows.",
                   "tools": "The claim and its test results. It never sees why the agent proposed it.", "claims": "Nothing. It can soften a claim or lower its grade, but never raise one",
                   "by": "Code tests always, plus OpenAI when AI is on", "said": doubt}]


def bench(name: str = "rules") -> dict:
    return json.loads((ROOT / "bench" / "results" / f"{name}.json").read_text(encoding="utf-8"))["summary"]


def examples() -> dict:
    out = {}
    for which, name in (("taxi", "new-york-taxis"), ("practice", "practice-shop")):
        r = json.loads((ROOT / "recordings" / f"{name}.json").read_text(encoding="utf-8"))["report"]
        out[which] = {"causes": [{"key": c["key"], "label": c["title"], "cents": c["cents"]} for c in r["causes"]], "unexplained": r["unexplained"], "change": r["change"]}
    return out


def saved(p: Path, which: str) -> dict:
    d = json.loads(p.read_text(encoding="utf-8"))
    cmp = Comparison(*example(which))
    again = report(cmp, d["events"])
    assert again["causes"] == d["report"]["causes"] and again["unexplained"] == d["report"]["unexplained"], f"{p.name} no longer matches the ledger"
    return {**d, "variants": variants(cmp, d["events"])}


if __name__ == "__main__":
    SRC.mkdir(parents=True, exist_ok=True)
    SAVED.mkdir(parents=True, exist_ok=True)
    out = {SRC / "daily.json": daily(), SRC / "first.json": first(), SRC / "agents.json": agents(), SRC / "bench.json": bench(), SRC / "blind.json": bench("blind"), SRC / "examples.json": examples()}
    out |= {SAVED / n: saved(ROOT / "recordings" / n, w) for n, w in (("new-york-taxis.json", "taxi"), ("practice-shop.json", "practice"))}
    for p, d in out.items():
        p.write_text(json.dumps(d, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
        print(p.relative_to(ROOT), p.stat().st_size // 1024, "KB")
