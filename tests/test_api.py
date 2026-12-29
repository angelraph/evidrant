import datetime as dt
import gzip
import json

import pytest
from fastapi.testclient import TestClient

from evidrant import intake
from evidrant.agents.rules import RuleTeam
from evidrant.api import Settings, create_app
from evidrant.practice import practice

SHOP = {"date": "date", "date_format": "%d/%m/%Y", "amount": "revenue", "count": "orders", "groups": ["channel", "region"]}
MARCH = {"a": ["2025-03-01", "2025-03-31"], "b": ["2026-03-01", "2026-03-31"]}


def app(tmp_path, **env):
    return create_app(Settings({"EVIDRANT_VAR": str(tmp_path), "EVIDRANT_AI": "off", **env}))


@pytest.fixture
def web(tmp_path):
    with TestClient(app(tmp_path)) as c:
        yield c


def post(c, spec, body=None, **kw):
    return c.post("/api/runs", data={"spec": json.dumps(spec)}, files={"file": ("x.csv", body)} if body else None, **kw)


def go(c, spec, body=None, **kw):
    r = post(c, spec, body, **kw)
    assert r.status_code == 200, r.text
    lines = [json.loads(x) for x in r.text.splitlines()]
    assert "report" in lines[-1], lines[-1]
    return {"config": lines[0]["config"], "events": [x["event"] for x in lines[1:-1]], **lines[-1]}


def csv_of(ds):
    r = ds.rows.merge(ds.drivers["rain_mm"].rename_axis("date").reset_index(), on="date")
    r["date"] = r["date"].dt.strftime("%d/%m/%Y")
    r["revenue"] = r["cents"].map(lambda c: f"${c / 100:,.2f}")
    return r.rename(columns={"n": "orders"})[["date", "channel", "region", "orders", "revenue", "rain_mm"]].to_csv(index=False).encode()


def test_example_from_start_to_report(web):
    r = go(web, {"source": "practice"})
    rep = r["report"]
    assert sum(c["cents"] for c in rep["causes"]) + rep["unexplained"] == rep["change"]
    assert all(e["text"] for e in r["events"] if e["type"] != "round_done") and rep["headline"].startswith("The total fell")
    assert rep["blind_spots"] and all(g["percent"] > 0 for g in rep["blind_spots"])
    assert [e["seq"] for e in r["events"]] == list(range(1, len(r["events"]) + 1)) and r["events"][-1]["type"] == "stopped"


def test_every_way_of_rejecting_causes_still_adds_up(web):
    r = go(web, {"source": "practice"})
    keys = {c["key"] for c in r["report"]["causes"]}
    assert len(r["variants"]) == 2 ** len(keys) - 1
    for gone, v in r["variants"].items():
        assert set(v["cents"]) == keys - set(gone.split("|")) and sum(v["cents"].values()) + v["unexplained"] == r["report"]["change"]
        assert v["stopped"].startswith(f"You rejected {len(gone.split('|'))} cause")


def test_own_file_gives_the_same_answer_as_the_source_and_leaves_nothing_behind(web, tmp_path, monkeypatch):
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(temp))
    body = csv_of(practice())
    s = web.post("/api/inspect", files={"file": ("shop.csv", body)}).json()["suggest"]
    assert {k: s[k] for k in SHOP} == SHOP
    cols = {**s, "factors": ["rain_mm"]}
    made = web.post("/api/columns", files={"file": ("shop.csv", gzip.compress(body))}, data={"columns": json.dumps(cols)}).json()
    assert made["skipped_rows"] == 0 and made["periods"]["last"] == "2026-04-30"
    r = go(web, {"source": "file", "columns": cols, **MARCH}, gzip.compress(body))["report"]
    assert r["change"] == -5526186 and "driver:rain_mm" in [c["key"] for c in r["causes"]]
    assert not list(temp.iterdir())


@pytest.mark.parametrize("body,says", [
    (b"", "empty"), (b"a\n1\n", "one column"), (b"x,y\nhello,world\n", "date column"), (b"date,name\n2026-01-01,bob\n", "amount column"),
    (b"date,date\n2026-01-01,3\n", "own name"), (b"date,amount\n", "no rows"), ("dåte,amount\n2026-01-01,1\n".encode("latin-1"), "UTF-8"),
    (b"\x00\x01\x02", "not a CSV"),
])
def test_broken_files_get_helpful_messages(web, body, says):
    r = web.post("/api/inspect", files={"file": ("x.csv", body)})
    assert r.status_code == 422 and says in r.json()["detail"], r.text


def test_money_dates_and_hostile_text(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text('when,amount,who\n2026-01-01 10:30,"$1,000.50","x\'); DROP TABLE t;--"\n2026-01-02T09:00:00,(20.25),"=cmd()"\n', encoding="utf-8")
    ds, _ = intake.build(p, date_col="when", date_format="%Y-%m-%d", amount="amount", count=None, groups=["who"], factors=[])
    assert sorted(ds.rows["cents"]) == [-2025, 100050]


def test_ambiguous_dates_are_flagged(web):
    r = web.post("/api/inspect", files={"file": ("x.csv", b"date,amount\n01/02/2026,5\n03/04/2026,6\n")}).json()
    assert r["date_is_ambiguous"]


def test_bad_requests(web):
    assert web.get("/api/nope").status_code == 404 and web.get("/..%2F..%2Fpyproject.toml").status_code in (404, 503)
    for bad in ({"source": "practice", "sql": "x"}, {"source": "../etc"}, {"source": "file"}, {"source": "file", "columns": SHOP, **MARCH},
                {"source": "practice", "a": ["2025-03-31", "2025-03-01"]}, {"source": "practice", "log": [{"seq": 1, "at": 0, "type": "judged", "data": {}}]}):
        assert post(web, bad).status_code == 422, bad
    assert web.post("/api/runs", content=b"x" * 10, headers={"content-length": str(10**9)}).status_code == 413


def test_a_tiny_file_that_unpacks_to_a_huge_one_is_refused(web):
    bomb = gzip.compress(b"0" * (intake.MAX_BYTES + 10))
    assert len(bomb) < 100_000 and web.post("/api/inspect", files={"file": ("x.csv", bomb)}).status_code == 413
    assert web.post("/api/inspect", files={"file": ("x.csv", gzip.compress(b"date,amount\n2026-01-01,1\n")[:-9])}).status_code == 422


def test_hourly_limit(tmp_path):
    with TestClient(app(tmp_path, EVIDRANT_RUNS_PER_HOUR="1")) as c:
        assert post(c, {"source": "practice"}).status_code == 200
        assert post(c, {"source": "practice"}).status_code == 429


def test_daily_cap_counts_runs_in_progress(tmp_path):
    g = app(tmp_path, EVIDRANT_AI="auto", OPENAI_API_KEY="test", EVIDRANT_DAY_USD="1.0", EVIDRANT_RUN_USD="0.6").state.guard
    assert g.take() and not g.take()
    g.give_back()
    assert g.take()


def test_total_cap_holds_on_a_new_day(tmp_path):
    g = app(tmp_path, EVIDRANT_AI="auto", OPENAI_API_KEY="test").state.guard
    assert g.ai_allowed()
    g.store.add_spend("x", 1.9)
    g.store._db.execute("UPDATE spend SET day='2020-01-01'")
    assert g.store.spent_today() == 0 and not g.ai_allowed()


def test_vercel_only_offers_paid_ai_by_clear_choice(tmp_path):
    env = {"EVIDRANT_VAR": str(tmp_path), "OPENAI_API_KEY": "test", "VERCEL": "1"}
    assert not Settings(env).ai_on and Settings({**env, "EVIDRANT_AI_CODE": "x"}).ai_on and Settings({**env, "EVIDRANT_PUBLIC_AI": "1"}).ai_on


class Paid(RuleTeam):
    """Stands in for the paid model and counts its calls."""
    def __init__(self):
        super().__init__()
        self.used = []

    def investigate(self, b):
        self.used.append(b.agent)
        f = super().investigate(b)
        f.usage = {"usd": 0.001}
        return f


def test_paid_ai_needs_the_judge_code_and_is_counted(tmp_path):
    team = Paid()
    a = create_app(Settings({"EVIDRANT_VAR": str(tmp_path), "OPENAI_API_KEY": "test", "EVIDRANT_AI_CODE": "a/b+c="}), team)
    with TestClient(a) as c:
        for h in ({}, {"X-AI-Code": "wrong"}):
            assert c.get("/api/status", headers=h).json()["ai"] is False
            assert go(c, {"source": "practice", "ai": True}, headers=h)["config"]["ai"] is False
        assert not team.used
        h = {"X-AI-Code": "a/b+c="}
        assert c.get("/api/status", headers=h).json()["ai"] is True
        assert go(c, {"source": "practice"}, headers=h)["config"]["ai"] is False and not team.used
        go(c, {"source": "practice", "ai": True}, headers=h)
        assert team.used and a.state.guard.paid == 0
        assert a.state.guard.store.spent_today() == pytest.approx(0.001 * len(team.used))


def test_interrupted_run_carries_on_without_repeating_work(tmp_path):
    team = Paid()
    a = create_app(Settings({"EVIDRANT_VAR": str(tmp_path), "OPENAI_API_KEY": "test"}), team)
    with TestClient(a) as c:
        full = go(c, {"source": "practice", "ai": True})
        n, cut = len(team.used), next(i for i, e in enumerate(full["events"]) if e["type"] == "found") + 1
        rest = go(c, {"source": "practice", "ai": True, "log": full["events"][:cut]})
        assert len(team.used) == 2 * n - 1 and rest["events"][0]["seq"] == cut + 1
        assert {k: v for k, v in rest["report"].items()} == full["report"]


def test_a_fee_column_in_a_customers_file_is_found(web):
    rows = ["date,store,amount,delivery_fee"]
    for i in range(150):
        d, fee = dt.date(2026, 1, 1) + dt.timedelta(i), 3 if i >= 120 else 0
        rows += [f"{d},{s},{20 + (i * 7 + k) % 5 + fee},{fee}" for s in ("North", "South") for k in range(6)]
    body = "\n".join(rows).encode()
    s = web.post("/api/inspect", files={"file": ("x.csv", body)}).json()["suggest"]
    assert s["fee"] == "delivery_fee"
    r = go(web, {"source": "file", "columns": s, "a": ["2026-04-01", "2026-04-30"], "b": ["2026-05-01", "2026-05-30"]}, body)["report"]
    assert {c["key"]: c["cents"] for c in r["causes"]}["charge"] == 30 * 12 * 300


def test_real_example_runs_for_any_two_months(web):
    r = go(web, {"source": "taxi"})["report"]
    assert r["change"] == 946673905 and "charge" in [c["key"] for c in r["causes"]]
    r = go(web, {"source": "taxi", "a": ["2023-10-01", "2023-10-31"], "b": ["2025-03-01", "2025-03-31"]})["report"]
    assert sum(c["cents"] for c in r["causes"]) + r["unexplained"] == r["change"]


def test_files_built_into_the_website_match_the_engine():
    from bench import web_data as w
    assert json.loads((w.SRC / "first.json").read_text(encoding="utf-8")) == json.loads(json.dumps(w.first()))
    assert json.loads((w.SRC / "agents.json").read_text(encoding="utf-8")) == w.agents()
    assert json.loads((w.SRC / "examples.json").read_text(encoding="utf-8")) == w.examples()
    assert json.loads((w.SRC / "bench.json").read_text(encoding="utf-8")) == w.bench()
    assert json.loads((w.SRC / "daily.json").read_text(encoding="utf-8")) == w.daily()
    for n, which in (("new-york-taxis.json", "taxi"), ("practice-shop.json", "practice")):
        assert json.loads((w.SAVED / n).read_text(encoding="utf-8")) == w.saved(w.ROOT / "recordings" / n, which)
