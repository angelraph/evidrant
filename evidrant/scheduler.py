"""Who works next, and when to stop. The unexplained remainder decides both. No AI in this file."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .claims import Claim, filter_key
from .dataset import Comparison
from .ledger import MAX_CLAIMS, Settlement
from .skeptic import ACTIVITY_LUCK, activity_leads

AGENTS = ("calendar", "quality", "price", "demand", "mix")
WORTH_CHASING = 0.05   # of the total change
MAX_ROUNDS = 16


@dataclass
class State:
    accepted: list[Claim] = field(default_factory=list)
    grades: dict[str, str] = field(default_factory=dict)
    rounds: int = 0
    resting: set[str] = field(default_factory=set)   # tried since the ledger last changed, found nothing
    refused: set[str] = field(default_factory=set)
    tried: dict[str, int] = field(default_factory=dict)
    usd: float = 0.0


@dataclass
class Choice:
    agent: str | None
    lever: str = ""
    target_cents: int = 0
    scores: dict[str, float] = field(default_factory=dict)
    stop: str = ""


def visible_gap(cmp: Comparison, cells: np.ndarray) -> float:
    """The size of a gap by its largest breakdown, so rises and falls that cancel are still seen."""
    best = abs(float(cells.sum()))
    for d in cmp.ds.dims:
        best = max(best, float(np.abs(np.bincount(cmp.segments[d].astype("category").cat.codes, weights=cells)).sum()))
    return best


def scores(cmp: Comparison, s: Settlement, st: State) -> dict[str, tuple[float, str]]:
    have = {c.key() for c in st.accepted}
    gap = {k: visible_gap(cmp, v) for k, v in s.gap_cells.items()}
    spare = [d for d in cmp.ds.drivers.columns if f"driver:{d}" not in have | st.refused]
    calendar = "calendar" not in have and bool((cmp.cal_a != cmp.cal_b).any())
    missing = "missing_days" not in have and bool((cmp.obs_a != cmp.cal_a).any() or (cmp.obs_b != cmp.cal_b).any())
    out = {
        "calendar": (gap["days"] if calendar else 0.0, "days"),
        "quality": max((gap["days"] * 0.95 if missing else 0.0, "days"), (0.0 if "event" in have else gap["volume"] * 0.3, "volume")),
        "price": (gap["price"], "price"),
        # A tested outside factor explains why. A location only says where. So factors go first.
        "demand": (gap["volume"] if spare else 0.0, "volume"),
        "mix": max((gap["volume"] * 0.6, "volume"), (gap["entry_exit"], "entry_exit")),
    }
    return {a: (0.0 if a in st.resting else v / (1 + 0.25 * st.tried.get(a, 0)), lever) for a, (v, lever) in out.items()}


def choose(cmp: Comparison, s: Settlement, st: State, *, max_usd: float) -> Choice:
    ranked = scores(cmp, s, st)
    flat = {a: round(v / cmp.scale, 4) for a, (v, _) in ranked.items()}
    if len(st.accepted) >= MAX_CLAIMS:
        return Choice(None, scores=flat, stop="full")
    if st.rounds >= MAX_ROUNDS or st.usd >= max_usd:
        return Choice(None, scores=flat, stop="budget")
    agent = max(AGENTS, key=lambda a: (ranked[a][0], -AGENTS.index(a)))
    v, lever = ranked[agent]
    if v / cmp.scale < WORTH_CHASING and "mix" not in st.resting:
        # Little is left in total, but a rise and a fall can hide each other. Ask whether any group is out of line.
        if any(p <= ACTIVITY_LUCK for p, w in activity_leads(cmp, st.accepted) if "volume:" + filter_key(w) not in st.refused):
            return Choice("mix", "volume", round(float(s.gap_cells["volume"].sum())), flat)
    if v / cmp.scale < WORTH_CHASING:
        done = abs(s.unexplained) / cmp.scale < WORTH_CHASING
        return Choice(None, scores=flat, stop="explained" if done else "no_leads")
    return Choice(agent, lever, round(float(s.gap_cells[lever].sum())), flat)


def round_robin(cmp: Comparison, s: Settlement, st: State, *, max_usd: float) -> Choice:
    """The same system without its key idea. Used only to measure what the scheduler is worth."""
    if len(st.accepted) >= MAX_CLAIMS:
        return Choice(None, stop="full")
    if st.rounds >= MAX_ROUNDS or st.usd >= max_usd:
        return Choice(None, stop="budget")
    left = [a for a in AGENTS if a not in st.resting]
    if not left:
        return Choice(None, stop="no_leads")
    agent = min(left, key=lambda a: (st.tried.get(a, 0), AGENTS.index(a)))
    lever = {"calendar": "days", "quality": "days", "price": "price"}.get(agent, "volume")
    return Choice(agent, lever, round(float(s.gap_cells[lever].sum())))
