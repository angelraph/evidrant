"""Runs an investigation. Every step is saved before the next begins, so any run can be resumed."""
from __future__ import annotations

from itertools import combinations
from typing import Callable, Iterator

from .agents.base import AgentFailure, Brief, Team
from .agents.rules import RuleTeam
from .claims import parse_claim
from .dataset import Comparison
from .events import Store
from .ledger import settle
from .scheduler import Choice, State, choose
from .skeptic import Verdict, review

NAMES = {"calendar": "Calendar", "quality": "Data Quality", "price": "Price", "demand": "Demand", "mix": "Mix"}


class Engine:
    def __init__(self, store: Store, cmp: Comparison, team: Team, *, max_usd: float = 1.0,
                 scheduler: Callable[..., Choice] = choose):
        self.store, self.cmp, self.team, self.max_usd, self.scheduler = store, cmp, team, max_usd, scheduler
        self.backup = RuleTeam()

    def steps(self, run: str) -> Iterator[dict]:
        """Each new step, handed over as soon as it is saved. Starts from whatever the log already holds."""
        log = self.store.events(run)
        if not log:
            c = self.cmp
            log.append(self.store.append(run, "started", {"before": c.total_a, "after": c.total_b, "change": c.delta}))
            yield log[-1]
        while log[-1]["type"] != "stopped":
            log.append(self.store.append(run, *self._next(log)))
            yield log[-1]

    def run(self, run: str, should_pause: Callable[[], bool] = lambda: False) -> dict:
        if not should_pause():
            for _ in self.steps(run):
                if should_pause():
                    break
        return report(self.cmp, self.store.events(run))

    def _next(self, log: list[dict]) -> tuple[str, dict]:
        st, refused = fold(log)
        task = next((e for e in reversed(log) if e["type"] in ("assigned", "round_done")), None)
        s = settle(self.cmp, st.accepted)
        if task is None or task["type"] == "round_done":
            c = self.scheduler(self.cmp, s, st, max_usd=self.max_usd)
            if c.agent is None:
                return "stopped", {"why": c.stop, "scores": c.scores}
            return "assigned", {"agent": c.agent, "name": NAMES[c.agent], "lever": c.lever, "target": c.target_cents, "scores": c.scores}
        since = [e for e in log if e["seq"] > task["seq"]]
        a = task["data"]
        found = next((e["data"] for e in since if e["type"] == "found"), None)
        if found is None:
            brief = Brief(a["agent"], a["lever"], self.cmp, s, st.accepted, refused)
            failed = next((e for e in since if e["type"] == "agent_failed"), None)
            try:
                f = (self.backup if failed else self.team).investigate(brief)
            except AgentFailure as e:
                return "agent_failed", {"agent": a["agent"], "kind": e.kind, "message": str(e), "usage": dict(e.usage)}
            return "found", {"agent": a["agent"], "claims": [c.model_dump(mode="json") for c in f.claims], "note": f.note,
                             "by": f.by, "steps": f.steps, "usage": f.usage}
        judged = [e for e in since if e["type"] == "judged"]
        if len(judged) < len(found["claims"]):
            claim = parse_claim(found["claims"][len(judged)])
            v = review(self.cmp, st.accepted, claim)
            usage: dict = {}
            if v.grade != "rejected":
                try:
                    claim, v, usage = self.team.challenge(claim, v)
                except AgentFailure as e:
                    # The code checks still stand. The missing second opinion is recorded and shown.
                    usage = dict(e.usage)
                    if v.grade == "supported" and claim.kind not in ("calendar", "missing_days"):
                        v = v.model_copy(update={"checks": {**v.checks, "second_opinion": "unavailable"}})
            amounts = settle(self.cmp, [*st.accepted, claim]) if v.grade != "rejected" else s
            return "judged", {"agent": a["agent"], "key": claim.key(), "claim": claim.model_dump(mode="json"), "verdict": v.model_dump(),
                              "usage": usage, "amounts": amounts.amounts, "unexplained": amounts.unexplained}
        return "round_done", {"agent": a["agent"], "progress": any(e["data"]["verdict"]["grade"] != "rejected" for e in judged)}


def fold(log: list[dict]) -> tuple[State, list[str]]:
    st, refused = State(), []
    for e in log:
        d = e["data"]
        st.usd += (d.get("usage") or {}).get("usd", 0.0)
        if e["type"] == "assigned":
            st.rounds += 1
            st.tried[d["agent"]] = st.tried.get(d["agent"], 0) + 1
        elif e["type"] == "judged":
            if d["verdict"]["grade"] == "rejected":
                st.refused.add(d["key"])
                refused.append(f"{d['key']} | {d['verdict']['how_we_know']}")
            else:
                st.accepted.append(parse_claim(d["claim"]))
                st.grades[d["key"]] = d["verdict"]["grade"]
        elif e["type"] == "round_done":
            if d["progress"]:
                st.resting = set()
            else:
                st.resting = st.resting | {d["agent"]}
    return st, refused


WHY = {"explained": "Less than 5% of the change is left.", "no_leads": "No agent has a lead worth following.",
       "budget": "The limit for this investigation was reached.", "full": "The breakdown holds the maximum of six causes."}


def report(cmp: Comparison, log: list[dict], removed: frozenset[str] = frozenset()) -> dict:
    """Rebuilt from the log and re-measured, so rejecting a cause redistributes the total correctly."""
    st, _ = fold(log)
    keep = [c for c in st.accepted if c.key() not in removed]
    s = settle(cmp, keep)
    verdicts = {e["data"]["key"]: e["data"] for e in log if e["type"] == "judged" and e["data"]["verdict"]["grade"] != "rejected"}
    causes = [{"key": c.key(), "kind": c.kind, "title": c.title, "cents": s.amounts[c.key()], **verdicts[c.key()]["verdict"],
               "agent": NAMES[verdicts[c.key()]["agent"]]} for c in keep]
    causes.sort(key=lambda c: (c["grade"] != "supported", -abs(c["cents"])))
    end = log[-1]["data"] if log and log[-1]["type"] == "stopped" else None
    by = sorted({e["data"]["by"] for e in log if e["type"] == "found" and e["data"]["agent"] != "calendar"})
    total = lambda g: sum(c["cents"] for c in causes if c["grade"] == g)
    return {"before": cmp.total_a, "after": cmp.total_b, "change": cmp.delta, "causes": causes,
            "supported": total("supported"), "located": total("located"), "unexplained": s.unexplained,
            "stopped": end and (f"You rejected {len(removed)} cause{'s' if len(removed) > 1 else ''}, so more is unexplained or shared differently." if removed else WHY[end["why"]]), "by": by, "usd": round(st.usd, 4), "rounds": st.rounds,
            "removed": sorted(removed)}


def variants(cmp: Comparison, log: list[dict]) -> dict[str, dict]:
    """Every answer the reader can reach by rejecting causes (64 at most), so the page can change instantly."""
    keys = [c["key"] for c in report(cmp, log)["causes"]]
    out = {}
    for n in range(1, len(keys) + 1):
        for gone in combinations(sorted(keys), n):
            r = report(cmp, log, frozenset(gone))
            out["|".join(gone)] = {"cents": {c["key"]: c["cents"] for c in r["causes"]}, "supported": r["supported"], "located": r["located"],
                                   "unexplained": r["unexplained"], "stopped": r["stopped"]}
    return out
