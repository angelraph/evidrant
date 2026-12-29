"""Read-only tools. Each agent is given only the ones on its own list; anything else is refused."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..skeptic import activity_luck, day_scores
from .base import Brief

COLUMN = {"type": "object", "properties": {"column": {"type": "string", "description": "A grouping column from the brief."}},
          "required": ["column"], "additionalProperties": False}
NOTHING = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}


def _clip(v) -> str:
    return str(v)[:60]


def _groups(b: Brief, column: str, limit: int = 12):
    if column not in b.cmp.ds.dims:
        raise ValueError(f"No column '{column}'. Choose from {b.cmp.ds.dims}.")
    cells = b.settlement.gap_cells[b.lever]
    vals = b.cmp.segments[column]
    order = pd.Series(np.abs(cells)).groupby(vals).sum().sort_values(ascending=False).index[:limit]
    return [(v, (vals == v).to_numpy(), cells) for v in order]


def price_table(b: Brief, column: str) -> list[dict]:
    c, out = b.cmp, []
    for v, m, g in _groups(b, column):
        r = m & c.regular
        if not r.any():
            continue
        pa, pb = c.c_a[r].sum() / c.n_a[r].sum(), c.c_b[r].sum() / c.n_b[r].sum()
        out.append({"value": _clip(v), "average_before": round(pa / 100, 2), "average_after": round(pb / 100, 2),
                    "change": round((pb - pa) / 100, 2), "change_percent": round(100 * (pb / pa - 1), 1),
                    "unexplained_here": round(float(g[m].sum()) / 100)})
    return out


def recorded_fee(b: Brief) -> dict:
    c = b.cmp
    if not c.ds.fee_name:
        return {"fee": None, "note": "This data records no separate fee."}
    rows = c.ds.rows
    avg = lambda p: round(float(rows.loc[rows["date"].isin(p.days), "fee"].sum() / rows.loc[rows["date"].isin(p.days), "n"].sum()) / 100, 3)
    first = rows.loc[rows["fee"] > 0, "date"].min()
    return {"fee": _clip(c.ds.fee_name), "average_per_item_before": avg(c.a), "average_per_item_after": avg(c.b),
            "first_seen": None if pd.isna(first) else str(first.date())}


def activity_table(b: Brief, column: str) -> list[dict]:
    c = b.cmp
    return [{"value": _clip(v), "per_day_before": round(float(c.n_a[m].sum() / c.obs_a.sum()), 1),
             "per_day_after": round(float(c.n_b[m].sum() / c.obs_b.sum()), 1),
             "unexplained_here": round(float(g[m].sum()) / 100),
             "chance_it_is_luck": round(activity_luck(c, b.accepted, {column: v})[0], 3)} for v, m, g in _groups(b, column)]


def one_sided_groups(b: Brief) -> list[dict]:
    c = b.cmp
    idx = np.flatnonzero(~c.regular)
    idx = idx[np.argsort(-np.abs(c.c_b - c.c_a)[idx])][:12]
    return [{**{d: _clip(c.segments[d].iloc[i]) for d in c.ds.dims}, "before": round(c.c_a[i] / 100), "after": round(c.c_b[i] / 100)} for i in idx]


def outside_factors(b: Brief) -> list[dict]:
    d, c, out = b.cmp.ds.drivers, b.cmp, []
    n = np.log(c.ds.daily()["n"].clip(lower=1).astype(float))
    n = n[~n.index.isin(c.b.days)]
    n = n - n.groupby([n.index.to_period("M"), n.index.day_of_week]).transform("mean")
    for name in d.columns:
        s = d[name].reindex(n.index)
        s = s - s.groupby([s.index.to_period("M"), s.index.day_of_week]).transform("mean")
        out.append({"factor": name, "average_before": round(float(d[name].reindex(c.a.days).mean()), 2),
                    "average_after": round(float(d[name].reindex(c.b.days).mean()), 2),
                    "link_with_activity_on_other_days": round(float(s.corr(n)), 3)})
    return out


def coverage(b: Brief) -> dict:
    seen = set(b.cmp.ds.daily().index)
    return {k: [str(x.date()) for x in p.days if x not in seen][:31] for k, p in (("missing_before", b.cmp.a), ("missing_after", b.cmp.b))}


def odd_days(b: Brief) -> list[dict]:
    z = day_scores(b.cmp)
    z = z[z.index.isin(b.cmp.a.days.union(b.cmp.b.days))]
    return [{"date": str(d.date()), "direction": "busier" if z[d] > 0 else "quieter", "unusualness": round(abs(float(z[d])), 1)}
            for d in z.abs().sort_values(ascending=False).index[:6]]


TOOLS = {
    "price_table": (price_table, "Average amount per item before and after, for each value of one column.", COLUMN),
    "recorded_fee": (recorded_fee, "A fee the records list separately and that is included in the amount, before and after.", NOTHING),
    "activity_table": (activity_table, "Items per day before and after, for each value of one column, and the chance that ordinary ups and downs explain it.", COLUMN),
    "one_sided_groups": (one_sided_groups, "Groups that exist in only one of the two periods.", NOTHING),
    "outside_factors": (outside_factors, "Outside factors with their averages and their link with activity on other days.", NOTHING),
    "coverage": (coverage, "Days with no records at all in each period.", NOTHING),
    "odd_days": (odd_days, "The most unusual days compared with a typical same weekday.", NOTHING),
}
SCOPE = {"price": ["price_table", "recorded_fee"], "demand": ["outside_factors"], "mix": ["activity_table", "one_sided_groups"], "quality": ["coverage", "odd_days"]}
KINDS = {"price": ["price", "charge"], "demand": ["driver"], "mix": ["volume", "entry_exit"], "quality": ["missing_days", "event"], "calendar": ["calendar"]}


def run_tool(b: Brief, name: str, args: dict):
    if name not in SCOPE.get(b.agent, []):
        raise PermissionError(f"The {b.agent} agent may not use '{name}'.")
    return TOOLS[name][0](b, **args)
