"""Specialists that follow fixed rules. Used for calendar facts, as a safety net, and as a no-AI comparison."""
from __future__ import annotations

import re

from ..claims import (CalendarClaim, ChargeClaim, DriverClaim, EntryExitClaim, EventClaim, MissingDaysClaim, PriceClaim, VolumeClaim)
from ..skeptic import ACTIVITY_LUCK, ODD_DAY, activity_leads
from . import tools
from .base import Brief, Finding


def plain(name: str) -> str:
    """rain_mm -> rain (mm)"""
    return re.sub(r"_(mm|cm|c|f|km|pct|usd)$", lambda m: f" ({m[1]})", name.strip()).replace("_", " ")[:60]


class RuleTeam:
    def investigate(self, b: Brief) -> Finding:
        have = {c.key() for c in b.accepted} | {r.split(" | ")[0] for r in b.refused}
        claims = [c for c in getattr(self, b.agent)(b) if c.key() not in have][:1]
        return Finding(claims, "Found a candidate." if claims else "Found nothing new.", "rules")

    def challenge(self, claim, verdict):
        return claim, verdict, {}

    def calendar(self, b):
        return [CalendarClaim(title="Different calendar days", reason="The two periods hold a different set of weekdays.")]

    def quality(self, b):
        out = []
        cov = tools.coverage(b)
        if cov["missing_before"] or cov["missing_after"]:
            out.append(MissingDaysClaim(title="Days with no records", reason="Some days have no records."))
        odd = tuple(d["date"] for d in tools.odd_days(b) if d["unusualness"] >= ODD_DAY)[:5]
        if odd:
            out.append(EventClaim(title="Unusual days", reason="Activity was far from normal on these days.", dates=odd))
        return out

    def demand(self, b):
        fs = sorted(tools.outside_factors(b), key=lambda f: -abs(f["link_with_activity_on_other_days"] or 0))
        return [DriverClaim(title=f"{'Higher' if f['average_after'] > f['average_before'] else 'Lower'} {plain(f['factor'])}", reason="Linked with activity on other days.", driver=f["factor"]) for f in fs]

    def _spots(self, b, table):
        spots = []
        for d in b.cmp.ds.dims:
            g = table(b, d)
            total = sum(abs(x["unexplained_here"]) for x in g) or 1
            spots += [(abs(x["unexplained_here"]) / total * len(g) ** 0.5, abs(x["unexplained_here"]), d, x) for x in g]
        return [(d, x) for _, _, d, x in sorted(spots, key=lambda s: (-s[0], -s[1]))]

    def price(self, b):
        out = []
        f = tools.recorded_fee(b)
        if f["fee"] and f["average_per_item_before"] != f["average_per_item_after"]:
            up = f["average_per_item_after"] > f["average_per_item_before"]
            out.append(ChargeClaim(title=f"{'Higher' if f['average_per_item_before'] else 'New'} fee: {f['fee']}" if up else f"Lower fee: {f['fee']}",
                                   reason="The records list this fee separately."))
        out += [PriceClaim(title=f"Average price {'rose' if x['change'] > 0 else 'fell'} for {x['value']}", reason="Largest unexplained price gap.", mode="flat", where={d: x["value"]})
               for d, x in self._spots(b, tools.price_table)]
        return out + [PriceClaim(title="Average price changed overall", reason="Price gap spread everywhere.", mode="percent")]

    def mix(self, b):
        if b.lever == "entry_exit":
            return [EntryExitClaim(title="New or vanished groups", reason="Some groups exist in only one period.")]
        # Groups that history says are out of line come first, then the largest gaps.
        rows = {(d, x["value"]): x for d in b.cmp.ds.dims for x in tools.activity_table(b, d)}
        first = [(d, rows[d, v]) for p, w in activity_leads(b.cmp, b.accepted) if p <= ACTIVITY_LUCK for d, v in w.items() if (d, v) in rows]
        spots = first + [s for s in self._spots(b, tools.activity_table) if s not in first]
        out = [VolumeClaim(title=f"{'More' if x['unexplained_here'] > 0 else 'Less'} activity for {x['value']}", reason="Largest unexplained activity gap.", where={d: x["value"]})
               for d, x in spots]
        return out + [VolumeClaim(title="Activity changed overall", reason="Activity gap spread everywhere.")]
