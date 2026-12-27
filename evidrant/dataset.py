"""Daily, segmented business data and the comparison of two periods within it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # inclusive

    def __post_init__(self):
        if self.end < self.start:
            raise ValueError("A period cannot end before it starts.")

    @property
    def days(self) -> pd.DatetimeIndex:
        return pd.date_range(self.start, self.end, freq="D")

    def overlaps(self, other: "Period") -> bool:
        return self.start <= other.end and other.start <= self.end


@dataclass
class Dataset:
    """rows: date, one text column per dimension, n (count), cents (integer amount), and optionally
    fee (integer cents of a recorded fee that is already included in cents)."""
    rows: pd.DataFrame
    dims: list[str]
    drivers: pd.DataFrame = field(default_factory=pd.DataFrame)  # indexed by date
    name: str = "data"
    unit: str = "transaction"
    note: str = ""
    fee_name: str = ""
    _daily: pd.DataFrame | None = field(default=None, init=False, repr=False)

    def __post_init__(self):
        r = self.rows.copy()
        r["date"] = pd.to_datetime(r["date"]).dt.normalize()
        for d in self.dims:
            r[d] = r[d].astype(str)
        r["n"] = r["n"].astype("int64")
        r["cents"] = r["cents"].astype("int64")
        r["fee"] = r["fee"].astype("int64") if "fee" in r else 0
        self.rows = r.groupby(["date", *self.dims], as_index=False, sort=True)[["n", "cents", "fee"]].sum()
        if len(self.drivers.columns):
            self.drivers = self.drivers.sort_index()

    def daily(self) -> pd.DataFrame:
        if self._daily is None:
            self._daily = self.rows.groupby("date")[["n", "cents"]].sum()
        return self._daily.copy()


class Comparison:
    """Period A (before) against period B (after), as weekday x segment cells.

    revenue = days x (count per day) x (average price), exactly, for every regular cell.
    A cell that exists in only one period has no price or rate to compare, so it is irregular.
    """

    def __init__(self, ds: Dataset, a: Period, b: Period):
        if a.overlaps(b):
            raise ValueError("The two periods overlap. Pick periods that do not share days.")
        self.ds, self.a, self.b = ds, a, b
        self.memo: dict = {}   # results that depend only on this comparison
        ra, rb = self._slice(a), self._slice(b)
        if ra.empty or rb.empty:
            raise ValueError("One of the periods has no data.")
        oa, ob = self._obs(ra), self._obs(rb)
        self.by_weekday = bool((oa > 0).all() and (ob > 0).all())
        ca = np.bincount(a.days.day_of_week, minlength=7).astype(float)
        cb = np.bincount(b.days.day_of_week, minlength=7).astype(float)
        if not self.by_weekday:
            oa, ob, ca, cb = (np.array([x.sum()], float) for x in (oa, ob, ca, cb))
        self.cal_a, self.cal_b, self.obs_a, self.obs_b = ca, cb, oa, ob
        cells = pd.concat([self._cells(ra).add_suffix("_a"), self._cells(rb).add_suffix("_b")], axis=1).fillna(0).sort_index()
        self.segments = cells.index.to_frame(index=False)
        self.dow = self.segments["dow"].to_numpy(int)
        self.n_a, self.n_b = cells["n_a"].to_numpy(float), cells["n_b"].to_numpy(float)
        self.c_a, self.c_b = cells["cents_a"].to_numpy(float), cells["cents_b"].to_numpy(float)
        self.regular = (self.n_a > 0) & (self.n_b > 0) & (self.c_a > 0) & (self.c_b > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            self.q_a, self.q_b = self.n_a / oa[self.dow], self.n_b / ob[self.dow]
            self.p_a = np.where(self.regular, self.c_a / np.maximum(self.n_a, 1), 0.0)
            self.p_b = np.where(self.regular, self.c_b / np.maximum(self.n_b, 1), 0.0)
            # Change in the recorded fee per item, cell by cell.
            self.fee_step = np.where(self.regular, cells["fee_b"].to_numpy(float) / np.maximum(self.n_b, 1)
                                     - cells["fee_a"].to_numpy(float) / np.maximum(self.n_a, 1), 0.0)
        self.total_a, self.total_b = int(ra["cents"].sum()), int(rb["cents"].sum())
        self.delta = self.total_b - self.total_a
        # Scale for "is this big enough to matter", safe when the change is close to zero.
        self.scale = max(abs(self.delta), abs(self.total_a) * 0.01, 1.0)

    def _slice(self, p: Period) -> pd.DataFrame:
        d = self.ds.rows["date"]
        return self.ds.rows[(d >= pd.Timestamp(p.start)) & (d <= pd.Timestamp(p.end))]

    @staticmethod
    def _obs(rows: pd.DataFrame) -> np.ndarray:
        return np.bincount(pd.DatetimeIndex(rows["date"].unique()).day_of_week, minlength=7).astype(float)

    def _cells(self, rows: pd.DataFrame) -> pd.DataFrame:
        dow = rows["date"].dt.day_of_week if self.by_weekday else 0
        return rows.assign(dow=dow).groupby(["dow", *self.ds.dims])[["n", "cents", "fee"]].sum()

    def mask(self, where: dict[str, str]) -> np.ndarray:
        m = np.ones(len(self.dow), bool)
        for k, v in where.items():
            if k not in self.ds.dims:
                raise ValueError(f"Unknown column '{k}'.")
            hit = (self.segments[k] == v).to_numpy()
            if not hit.any():
                raise ValueError(f"'{v}' never appears in '{k}'.")
            m &= hit
        return m
