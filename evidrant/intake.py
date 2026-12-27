"""Turns a customer's CSV into a Dataset. Nothing in the file is ever executed or treated as an instruction."""
from __future__ import annotations

import csv
import json
import re
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from .dataset import Dataset, Period

MAX_BYTES = 25 * 1024 * 1024
MAX_ROWS = 1_000_000
MAX_COLUMNS = 60
TOP_GROUPS = 12
FORMATS = {"%Y-%m-%d": "year-month-day", "%d/%m/%Y": "day/month/year", "%m/%d/%Y": "month/day/year", "%Y/%m/%d": "year/month/day",
           "%d-%m-%Y": "day-month-year", "%m-%d-%Y": "month-day-year", "%d.%m.%Y": "day.month.year", "%d %b %Y": "day month year", "%b %d, %Y": "month day, year"}
DATE_HINT = re.compile(r"date|day|time|created|ordered", re.I)
MONEY_HINT = re.compile(r"amount|revenue|sales|total|price|value|net|gross|paid", re.I)
FEE_HINT = re.compile(r"fee|surcharge|shipping|delivery|toll", re.I)
COUNT_HINT = re.compile(r"^(qty|quantity|units|count|orders|items)$", re.I)


class FileProblem(ValueError):
    """A message the person can act on."""


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _money(col: str) -> str:
    """'$1,234.50' -> 1234.50 and '(20.00)' -> -20.00. Anything unclear becomes NULL and is counted."""
    c = f"trim({_q(col)})"
    bare = f"regexp_replace({c}, '[$€£₦₹,\\s()]', '', 'g')"
    return f"CASE WHEN {c} LIKE '(%)' THEN -TRY_CAST({bare} AS DECIMAL(18,4)) ELSE TRY_CAST({bare} AS DECIMAL(18,4)) END"


def _date(col: str, fmt: str) -> str:
    if fmt not in FORMATS:
        raise FileProblem("Unknown date format.")
    c = f"trim({_q(col)})"
    width = {"%Y-%m-%d": 10, "%d/%m/%Y": 10, "%m/%d/%Y": 10, "%Y/%m/%d": 10, "%d-%m-%Y": 10, "%m-%d-%Y": 10, "%d.%m.%Y": 10}.get(fmt)
    # A time after the date is allowed and ignored.
    body = f"split_part(split_part({c}, ' ', 1), 'T', 1)" if width else c
    return f"CAST(try_strptime({body}, '{fmt}') AS DATE)"


def _open(path: Path) -> duckdb.DuckDBPyConnection:
    db = duckdb.connect()
    db.execute("SET threads=2; SET memory_limit='250MB'")
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            head = f.read(65536)
    except UnicodeDecodeError:
        raise FileProblem("This file is not plain UTF-8 text. In Excel, save it as 'CSV UTF-8' and try again.") from None
    if "\x00" in head or not head.strip():
        raise FileProblem("This file is empty or is not a CSV.")
    first = head.splitlines()[0]
    delim = max(",;\t|", key=first.count)
    names = [n.strip() for n in next(csv.reader([first], delimiter=delim))]
    if len(names) < 2:
        raise FileProblem("Only one column was found. The file needs at least a date column and an amount column.")
    if len(names) > MAX_COLUMNS:
        raise FileProblem(f"This file has {len(names)} columns. Please keep it to {MAX_COLUMNS} or fewer.")
    if len({n.lower() for n in names}) != len(names) or "" in names:
        raise FileProblem("Every column needs its own name in the first row.")
    try:
        db.execute(f"CREATE TABLE t AS SELECT * FROM read_csv(?, delim=?, header=false, skip=1, all_varchar=true, quote='\"', "
                   f"null_padding=true, names=?) LIMIT {MAX_ROWS + 1}", [str(path), delim, names])
    except duckdb.Error:
        raise FileProblem("Some rows do not match the header. Check for stray quotes or extra separators.") from None
    db.execute("SET enable_external_access=false")
    n = db.execute("SELECT count(*) FROM t").fetchone()[0]
    if n == 0:
        raise FileProblem("The file has a header but no rows.")
    if n > MAX_ROWS:
        raise FileProblem(f"This file has more than {MAX_ROWS:,} rows. Try daily totals per category instead.")
    return db


def inspect(path: Path) -> dict:
    db = _open(path)
    try:
        names = [r[0] for r in db.execute("DESCRIBE t").fetchall()]
        rows = db.execute("SELECT count(*) FROM t").fetchone()[0]
        cols = []
        for n in names:
            dates = {}
            for f in FORMATS:
                ok, lo, hi = db.execute(f"SELECT count(d), min(d), max(d) FROM (SELECT {_date(n, f)} d FROM t)").fetchone()
                if ok >= rows * 0.9 and lo.year >= 1990 and hi.year <= 2100:
                    dates[f] = [str(lo), str(hi)]
            nums, distinct, whole = db.execute(
                f"SELECT count({_money(n)}), approx_count_distinct({_q(n)}), count(*) FILTER ({_money(n)} = floor({_money(n)})) FROM t").fetchone()
            cols.append({"name": n, "dates": dates, "number": nums >= rows * 0.9 and not dates, "whole": whole == nums, "distinct": distinct,
                         "sample": [str(r[0])[:40] for r in db.execute(f"SELECT DISTINCT {_q(n)} FROM (SELECT * FROM t LIMIT 500) LIMIT 3").fetchall() if r[0]]})
    finally:
        db.close()
    pick = lambda ok, hint: next((c["name"] for c in cols if ok(c) and hint.search(c["name"])), next((c["name"] for c in cols if ok(c)), None))
    d = pick(lambda c: c["dates"], DATE_HINT)
    if d is None:
        raise FileProblem("No date column was found. Dates like 2026-03-31 work best.")
    amount = pick(lambda c: c["number"] and not COUNT_HINT.search(c["name"]), MONEY_HINT)
    if amount is None:
        raise FileProblem("No amount column was found. It should hold plain numbers such as 1250.00.")
    fmts = next(c["dates"] for c in cols if c["name"] == d)
    groups = [c["name"] for c in cols if not c["number"] and not c["dates"] and 2 <= c["distinct"] <= 60]
    return {"rows": rows, "columns": cols, "suggest": {
        "date": d, "date_format": next(iter(fmts)), "amount": amount,
        "count": next((c["name"] for c in cols if c["number"] and c["whole"] and COUNT_HINT.search(c["name"])), None),
        "fee": next((c["name"] for c in cols if c["number"] and FEE_HINT.search(c["name"]) and c["name"] != amount), None), "groups": groups[:3]},
        "date_is_ambiguous": len({tuple(v) for v in fmts.values()}) > 1, "formats": FORMATS}


def build(path: Path, *, date_col: str, date_format: str, amount: str, count: str | None, groups: list[str], factors: list[str],
          fee: str | None = None,
          name: str = "Your data") -> tuple[Dataset, dict]:
    db = _open(path)
    try:
        have = {r[0] for r in db.execute("DESCRIBE t").fetchall()}
        used = [date_col, amount, *([count] if count else []), *([fee] if fee else []), *groups, *factors]
        if not set(used) <= have:
            raise FileProblem("One of the chosen columns is not in the file.")
        if len(set(used)) != len(used):
            raise FileProblem("Each column can be used only once.")
        if len(groups) > 3 or len(factors) > 5:
            raise FileProblem("Choose up to 3 category columns and up to 5 outside factors.")
        dims = {f"g{i}": g for i, g in enumerate(groups)}
        sel = [f"{_date(date_col, date_format)} AS d", f"{_money(amount)} AS amt",
               (f"TRY_CAST({_money(count)} AS BIGINT)" if count else "1") + " AS cnt",
               (f"coalesce({_money(fee)}, 0)" if fee else "0") + " AS fee"]
        sel += [f"coalesce(nullif(left(trim({_q(g)}), 60), ''), '(blank)') AS {k}" for k, g in dims.items()]
        db.execute(f"CREATE TABLE u AS SELECT {', '.join(sel)} FROM t")
        total, bad = db.execute("SELECT count(*), count(*) FILTER (d IS NULL OR amt IS NULL OR cnt IS NULL) FROM u").fetchone()
        if bad > total * 0.05:
            raise FileProblem(f"{bad:,} of {total:,} rows have a date or number that cannot be read. Check the chosen columns and date format.")
        db.execute("DELETE FROM u WHERE d IS NULL OR amt IS NULL OR cnt IS NULL")
        for k in dims:
            top = [r[0] for r in db.execute(f"SELECT {k} FROM u GROUP BY {k} ORDER BY sum(abs(amt)) DESC, {k} LIMIT {TOP_GROUPS + 1}").fetchall()]
            if len(top) > TOP_GROUPS:
                db.execute(f"UPDATE u SET {k}='All others' WHERE NOT list_contains(?, {k})", [top[:TOP_GROUPS]])
        keys = "".join(f", {k}" for k in dims)
        rows = db.execute(f"SELECT d AS date{keys}, CAST(sum(cnt) AS BIGINT) AS n, CAST(sum(round(amt*100)) AS BIGINT) AS cents, CAST(sum(round(fee*100)) AS BIGINT) AS fee FROM u GROUP BY ALL").df()
        rows = rows.rename(columns=dims)
        if not groups:
            rows["all"] = "Everything"
        drv = pd.DataFrame()
        for f in factors:
            x = db.execute(f"SELECT {_date(date_col, date_format)} d, CAST(avg({_money(f)}) AS DOUBLE) v FROM t GROUP BY 1 HAVING d IS NOT NULL").df()
            drv[f] = x.set_index(pd.to_datetime(x["d"]))["v"].sort_index()
    finally:
        db.close()
    ds = Dataset(rows, groups or ["all"], drv, name=name, unit="item" if count else "row", fee_name=fee or "")
    return ds, {"skipped_rows": bad, "rows": total}


def suggest_periods(ds: Dataset) -> dict:
    """The last full month, against the same month a year earlier if we have it, otherwise the month before."""
    first, last = ds.rows["date"].min().date(), ds.rows["date"].max().date()
    end = last if (last + timedelta(days=1)).day == 1 else last.replace(day=1) - timedelta(days=1)
    b = Period(end.replace(day=1), end) if end > first else Period(last, last)
    for prev in (date(b.start.year - 1, b.start.month, 1), (b.start - timedelta(days=1)).replace(day=1)):
        if prev >= first.replace(day=1) and prev < b.start:
            nxt = (prev + timedelta(days=32)).replace(day=1)
            return {"a": [str(max(prev, first)), str(nxt - timedelta(days=1))], "b": [str(b.start), str(b.end)], "first": str(first), "last": str(last)}
    half = (last - first).days // 2
    return {"a": [str(first), str(first + timedelta(days=half))], "b": [str(first + timedelta(days=half + 1)), str(last)], "first": str(first), "last": str(last)}


def save(ds: Dataset, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    ds.rows.to_csv(folder / "rows.csv", index=False)
    if len(ds.drivers.columns):
        ds.drivers.rename_axis("date").to_csv(folder / "drivers.csv")
    (folder / "meta.json").write_text(json.dumps({"dims": ds.dims, "name": ds.name, "unit": ds.unit, "note": ds.note, "fee_name": ds.fee_name}), encoding="utf-8")


def load(folder: Path) -> Dataset:
    m = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    rows = pd.read_csv(folder / "rows.csv", dtype={d: str for d in m["dims"]}, keep_default_na=False)
    p = folder / "drivers.csv"
    drv = pd.read_csv(p, index_col="date", parse_dates=True) if p.exists() else pd.DataFrame()
    return Dataset(rows, m["dims"], drv, name=m["name"], unit=m["unit"], note=m["note"], fee_name=m.get("fee_name", ""))
