"""The Skeptic's evidence checks. No AI in this file, and the proposer's reasoning is never read here.

supported  an outside fact, or an effect that also holds up away from the period being explained
located    the numbers add up here, but nothing shows WHY it happened
rejected   too small, not measurable, or no more unusual than ordinary variation
"""
from __future__ import annotations

from datetime import timedelta
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

from .claims import Claim
from .dataset import Comparison, Period
from .ledger import MAX_CLAIMS, driver_design, fit_drivers, settle

Grade = Literal["supported", "located", "rejected"]
MIN_SHARE = 0.01
MIN_MOVE = 0.01          # a price or activity move under 1% is a wobble, however steady the other periods were
MIN_PLACEBOS = 3
ODD_DAY = 5.5          # robust standard deviations
ORDINARY = 0.2         # reject when this share of other periods, or more, moved at least as much
UNUSUAL = 0.1
PROVEN = 0.05           # the chance of luck must be at or below this for "backed by evidence"
ACTIVITY_LUCK = 0.1     # the chance of luck must be at or below this before a change in activity counts at all
STANDS_ALONE = {"calendar", "missing_days", "charge", "driver"}


class Verdict(BaseModel):
    grade: Grade
    how_we_know: str
    would_change_our_mind: str
    checks: dict = {}


def no(why: str, **checks) -> Verdict:
    return Verdict(grade="rejected", how_we_know=why, would_change_our_mind="", checks=checks)


def review(cmp: Comparison, accepted: list[Claim], claim: Claim) -> Verdict:
    if claim.key() in {c.key() for c in accepted}:
        return no("This cause is already counted.")
    if len(accepted) >= MAX_CLAIMS:
        return no("The breakdown already holds the maximum number of causes.")
    if claim.kind == "driver" and claim.driver not in cmp.ds.drivers.columns:
        return no(f"There is no data about '{claim.driver}'.")
    if claim.kind == "event":
        days = {d.date() for d in cmp.a.days.union(cmp.b.days)}
        if not set(claim.dates) <= days:
            return no("Those dates fall outside the two periods.")
    try:
        before = settle(cmp, accepted)
        after = settle(cmp, [*accepted, claim])
    except (ValueError, np.linalg.LinAlgError) as e:
        return no(str(e))
    share = abs(after.amounts[claim.key()]) / cmp.scale
    if not np.isfinite(share) or share < MIN_SHARE:
        return no("Its effect is too small to matter (under 1% of the change).", share=round(float(share), 4))
    # A cause inferred from the gap must shrink that gap, not only the net total, which can cancel by luck.
    # Recorded facts, and factors proven on other days, may enlarge it: real causes can pull in opposite directions.
    lever = {"calendar": "days", "missing_days": "days", "price": "price", "charge": "price", "entry_exit": "entry_exit"}.get(claim.kind, "volume")
    g0, g1 = (float(np.abs(s.gap_cells[lever]).sum()) for s in (before, after))
    # So may a change in activity that the group's own history rules out as luck.
    sure = claim.kind == "volume" and activity_luck(cmp, accepted, claim.where, _log(claim, cmp, after.effects[claim.key()].measured))[0] <= ACTIVITY_LUCK
    if g1 >= g0 and claim.kind not in STANDS_ALONE and not sure:
        return no("Counting it would leave more unexplained, not less.", gap_before=round(g0), gap_after=round(g1))
    v = globals()[f"_{claim.kind}"](cmp, accepted, claim, after.effects[claim.key()].measured)
    v.checks |= {"share_of_change": round(float(share), 4), "gap_before": round(g0), "gap_after": round(g1)}
    return v


def _calendar(cmp, accepted, claim, size):
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    diff = [f"{int(cmp.cal_b[i] - cmp.cal_a[i]):+d} {names[i]}" for i in range(len(cmp.cal_a))
            if len(cmp.cal_a) == 7 and cmp.cal_b[i] != cmp.cal_a[i]]
    txt = "The calendar itself: " + (", ".join(diff) if diff else f"{len(cmp.b.days)} days against {len(cmp.a.days)}") + "."
    return Verdict(grade="supported", how_we_know=txt, would_change_our_mind="Nothing. Calendar days are a fact.")


def _missing_days(cmp, accepted, claim, size):
    a, b = int(cmp.cal_a.sum() - cmp.obs_a.sum()), int(cmp.cal_b.sum() - cmp.obs_b.sum())
    return Verdict(grade="supported", how_we_know=f"Days without any records: {a} in the first period, {b} in the second.",
                   would_change_our_mind="Finding records for those days.")


def day_scores(cmp: Comparison) -> pd.Series:
    """How far each day is from a typical same weekday, after allowing for known outside factors such as rain."""
    if "day_scores" not in cmp.memo:
        daily = cmp.ds.daily()["n"].astype(float)
        r = np.log(daily[daily > 0])
        # Its own stretch of time: a month that is busier as a whole must not make its edges look odd.
        when = pd.Series(r.index.to_period("M").astype(str), index=r.index)
        when[r.index.isin(cmp.a.days)], when[r.index.isin(cmp.b.days)] = "A", "B"
        dow = r.index.day_of_week

        def settle_down(v):
            for _ in range(4):
                v = v - v.groupby(dow).transform("median")
                v = v - v.groupby(when).transform("median")
            return v
        x = cmp.ds.drivers.reindex(r.index).dropna(axis=1)
        r = settle_down(r)
        if len(x.columns) and len(r) > 30:
            m = np.column_stack([settle_down(x[c].astype(float)) for c in x.columns])
            keep = np.ones(len(r), bool)
            for _ in range(3):      # a truly odd day must not bend the line it is measured against
                left = r.to_numpy() - m @ np.linalg.lstsq(m[keep], r.to_numpy()[keep], rcond=None)[0]
                keep = np.abs(left) <= 4 * 1.4826 * np.median(np.abs(left)) + 1e-12
            r = settle_down(pd.Series(left, index=r.index))
        mad = float(1.4826 * (r - r.median()).abs().median()) or 1e-9
        cmp.memo["day_scores"] = (r - r.median()) / mad
    return cmp.memo["day_scores"]


def _event(cmp, accepted, claim, size):
    scores = day_scores(cmp)
    z = {str(d): round(float(scores.get(pd.Timestamp(d), 0.0)), 1) for d in claim.dates}
    if min(abs(x) for x in z.values()) < ODD_DAY:
        return no("At least one of those days looks ordinary for its weekday.", day_scores=z)
    return Verdict(grade="located", how_we_know="Activity on " + ", ".join(z) + " was far outside the normal range for that weekday.",
                   would_change_our_mind="A record of what happened on those days would turn this into a proven cause.",
                   checks={"day_scores": z})


def _driver(cmp, accepted, claim, size):
    """Learn on some months, test on others. Then compare against the same factor with its dates scrambled."""
    names = [claim.driver]
    y, x = driver_design(cmp, names, {pd.Timestamp(d) for c in accepted if c.kind == "event" for d in c.dates})
    x = x[:, 0]
    if float(x.std()) < 1e-9:
        return no("This factor barely varies, so its effect cannot be measured.")
    folds = np.array_split(np.arange(len(y)), 6)
    beta = lambda i: float(x[i] @ y[i] / (x[i] @ x[i]))
    err = null = 0.0
    signs = []
    for f in folds:
        train = np.setdiff1d(np.arange(len(y)), f)
        b = beta(train)
        signs.append(np.sign(b))
        err += float(((y[f] - b * x[f]) ** 2).sum())
        null += float((y[f] ** 2).sum())
    skill = 1 - err / null
    fit = lambda v: abs(float(v @ y)) / float(np.sqrt(v @ v))
    shifts = [fit(np.roll(x, k)) for k in range(5, len(x) - 5, max(1, len(x) // 60))]
    p = (1 + sum(s >= fit(x) for s in shifts)) / (1 + len(shifts))
    checks = {"prediction_skill": round(skill, 3), "scrambled_dates_p": round(p, 3), "same_direction": f"{signs.count(signs[0])} of {len(signs)}"}
    if skill < 0.02 or p > 0.05 or len(set(signs)) > 1:
        return no("On other days, this factor does not reliably move with activity.", **checks)
    way = "falls" if signs[0] < 0 else "rises"
    return Verdict(grade="supported", checks=checks,
                   how_we_know=f"On {len(y)} other days, activity {way} when this goes up. The pattern also held on days it was not learned from.",
                   would_change_our_mind="The link disappearing in newer data, or another factor that moves with it.")


def _charge(cmp, accepted, claim, size):
    return Verdict(grade="supported", checks={"average_change_per_item_cents": round(size, 2)},
                   how_we_know=f"The records list this fee separately ({cmp.ds.fee_name}). It added ${size / 100:.2f} per {cmp.ds.unit} on average."
                   if size >= 0 else f"The records list this fee separately ({cmp.ds.fee_name}). It fell by ${-size / 100:.2f} per {cmp.ds.unit} on average.",
                   would_change_our_mind="A mistake in the recorded fee. This counts only the fee itself, not customers who changed their plans because of it.")


def _windows(cmp: Comparison) -> list[tuple[Period, Period]]:
    """Back-to-back stretches of the same length that touch neither period being compared."""
    n = len(cmp.b.days)
    first, last = cmp.ds.rows["date"].min().date(), cmp.ds.rows["date"].max().date()
    out, start = [], first
    while start + timedelta(days=2 * n - 1) <= last:
        one = Period(start, start + timedelta(days=n - 1))
        two = Period(one.end + timedelta(days=1), one.end + timedelta(days=n))
        if any(p.overlaps(q) for p in (one, two) for q in (cmp.a, cmp.b)):
            start += timedelta(days=7)
            continue
        out.append((one, two))
        start = two.start
    return out


def chance(size: float, others: list[float], searched: int) -> float:
    """How likely a move this big is by luck, given normal ups and downs and how many groups were searched to find it."""
    n = len(others)
    spread = float(np.sqrt(np.mean(np.square(others)))) or 1e-9
    t = abs(size) / spread
    x = np.linspace(0, np.pi / 2, 4001)      # Student's t with n degrees of freedom: u = sqrt(n) * tan(x)
    density = np.cos(x) ** (n - 1)
    tail = density[x >= np.arctan(t / np.sqrt(n))].sum() / density.sum()
    return float(min(1.0, tail * searched))


def _history(cmp: Comparison):
    """Daily counts per group, and the past cut into stretches as long as period B. Period A is one of them.
    A lasting change also shows after period B, so what came later is not used to say what was normal."""
    if "history" not in cmp.memo:
        t = cmp.ds.rows.pivot_table(index="date", columns=cmp.ds.dims, values="n", aggfunc="sum", fill_value=0) if cmp.ds.dims \
            else cmp.ds.rows.groupby("date")[["n"]].sum()
        n, first, last = len(cmp.b.days), t.index[0].date(), t.index[-1].date()
        if cmp.a.end < cmp.b.start:
            last = cmp.b.start - timedelta(days=1)
        blocks, start = [cmp.a], first
        while start + timedelta(days=n - 1) <= last:
            p = Period(start, start + timedelta(days=n - 1))
            if p.overlaps(cmp.a) or p.overlaps(cmp.b):
                start += timedelta(days=1)
                continue
            blocks.append(p)
            start = p.end + timedelta(days=1)
        blocks.sort(key=lambda p: p.start)
        cols = t.columns.to_frame(index=False) if cmp.ds.dims else pd.DataFrame(index=[0])
        cmp.memo["history"] = (t.index, t.to_numpy(float), cols, np.array([t.index.isin(p.days) for p in blocks], float))
    return cmp.memo["history"]


def activity_levels(cmp: Comparison, accepted: list[Claim], where: dict[str, str]):
    """How busy a group was in each past stretch and in period B, against what its weekdays, the proven outside
    factors and the causes already accepted would give. Returns (past stretches, period B, items expected in B), or None."""
    days, counts, cols, blocks = _history(cmp)
    if len(blocks) < MIN_PLACEBOS + 1:
        return None
    events = frozenset(pd.Timestamp(d) for c in accepted if c.kind == "event" for d in c.dates)
    names = tuple(sorted(c.driver for c in accepted if c.kind == "driver"))
    key = ("expected", names, events)
    in_b = days.isin(cmp.b.days)
    if key not in cmp.memo:
        beta = fit_drivers(cmp, list(names), set(events)) if names else {}
        push = np.exp(sum((beta[k] * cmp.ds.drivers[k].reindex(days).fillna(cmp.ds.drivers[k].mean()).to_numpy(float) for k in names), np.zeros(len(days))))
        use = ~days.isin(list(events))
        want = np.zeros_like(counts)
        for d in range(7):
            on = days.day_of_week == d
            past = on & use & ~in_b & ((days < pd.Timestamp(cmp.b.start)) | (cmp.a.end > cmp.b.start))
            if past.any():
                want[on] = push[on, None] * (counts[past].sum(axis=0) / push[past].sum())
        inside = np.vstack([blocks, in_b]) * use
        cmp.memo[key] = (inside @ counts, inside @ want)
    have, due = cmp.memo[key]
    pick = np.ones(len(cols), bool)
    for k, v in where.items():
        pick &= (cols[k] == v).to_numpy()
    others = [c for c in accepted if c.kind == "volume" and c.where != where]
    key = ("factor", tuple(sorted(c.key() for c in others)), names, events)
    if key not in cmp.memo:
        factor = np.ones(len(cols))
        # Measured against history too, so that two crossing groups are told apart fairly.
        groups = [np.logical_and.reduce([(cols[k] == v).to_numpy() for k, v in c.where.items()] or [np.ones(len(cols), bool)]) for c in others]
        for _ in range(50 if len(groups) > 1 else 1):
            for m in groups:
                now = (due[-1] * factor)[m].sum()
                factor[m] *= have[-1][m].sum() / now if now > 0 and have[-1][m].sum() > 0 else 1.0
        cmp.memo[key] = factor
    got = have[:, pick].sum(axis=1)
    due = np.append(due[:-1, pick].sum(axis=1), (due[-1] * cmp.memo[key])[pick].sum())
    ok = (got > 0) & (due > 0)
    level = np.log(np.where(ok, got, 1.0) / np.where(ok, due, 1.0))
    return level[:-1][ok[:-1]], (float(level[-1]) if ok[-1] else np.nan), float(due[-1])


def _at_least(others: np.ndarray, floor: float) -> np.ndarray:
    spread = float(np.sqrt(np.mean(others ** 2)))
    return others if spread >= floor else np.full(len(others), floor)


def activity_luck(cmp: Comparison, accepted: list[Claim], where: dict[str, str], move: float | None = None) -> tuple[float, dict]:
    """The chance that ordinary ups and downs explain a group's level in period B. Two looks, so the chance is doubled:
    against its whole history, and against the usual step from one stretch to the next."""
    got = activity_levels(cmp, accepted, where)
    if got is None or len(got[0]) < MIN_PLACEBOS + 1 or not np.isfinite(got[1]):
        return 1.0, {}
    past, now, items = got
    w = len(past)
    gap = now - float(past.mean())
    # Separate orders cannot swing less than counting luck allows, however calm the past happened to look.
    floor = np.sqrt((1 + 1 / w) / items)
    usual = _at_least((past - past.mean()) * np.sqrt((w + 1) / (w - 1)), floor)
    steps = _at_least(np.diff(past), np.sqrt(2 / items))
    # The agents look through every column, so every group they could have picked counts as a try.
    searched = max(sum(cmp.segments[d].nunique() for d in cmp.ds.dims), int(np.prod([cmp.segments[d].nunique() for d in where]))) if where else 1
    a = chance(gap, list(usual), 1) if move is None or gap * move > 0 else 1.0
    b = chance(move, list(steps), 1) if move is not None else 1.0
    # Most of the allowance goes to the whole history: the step can also be large because period A was odd.
    return min(1.0, min(a * 1.25, b * 5) * searched), {"level_against_history": round(gap, 4), "usual_swing": round(float(np.sqrt(np.mean(usual ** 2))), 4),
                                                "periods_checked": w, "groups_searched": searched}


def blind_spots(cmp: Comparison, accepted: list[Claim]) -> list[dict]:
    """For each group with no accepted change in activity: the smallest change we would find about 19 times in 20.
    That is the size that stands out from luck, plus the ups and downs that could hide part of it.
    Anything smaller may still be there, so the reader is told."""
    have, out = {c.key() for c in accepted}, []
    for d in cmp.ds.dims:
        values = sorted(cmp.segments[d].unique())
        for v in values if 2 <= len(values) <= 40 else []:
            if f"volume:{d}={v}" in have:
                continue
            swing = activity_luck(cmp, accepted, {d: v})[1]
            if not swing:
                continue
            lo, hi = 0.0, 5.0
            for _ in range(40):
                mid = (lo + hi) / 2
                sure = chance(mid, [swing["usual_swing"]] * swing["periods_checked"], 1) * 1.25 * swing["groups_searched"] <= ACTIVITY_LUCK
                lo, hi = (lo, mid) if sure else (mid, hi)
            out.append({"key": f"volume:{d}={v}", "group": v, "percent": round(100 * float(np.expm1(hi + 1.645 * swing["usual_swing"])), 1)})
    return sorted(out, key=lambda g: g["percent"])


def activity_leads(cmp: Comparison, accepted: list[Claim]) -> list[tuple[float, dict[str, str]]]:
    """Every group, the least likely to be luck first."""
    key = ("leads", tuple(sorted(c.key() + str(getattr(c, "dates", "")) for c in accepted)))
    if key not in cmp.memo:
        have = {c.key() for c in accepted}
        out = []
        for d in cmp.ds.dims:
            values = cmp.segments[d].unique()
            for v in values if len(values) <= 40 else []:
                if f"volume:{d}={v}" not in have:
                    luck, info = activity_luck(cmp, accepted, {d: v})
                    if info:
                        out.append((luck, abs(info["level_against_history"]) / max(info["usual_swing"], 1e-9), {d: v}))
        cmp.memo[key] = [(p, w) for p, _, w in sorted(out, key=lambda t: (t[0], -t[1]))]
    return cmp.memo[key]


def _has_data(cmp: Comparison, p: Period) -> bool:
    return bool(cmp.ds.daily().index.isin(p.days).any())


def _measured(cmp, accepted, claim, size, noun):
    here = _log(claim, cmp, size)
    if abs(here) < MIN_MOVE:
        return None, {}, no(f"A move of {abs(np.expm1(here)):.1%} in {noun} is too small to call a cause.", size_here=round(here, 4))
    fees = [c for c in accepted if c.kind == "charge"]     # Keep recorded fees out of the comparison periods too.
    others = []
    if "elsewhere" not in cmp.memo:
        cmp.memo["elsewhere"] = [Comparison(cmp.ds, a, b) for a, b in _windows(cmp) if _has_data(cmp, a) and _has_data(cmp, b)]
    for c in cmp.memo["elsewhere"]:
        try:
            others.append(abs(_log(claim, c, settle(c, [*fees, claim]).effects[claim.key()].measured)))
        except ValueError:
            continue
    checks = {"size_here": round(here, 4), "largest_elsewhere": round(max(others), 4) if others else None, "periods_checked": len(others)}
    share = (1 + sum(o >= abs(here) for o in others)) / (1 + len(others))
    checks["share_moving_as_much"] = round(share, 3)
    luck = 0.0
    if len(others) >= MIN_PLACEBOS:
        searched = int(np.prod([cmp.segments[d].nunique() for d in claim.where])) if claim.where else 1
        luck = chance(here, others, searched)
        checks |= {"groups_searched": searched, "chance_of_luck": round(luck, 4)}
    if len(others) >= MIN_PLACEBOS and (share > max(ORDINARY, 1 / (1 + len(others))) or luck > ORDINARY):
        return None, checks, no(f"Changes in {noun} this big are ordinary in other periods.", **checks)
    unusual = len(others) >= MIN_PLACEBOS and share <= max(UNUSUAL, 1 / (1 + len(others))) and luck <= PROVEN
    return unusual, checks, None


def _log(claim, cmp, size):
    if claim.kind == "price" and claim.mode == "flat":
        m = cmp.mask(claim.where) & cmp.regular
        base = float((cmp.n_b * cmp.p_a)[m].sum() / cmp.n_b[m].sum()) if m.any() else 1.0
        size = 1 + size / base
    return float(np.log(max(size, 1e-9)))


def _price(cmp, accepted, claim, size):
    unusual, checks, bad = _measured(cmp, accepted, claim, size, "average price")
    if bad:
        return bad
    m = cmp.mask(claim.where) & cmp.regular
    step = cmp.fee_step if any(c.kind == "charge" for c in accepted) else 0.0
    same = float((cmp.n_b * m * (np.sign(cmp.p_b - step - cmp.p_a) == np.sign(_log(claim, cmp, size)))).sum() / (cmp.n_b * m).sum())
    checks["same_direction_share"] = round(same, 3)
    if unusual and same >= 0.8:
        return Verdict(grade="supported", checks=checks,
                       how_we_know=f"The average price moved the same way across {same:.0%} of sales here, and the move is unusually large next to {checks['periods_checked']} other periods.",
                       would_change_our_mind="A shift in what people buy inside this group, which can look like a price change.")
    return Verdict(grade="located", checks=checks, how_we_know="The average price did move here, but the move is not clearly unusual or not consistent.",
                   would_change_our_mind="A price list or a dated price change would prove it.")


def _volume(cmp, accepted, claim, size):
    here = _log(claim, cmp, size)
    if abs(here) < MIN_MOVE:
        return no(f"A move of {abs(np.expm1(here)):.1%} in activity is too small to call a cause.", size_here=round(here, 4))
    luck, checks = activity_luck(cmp, accepted, claim.where, here)
    checks = {"size_here": round(here, 4), **checks} | ({"chance_of_luck": round(luck, 4)} if checks else {})
    if "chance_of_luck" in checks and luck > ACTIVITY_LUCK:
        return no("Changes in activity this big are ordinary in other periods.", **checks)
    extra = "" if "chance_of_luck" not in checks else " The change is unusually large next to other periods." if luck <= 0.02 else \
        f" It stands out from other periods, but there is about a {max(3, round(100 * luck))}% chance that it is only luck."
    return Verdict(grade="located", checks=checks, how_we_know="This is where activity changed." + extra,
                   would_change_our_mind="We know where it happened, not why. An outside record is needed to prove the cause.")


def _entry_exit(cmp, accepted, claim, size):
    k = int((~cmp.regular).sum())
    return Verdict(grade="located", how_we_know=f"{k} group(s) appear in only one of the two periods.",
                   would_change_our_mind="Knowing whether these groups were launched, closed or just renamed.")
