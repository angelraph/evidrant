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
from .ledger import MAX_CLAIMS, driver_design, settle

Grade = Literal["supported", "located", "rejected"]
MIN_SHARE = 0.01
MIN_MOVE = 0.01          # a price or activity move under 1% is a wobble, however steady the other periods were
MIN_PLACEBOS = 3
ODD_DAY = 4.5          # robust standard deviations
ORDINARY = 0.2         # reject when this share of other periods, or more, moved at least as much
UNUSUAL = 0.1
PROVEN = 0.05           # the chance of luck must be at or below this for "backed by evidence"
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
    if g1 >= g0 and claim.kind not in STANDS_ALONE:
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
        typical = daily.groupby(daily.index.day_of_week).transform(lambda s: s.rolling(9, center=True, min_periods=4).median())
        r = np.log(daily / typical).replace([np.inf, -np.inf], np.nan).dropna()
        x = cmp.ds.drivers.reindex(r.index).dropna(axis=1)
        if len(x.columns) and len(r) > 30:
            m = np.column_stack([np.ones(len(r)), x.to_numpy(float)])
            r = r - m @ np.linalg.lstsq(m, r.to_numpy(), rcond=None)[0]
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
    unusual, checks, bad = _measured(cmp, accepted, claim, size, "activity")
    if bad:
        return bad
    extra = " The change is unusually large next to other periods." if unusual else ""
    return Verdict(grade="located", checks=checks, how_we_know="This is where activity changed." + extra,
                   would_change_our_mind="We know where it happened, not why. An outside record is needed to prove the cause.")


def _entry_exit(cmp, accepted, claim, size):
    k = int((~cmp.regular).sum())
    return Verdict(grade="located", how_we_know=f"{k} group(s) appear in only one of the two periods.",
                   would_change_our_mind="Knowing whether these groups were launched, closed or just renamed.")
