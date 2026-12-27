import time

import pytest
from fastapi.testclient import TestClient

from evidrant import intake
from evidrant.agents.rules import RuleTeam
from evidrant.api import Settings, create_app
from evidrant.practice import practice


def app(tmp_path, **env):
    return create_app(Settings({"EVIDRANT_VAR": str(tmp_path), "EVIDRANT_AI": "off", **env}))


@pytest.fixture
def web(tmp_path):
    with TestClient(app(tmp_path)) as c:
        yield c


def finish(c, run):
    for _ in range(300):
        r = c.get(f"/api/runs/{run}").json()
        if r["report"] and r["report"]["stopped"]:
            return r
        time.sleep(0.05)
    raise AssertionError("did not finish")


def csv_of(ds):
    r = ds.rows.merge(ds.drivers["rain_mm"].rename_axis("date").reset_index(), on="date")
    r["date"] = r["date"].dt.strftime("%d/%m/%Y")
    r["revenue"] = r["cents"].map(lambda c: f"${c / 100:,.2f}")
    return r.rename(columns={"n": "orders"})[["date", "channel", "region", "orders", "revenue", "rain_mm"]].to_csv(index=False).encode()


def test_example_from_start_to_report(web):
    run = web.post("/api/runs", json={"source": "practice"}).json()["id"]
    r = finish(web, run)
    rep = r["report"]
    assert sum(c["cents"] for c in rep["causes"]) + rep["unexplained"] == rep["change"]
    assert all(e["text"] for e in r["events"] if e["type"] != "round_done") and rep["headline"].startswith("The total fell")
    k = rep["causes"][0]["key"]
    less = web.get(f"/api/runs/{run}", params={"without": k}).json()["report"]
    assert less["removed"] == [k] and sum(c["cents"] for c in less["causes"]) + less["unexplained"] == rep["change"]
    assert less["stopped"].startswith("You rejected 1 cause,")
    assert "Total change" in web.get(f"/api/runs/{run}/report.md").text
    assert web.delete(f"/api/runs/{run}").json() == {"ok": True} and web.get(f"/api/runs/{run}").status_code == 404


def test_own_file_gives_the_same_answer_as_the_source(web, tmp_path):
    up = web.post("/api/uploads", files={"file": ("shop.csv", csv_of(practice()))}).json()
    s = up["suggest"]
    assert (s["date"], s["date_format"], s["amount"], s["count"], s["groups"]) == ("date", "%d/%m/%Y", "revenue", "orders", ["channel", "region"])
    made = web.post(f"/api/uploads/{up['id']}/columns", json={**s, "factors": ["rain_mm"]}).json()
    assert made["skipped_rows"] == 0
    per = {"a": ["2025-03-01", "2025-03-31"], "b": ["2026-03-01", "2026-03-31"]}
    r = finish(web, web.post("/api/runs", json={"source": made["source"], **per}).json()["id"])["report"]
    assert r["change"] == -5526186 and "driver:rain_mm" in [c["key"] for c in r["causes"]]


@pytest.mark.parametrize("body,says", [
    (b"", "empty"), (b"a\n1\n", "one column"), (b"x,y\nhello,world\n", "date column"), (b"date,name\n2026-01-01,bob\n", "amount column"),
    (b"date,date\n2026-01-01,3\n", "own name"), (b"date,amount\n", "no rows"), ("dåte,amount\n2026-01-01,1\n".encode("latin-1"), "UTF-8"),
    (b"\x00\x01\x02", "not a CSV"),
])
def test_broken_files_get_helpful_messages(web, tmp_path, body, says):
    r = web.post("/api/uploads", files={"file": ("x.csv", body)})
    assert r.status_code == 422 and says in r.json()["detail"], r.text
    assert not list((tmp_path / "uploads").iterdir())


def test_money_dates_and_hostile_text(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text('when,amount,who\n2026-01-01 10:30,"$1,000.50","x\'); DROP TABLE t;--"\n2026-01-02T09:00:00,(20.25),"=cmd()"\n', encoding="utf-8")
    ds, _ = intake.build(p, date_col="when", date_format="%Y-%m-%d", amount="amount", count=None, groups=["who"], factors=[])
    assert sorted(ds.rows["cents"]) == [-2025, 100050]


def test_ambiguous_dates_are_flagged(web):
    r = web.post("/api/uploads", files={"file": ("x.csv", b"date,amount\n01/02/2026,5\n03/04/2026,6\n")}).json()
    assert r["date_is_ambiguous"]


def test_bad_requests(web):
    assert web.get("/api/runs/..%2F..%2Fetc%2Fpasswd").status_code == 404
    assert web.get("/api/runs/nope").status_code == 404
    assert web.post("/api/runs", json={"source": "practice", "sql": "x"}).status_code == 422
    assert web.post("/api/runs", content=b"x" * 10, headers={"content-length": str(10**9)}).status_code == 413


def test_hourly_limit(tmp_path):
    with TestClient(app(tmp_path, EVIDRANT_RUNS_PER_HOUR="1")) as c:
        assert c.post("/api/runs", json={"source": "practice"}).status_code == 201
        assert c.post("/api/runs", json={"source": "practice"}).status_code == 429


def test_daily_cap_counts_runs_in_progress(tmp_path):
    a = app(tmp_path, EVIDRANT_AI="auto", OPENAI_API_KEY="test", EVIDRANT_DAY_USD="1.0", EVIDRANT_RUN_USD="0.6")
    r = a.state.runner
    assert r.ai_allowed()
    r.busy["x"] = True
    assert not r.ai_allowed()


def test_total_cap_holds_on_a_new_day_and_after_deleting_a_run(tmp_path):
    r = app(tmp_path, EVIDRANT_AI="auto", OPENAI_API_KEY="test").state.runner
    assert r.ai_allowed()
    r.store.create("x", {"source": "practice"})
    r.store.append("x", "found", {"usage": {"usd": 1.9}})
    r.store._db.execute("UPDATE spend SET day='2020-01-01'")
    r.store.delete_run("x")
    assert r.store.spent_today() == 0 and not r.ai_allowed()


def test_paid_ai_needs_the_judge_code(tmp_path):
    """The team here fails the test if it is ever called without the code."""
    used = []

    class Paid(RuleTeam):
        def investigate(self, b):
            used.append(b.agent)
            return super().investigate(b)

    cfg = Settings({"EVIDRANT_VAR": str(tmp_path), "OPENAI_API_KEY": "test", "EVIDRANT_AI_CODE": "a/b+c="})
    with TestClient(create_app(cfg, Paid())) as c:
        for h in ({}, {"X-AI-Code": "wrong"}):
            assert c.get("/api/status", headers=h).json()["ai"] is False
            run = c.post("/api/runs", json={"source": "practice", "ai": True}, headers=h).json()["id"]
            assert finish(c, run)["config"]["ai"] is False
        assert not used
        h = {"X-AI-Code": "a/b+c="}
        assert c.get("/api/status", headers=h).json()["ai"] is True
        finish(c, c.post("/api/runs", json={"source": "practice"}, headers=h).json()["id"])
        assert used


def test_run_interrupted_by_a_restart_is_finished_later(tmp_path):
    a = app(tmp_path)
    r = a.state.runner
    r.store.create("ab" * 16, {"source": "practice", "name": "n", "note": "", "ai": False, "a": ["2025-03-01", "2025-03-31"], "b": ["2026-03-01", "2026-03-31"]})
    r.store.append("ab" * 16, "started", {"before": 1, "after": 2, "change": 1})
    with TestClient(app(tmp_path)) as c:
        assert finish(c, "ab" * 16)["report"]["causes"]


def test_a_fee_column_in_a_customers_file_is_found(web):
    rows = ["date,store,amount,delivery_fee"]
    import datetime as dt
    for i in range(150):
        d, fee = dt.date(2026, 1, 1) + dt.timedelta(i), 3 if i >= 120 else 0
        rows += [f"{d},{s},{20 + (i * 7 + k) % 5 + fee},{fee}" for s in ("North", "South") for k in range(6)]
    up = web.post("/api/uploads", files={"file": ("x.csv", "\n".join(rows).encode())}).json()
    assert up["suggest"]["fee"] == "delivery_fee"
    src = web.post(f"/api/uploads/{up['id']}/columns", json=up["suggest"]).json()["source"]
    run = web.post("/api/runs", json={"source": src, "a": ["2026-04-01", "2026-04-30"], "b": ["2026-05-01", "2026-05-30"]}).json()["id"]
    got = {c["key"]: c["cents"] for c in finish(web, run)["report"]["causes"]}
    assert got["charge"] == 30 * 12 * 300


def test_real_example_runs(web):
    r = finish(web, web.post("/api/runs", json={"source": "taxi"}).json()["id"])["report"]
    assert r["change"] == 946673905 and "charge" in [c["key"] for c in r["causes"]]
