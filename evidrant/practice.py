"""Made-up shop data with causes planted on purpose, so answers can be checked. Always labelled as such."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from .dataset import Dataset, Period

CHANNELS = {"Web": 90, "Store": 60, "Partner": 30}
REGIONS = {"North": 1.0, "South": 0.8, "East": 0.6, "West": 0.5}
WEEKDAY = np.array([0.85, 0.85, 0.9, 1.0, 1.2, 1.35, 1.1])
A = Period(date(2025, 3, 1), date(2025, 3, 31))
B = Period(date(2026, 3, 1), date(2026, 3, 31))


def practice(seed: int = 7, *, fee: float = 1.5, rain_effect: float = -0.02, partner: float = 0.6,
             closed: tuple[date, ...] = (date(2026, 3, 12),), noise: float = 0.03, wet: bool = True) -> Dataset:
    """Plants: a flat price rise on Web, rain keeping people away, Partner sales falling, closed days."""
    rng = np.random.default_rng(seed)
    days = pd.date_range("2024-10-01", "2026-04-30", freq="D")
    rain = np.where(rng.random(len(days)) < 0.35, rng.gamma(2.0, 4.0, len(days)), 0.0)
    in_period = (days >= pd.Timestamp(B.start)) & (days <= pd.Timestamp(B.end))
    if wet:
        k = int(in_period.sum())
        rain[in_period] = np.where(rng.random(k) < 0.6, rng.gamma(2.0, 6.0, k), 0.0)
    temp = 12 + 9 * np.sin((days.day_of_year - 110) / 365 * 2 * np.pi) + rng.normal(0, 2.5, len(days))
    shut = {pd.Timestamp(d) for d in closed}
    rows = []
    for i, d in enumerate(days):
        if d in shut:
            continue
        shock = rng.normal(0, noise)
        for ch, base in CHANNELS.items():
            for rg, w in REGIONS.items():
                in_b = in_period[i]
                mean = base * w * WEEKDAY[d.day_of_week] * np.exp(rain_effect * rain[i] + shock)
                if in_b and ch == "Partner":
                    mean *= partner
                n = int(rng.poisson(mean))
                if n:
                    price = {"Web": 24.0, "Store": 31.0, "Partner": 19.0}[ch] + (fee if in_b and ch == "Web" else 0)
                    rows.append((d, ch, rg, n, round(100 * n * (price + rng.normal(0, 3 / np.sqrt(n))))))
    return Dataset(pd.DataFrame(rows, columns=["date", "channel", "region", "n", "cents"]), ["channel", "region"],
                   pd.DataFrame({"rain_mm": rain.round(1), "temperature_c": temp.round(1)}, index=days),
                   name="Practice shop", unit="order",
                   note="Made-up data with known answers, for trying Evidrant out.")
