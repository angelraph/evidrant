"""The blind test: hide changes in a made-up shop, let the agents look for them, then open the envelope.

The agents only ever receive the shop's sales rows. What was hidden is sealed first, as a SHA-256 fingerprint
of the exact recipe, so nobody can change the answer afterwards. The same recipe always makes the same rows.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import timedelta
from math import factorial
from typing import Annotated, Literal, Union

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .dataset import Dataset
from .practice import A, B, CHANNELS, REGIONS, WEEKDAY

RAIN = -0.02          # each millimetre of rain keeps about 2% of customers at home
NOISE = 0.03
PRICES = {"Web": 24.0, "Store": 31.0, "Partner": 19.0}
WHERE = {**{c: "channel" for c in CHANNELS}, **{r: "region" for r in REGIONS}}
Channel, Region = Literal["Web", "Store", "Partner"], Literal["North", "South", "East", "West"]
Percent = Annotated[int, Field(ge=-40, le=40)]


class _Hidden(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HidePrice(_Hidden):
    kind: Literal["price"] = "price"
    where: Channel
    percent: Percent

    key = property(lambda s: f"price:channel={s.where}")
    label = property(lambda s: f"{s.where} prices {'up' if s.percent > 0 else 'down'} {abs(s.percent)}%")


class HideVolume(_Hidden):
    kind: Literal["volume"] = "volume"
    where: Union[Channel, Region]
    percent: Percent

    key = property(lambda s: f"volume:{WHERE[s.where]}={s.where}")
    label = property(lambda s: f"{'More' if s.percent > 0 else 'Fewer'} {s.where} orders ({s.percent:+d}%)")


class HideClosed(_Hidden):
    kind: Literal["closed"] = "closed"
    days: int = Field(ge=1, le=3)

    key = property(lambda s: "missing_days")
    label = property(lambda s: f"Shop closed for {s.days} day{'s' if s.days > 1 else ''}")


class HideRain(_Hidden):
    kind: Literal["rain"] = "rain"

    key = property(lambda s: "driver:rain_mm")
    label = property(lambda s: "A very rainy month")


Hidden = Annotated[Union[HidePrice, HideVolume, HideClosed, HideRain], Field(discriminator="kind")]


class Recipe(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    seed: int = Field(ge=0, lt=2**48)
    hidden: tuple[Hidden, ...] = Field(max_length=3)
    salt: str = Field(default="", max_length=64)

    def model_post_init(self, _):
        keys = [h.key for h in self.hidden]
        if len(set(keys)) < len(keys):
            raise ValueError("Each hidden change must be different.")
        if any(getattr(h, "percent", 1) == 0 for h in self.hidden):
            raise ValueError("A hidden change of 0% is no change.")

    def text(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    def seal(self) -> str:
        return hashlib.sha256(self.text().encode()).hexdigest()


def surprise(rng: np.random.Generator) -> tuple[Hidden, ...]:
    """Up to three changes of 5% to 30%, or, one time in six, nothing at all."""
    if rng.random() < 1 / 6:
        return ()
    size = lambda: int(rng.integers(5, 31)) * (1 if rng.random() < 0.5 else -1)
    pick = lambda xs: str(rng.choice(list(xs)))
    pool = [HidePrice(where=pick(CHANNELS), percent=size()), HideVolume(where=pick(CHANNELS), percent=size()),
            HideVolume(where=pick(REGIONS), percent=size()), HideClosed(days=int(rng.integers(1, 4))), HideRain()]
    return tuple(pool[i] for i in sorted(rng.permutation(len(pool))[: int(rng.integers(1, 4))]))


def new(hidden: list | None) -> Recipe:
    """A shop nobody has seen before. With no choice given, the hidden changes are drawn at random."""
    seed = secrets.randbits(48)
    return Recipe(seed=seed, hidden=surprise(np.random.default_rng(secrets.randbits(64))) if hidden is None else tuple(hidden), salt=secrets.token_hex(16))


def _shop(r: Recipe):
    """Everything about the shop except its random noise: size and price of each channel, the weather, the closed days."""
    rng = np.random.default_rng([r.seed, 1])
    base = {c: v * rng.uniform(0.75, 1.3) for c, v in CHANNELS.items()}
    price = {c: round(v * rng.uniform(0.8, 1.25), 2) for c, v in PRICES.items()}
    days = pd.date_range("2024-10-01", "2026-04-30", freq="D")
    rain = np.where(rng.random(len(days)) < 0.35, rng.gamma(2.0, 4.0, len(days)), 0.0)
    inside = (days >= pd.Timestamp(B.start)) & (days <= pd.Timestamp(B.end))
    if any(h.kind == "rain" for h in r.hidden):
        k = int(inside.sum())
        rain[inside] = np.where(rng.random(k) < 0.6, rng.gamma(2.0, 6.0, k), 0.0)
    n = next((h.days for h in r.hidden if h.kind == "closed"), 0)
    shut = sorted(B.start + timedelta(days=int(d)) for d in np.random.default_rng([r.seed, 2]).choice(len(B.days), n, replace=False))
    return base, price, days, rain.round(1), inside, shut


def _factors(hidden, ch: str, rg: str) -> tuple[float, float]:
    vol = price = 1.0
    for h in hidden:
        if h.kind == "volume" and h.where in (ch, rg):
            vol *= 1 + h.percent / 100
        if h.kind == "price" and h.where == ch:
            price *= 1 + h.percent / 100
    return vol, price


def build(r: Recipe) -> Dataset:
    base, price, days, rain, inside, shut = _shop(r)
    rng = np.random.default_rng([r.seed, 3])
    temp = 12 + 9 * np.sin((days.day_of_year - 110) / 365 * 2 * np.pi) + rng.normal(0, 2.5, len(days))
    usual = WEEKDAY[days.day_of_week] * np.exp(RAIN * rain + rng.normal(0, NOISE, len(days))) * ~days.isin(pd.to_datetime(shut))
    parts = []
    for ch in CHANNELS:
        for rg, w in REGIONS.items():
            vol, pr = _factors(r.hidden, ch, rg)
            n = rng.poisson(base[ch] * w * usual * np.where(inside, vol, 1.0))
            each = price[ch] * np.where(inside, pr, 1.0) + rng.normal(0, 3, len(days)) / np.sqrt(np.maximum(n, 1))
            parts.append(pd.DataFrame({"date": days, "channel": ch, "region": rg, "n": n, "cents": np.rint(100 * n * each).astype("int64")})[n > 0])
    return Dataset(pd.concat(parts, ignore_index=True), ["channel", "region"],
                   pd.DataFrame({"rain_mm": rain, "temperature_c": temp.round(1)}, index=days), name="Blind test shop", unit="order",
                   note="A made-up shop, created for this test only.")


def truth(r: Recipe) -> dict[str, int]:
    """The right amount for each cause, in cents, worked out from the recipe before random noise. Overlaps are shared
    with Shapley values, as the ledger does. The calendar and the weather differ between any two months, so they count too."""
    base, price, days, rain, inside, shut = _shop(r)
    first = (days >= pd.Timestamp(A.start)) & (days <= pd.Timestamp(A.end))
    wet = [float(np.exp(RAIN * rain[m]).mean()) for m in (first, inside)]
    count = [np.bincount(p.days.day_of_week, minlength=7).astype(float) for p in (A, B)]
    gone = np.bincount([d.weekday() for d in shut], minlength=7) / count[1]
    named = {h.key: h for h in r.hidden}
    keys = list(dict.fromkeys(["calendar", "driver:rain_mm", *named]))

    def value(on: frozenset) -> float:
        d = count["calendar" in on] * (1 - gone * ("missing_days" in on))
        hidden, total = [named[k] for k in on if k in named], 0.0
        for ch in CHANNELS:
            for rg, w in REGIONS.items():
                vol, pr = _factors(hidden, ch, rg)
                total += base[ch] * w * vol * price[ch] * pr
        return 100 * total * float((d * WEEKDAY).sum()) * wet["driver:rain_mm" in on]
    n, out = len(keys), {}
    for k in keys:
        rest, t = [x for x in keys if x != k], 0.0
        for s in range(1 << (n - 1)):
            on = frozenset(x for j, x in enumerate(rest) if s >> j & 1)
            t += factorial(len(on)) * factorial(n - len(on) - 1) / factorial(n) * (value(on | {k}) - value(on))
        out[k] = round(t)
    return out


def score(r: Recipe, report: dict) -> dict:
    """What was hidden against what was found. A cause that names the wrong place counts as missed and as wrong."""
    right, got = truth(r), {c["key"]: c for c in report["causes"]}
    rows = [{"key": h.key, "label": h.label, "true_cents": right[h.key], "found": h.key in got,
             "cents": got[h.key]["cents"] if h.key in got else None, "grade": got[h.key]["grade"] if h.key in got else None} for h in r.hidden]
    hidden = {h.key for h in r.hidden}
    also = [{"key": k, "title": c["title"], "cents": c["cents"], "grade": c["grade"], "real": k in right, "true_cents": right.get(k)} for k, c in got.items() if k not in hidden]
    return {"opened": r.text(), "seal": r.seal(), "hidden": rows, "also": also}


def csv(r: Recipe) -> str:
    """Exactly what the agents were given, so anyone can put the same file into another tool."""
    ds = build(r)
    d = ds.rows.merge(ds.drivers.rename_axis("date").reset_index(), on="date")
    d["date"], d["revenue"] = d["date"].dt.strftime("%Y-%m-%d"), (d["cents"] / 100).map("{:.2f}".format)
    return d.rename(columns={"n": "orders"})[["date", "channel", "region", "orders", "revenue", "rain_mm", "temperature_c"]].to_csv(index=False, lineterminator="\n")


HIDE = TypeAdapter(list[Hidden])