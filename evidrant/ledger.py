"""The exact ledger. No AI in this file.

Order independence, by construction:
  1. Effects are measured from the full set of accepted claims in a fixed canonical order.
     A more specific claim owns its cells. Activity claims that only cross are fitted together;
     price claims never share a cell.
  2. Effects are then combined as a cooperative game, and exact Shapley values split any
     interaction between causes. They sum to the combined effect whatever order agents worked in.
  3. Everything is rounded to whole cents so that causes + unexplained == total change.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import factorial

import numpy as np
import pandas as pd

from .claims import (CalendarClaim, ChargeClaim, Claim, DriverClaim, EntryExitClaim, EventClaim, MissingDaysClaim,
                     PriceClaim, VolumeClaim)
from .dataset import Comparison

MAX_CLAIMS = 6


@dataclass
class Effect:
    days: np.ndarray | None = None     # multiplier per weekday
    volume: np.ndarray | None = None   # multiplier per cell
    price_mul: np.ndarray | None = None
    price_add: np.ndarray | None = None
    irregular: bool = False
    measured: float = 0.0              # the headline size: a ratio, or cents for a flat price change


@dataclass
class Settlement:
    amounts: dict[str, int]
    unexplained: int
    delta: int
    effects: dict[str, Effect]
    gaps: dict[str, float]             # what is left, by lever, in cents
    gap_cells: dict[str, np.ndarray]


def _own(cmp: Comparison, claims: list) -> dict[str, np.ndarray]:
    free, out = cmp.regular.copy(), {}
    for c in sorted(claims, key=lambda c: (-len(c.where), c.key())):
        m = cmp.mask(c.where) & free
        out[c.key()] = m
        free &= ~m
    return out


def _crossing(cmp: Comparison, claims: list[VolumeClaim], base: np.ndarray, seen: np.ndarray) -> dict[str, tuple[np.ndarray, float]]:
    """Activity factors for groups that may cross, such as Web and North: the cell they share gets both.
    A more specific claim still owns its cells outright. Fitted until every group's own total is matched."""
    masks = {}
    for c in sorted(claims, key=lambda c: c.key()):
        m = cmp.mask(c.where) & cmp.regular
        for d in claims:
            if len(d.where) > len(c.where) and c.where.items() <= d.where.items():
                m &= ~cmp.mask(d.where)
        masks[c.key()] = m
    f = dict.fromkeys(masks, 1.0)
    for _ in range(200):
        worst = 0.0
        for k, m in masks.items():
            now = base * np.prod([np.where(o, f[j], 1.0) for j, o in masks.items()], axis=0)
            have = float(now[m].sum())
            step = float(seen[m].sum()) / have if have > 0 else 1.0
            f[k] *= step
            worst = max(worst, abs(step - 1))
        if worst < 1e-10:
            break
    return {k: (m, f[k]) for k, m in masks.items()}


def fit_drivers(cmp: Comparison, names: list[str], drop: set[pd.Timestamp]) -> dict[str, float]:
    """How daily activity responds to outside factors, learned WITHOUT looking at period B."""
    y, x = driver_design(cmp, names, drop)
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    return dict(zip(names, beta))


def driver_design(cmp: Comparison, names: list[str], drop: set[pd.Timestamp]):
    key = ("design", tuple(names), frozenset(drop))
    if key not in cmp.memo:
        cmp.memo[key] = _driver_design(cmp, names, drop)
    return cmp.memo[key]


def _driver_design(cmp: Comparison, names: list[str], drop: set[pd.Timestamp]):
    n = cmp.ds.daily()["n"]
    n = n[n > 0]
    n = n[~n.index.isin(cmp.b.days) & ~n.index.isin(list(drop))]
    d = cmp.ds.drivers[names].reindex(n.index).dropna()
    n = np.log(n.reindex(d.index).astype(float))
    if len(n) < 56:
        raise ValueError("Needs at least 56 other days of history to learn from.")
    month, dow = d.index.to_period("M").astype(str), d.index.day_of_week
    fixed = np.column_stack([pd.get_dummies(month).to_numpy(float), pd.get_dummies(dow).to_numpy(float)[:, 1:]])

    def clean(v):
        return v - fixed @ np.linalg.lstsq(fixed, v, rcond=None)[0]
    return clean(n.to_numpy()), np.column_stack([clean(d[c].to_numpy(float)) for c in names])


def measure(cmp: Comparison, claims: list[Claim]) -> dict[str, Effect]:
    by = lambda t: [c for c in claims if isinstance(c, t)]
    out: dict[str, Effect] = {}
    ncell = len(cmp.dow)
    for c in by(CalendarClaim):
        r = cmp.cal_b / cmp.cal_a
        out[c.key()] = Effect(days=r, measured=float(cmp.cal_b.sum() / cmp.cal_a.sum()))
    for c in by(MissingDaysClaim):
        r = (cmp.obs_b / cmp.cal_b) / (cmp.obs_a / cmp.cal_a)
        out[c.key()] = Effect(days=r, measured=float(r.mean()))

    q = cmp.q_a.copy()
    drop: set[pd.Timestamp] = set()
    for c in by(EventClaim):
        drop = {pd.Timestamp(d) for d in c.dates}
        f = _event_factor(cmp, drop)
        out[c.key()] = Effect(volume=f[cmp.dow], measured=float(np.average(f)))
        q *= f[cmp.dow]
    names = sorted(c.driver for c in by(DriverClaim))
    if names:
        beta = fit_drivers(cmp, names, drop)
        for name in names:
            s = cmp.ds.drivers[name]
            m = [np.exp(beta[name] * s.reindex(p.days.difference(list(drop))).dropna()).mean() for p in (cmp.a, cmp.b)]
            f = float(m[1] / m[0])
            if not np.isfinite(f):
                raise ValueError(f"'{name}' has no values for one of the periods.")
            out[f"driver:{name}"] = Effect(volume=np.full(ncell, f), measured=f)
            q *= f
    day_b = cmp.obs_b[cmp.dow]
    for k, (m, f) in _crossing(cmp, by(VolumeClaim), day_b * q, day_b * cmp.q_b).items():
        out[k] = Effect(volume=np.where(m, f, 1.0), measured=f)
    step = np.zeros(ncell)
    for c in by(ChargeClaim):
        step = cmp.fee_step
        out[c.key()] = Effect(price_add=step, measured=float((cmp.n_b * step).sum() / max(cmp.n_b.sum(), 1)))
    price = by(PriceClaim)
    mode = {c.key(): c.mode for c in price}
    for k, m in _own(cmp, price).items():
        w = cmp.n_b * m
        if w.sum() == 0:
            out[k] = Effect(price_add=np.zeros(ncell))
        elif mode[k] == "flat":
            f = float((w * (cmp.p_b - step - cmp.p_a)).sum() / w.sum())
            out[k] = Effect(price_add=m * f, measured=f)
        else:
            f = float((w * (cmp.p_b - step)).sum() / (w * cmp.p_a).sum())
            out[k] = Effect(price_mul=np.where(m, f, 1.0), measured=f)
    for c in by(EntryExitClaim):
        out[c.key()] = Effect(irregular=True)
    return out


def _event_factor(cmp: Comparison, dates: set[pd.Timestamp]) -> np.ndarray:
    daily = cmp.ds.daily()["n"]
    ratio = []
    for p in (cmp.a, cmp.b):
        s = daily.reindex(p.days).dropna()
        g = s.index.day_of_week if cmp.by_weekday else np.zeros(len(s), int)
        k = len(cmp.obs_a)
        full = s.groupby(g).mean().reindex(range(k))
        keep = ~s.index.isin(list(dates))
        rest = s[keep].groupby(np.asarray(g)[keep]).mean().reindex(range(k))
        ratio.append((full / rest).fillna(1.0).to_numpy())
    return ratio[1] / ratio[0]


def model(cmp: Comparison, effects: list[Effect]):
    d, q, p, add, irr = cmp.obs_a.copy(), cmp.q_a.copy(), cmp.p_a.copy(), 0.0, False
    for e in effects:
        if e.days is not None:
            d = d * e.days
        if e.volume is not None:
            q = q * e.volume
        if e.price_mul is not None:
            p = p * e.price_mul
        if e.price_add is not None:
            add = add + e.price_add
        irr |= e.irregular
    return d[cmp.dow], q, p + add, irr


def _value(cmp: Comparison, effects: list[Effect]) -> float:
    d, q, p, irr = model(cmp, effects)
    r = cmp.regular
    return float((d * q * p)[r].sum() + (cmp.c_b if irr else cmp.c_a)[~r].sum())


def shapley(cmp: Comparison, effects: dict[str, Effect]) -> tuple[dict[str, float], float]:
    keys = sorted(effects)
    n = len(keys)
    v = [_value(cmp, [effects[k] for i, k in enumerate(keys) if s >> i & 1]) for s in range(1 << n)]
    phi = {}
    for i, k in enumerate(keys):
        t = 0.0
        for s in range(1 << n):
            if not s >> i & 1:
                z = s.bit_count()
                t += factorial(z) * factorial(n - z - 1) / factorial(n) * (v[s | 1 << i] - v[s])
        phi[k] = t
    return phi, v[-1] - v[0]


def to_cents(values: dict[str, float], total: int) -> dict[str, int]:
    """Largest-remainder rounding: whole cents that sum to exactly `total`."""
    out = {k: int(np.floor(x)) for k, x in values.items()}
    order = sorted(values, key=lambda k: (-(values[k] - out[k]), k))
    short = total - sum(out.values())
    for i in range(abs(short)):
        out[order[i % len(order)]] += 1 if short > 0 else -1
    return out


def lever_gaps(cmp: Comparison, effects: list[Effect]) -> dict[str, np.ndarray]:
    """Split what is still missing in each cell between days, volume and price (3-way Shapley)."""
    d, q, p, irr = model(cmp, effects)
    D, Q, P = cmp.obs_b[cmp.dow], cmp.q_b, cmp.p_b
    r = cmp.regular

    def part(x, X, y, Y, z, Z):
        return np.where(r, (X - x) * (2 * y * z + 2 * Y * Z + y * Z + Y * z) / 6, 0.0)
    return {"days": part(d, D, q, Q, p, P), "volume": part(q, Q, d, D, p, P), "price": part(p, P, d, D, q, Q),
            "entry_exit": np.where(~r & (not irr), cmp.c_b - cmp.c_a, 0.0)}


def settle(cmp: Comparison, claims: list[Claim]) -> Settlement:
    if len(claims) > MAX_CLAIMS:
        raise ValueError(f"At most {MAX_CLAIMS} causes can be settled at once.")
    if len({c.key() for c in claims}) != len(claims):
        raise ValueError("Two claims describe the same cause.")
    # The same causes always settle the same way, so work it out once.
    memo = ("settled", frozenset(c.model_dump_json(exclude={"title", "reason"}) for c in claims))
    if memo not in cmp.memo:
        cmp.memo[memo] = _settle(cmp, claims)
    s = cmp.memo[memo]
    return Settlement(dict(s.amounts), s.unexplained, s.delta, s.effects, s.gaps, s.gap_cells)


def _settle(cmp: Comparison, claims: list[Claim]) -> Settlement:
    effects = measure(cmp, claims)
    phi, total = shapley(cmp, effects)
    amounts = to_cents(phi, round(total)) if phi else {}
    cells = lever_gaps(cmp, [effects[k] for k in sorted(effects)])
    return Settlement(amounts, cmp.delta - sum(amounts.values()), cmp.delta, effects,
                      {k: float(v.sum()) for k, v in cells.items()}, cells)
