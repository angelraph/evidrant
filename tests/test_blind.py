"""The blind test must be fair: sealed first, unknown to the agents, exact to score, and easy to check."""
import hashlib
import json

import numpy as np
import pytest

from evidrant import blind, intake
from evidrant.agents.rules import RuleTeam
from evidrant.api import Settings, create_app
from evidrant.dataset import Comparison
from evidrant.practice import A, B
from tests.test_api import go, post, web  # noqa: F401

BIG = [{"kind": "price", "where": "Web", "percent": 20}, {"kind": "volume", "where": "East", "percent": -30}, {"kind": "closed", "days": 2}]


def test_same_recipe_same_rows_and_seal():
    r = blind.Recipe(seed=5, hidden=blind.HIDE.validate_python(BIG), salt="x")
    again = blind.Recipe.model_validate_json(r.text())
    assert blind.build(r).rows.equals(blind.build(again).rows) and r.seal() == again.seal() == hashlib.sha256(r.text().encode()).hexdigest()
    assert r.seal() != blind.Recipe(seed=5, hidden=r.hidden, salt="y").seal()


def test_true_amounts_add_up_to_the_noise_free_change():
    """With many shops the random noise averages out, so the true amounts must match the real change."""
    gaps = []
    for seed in range(12):
        r = blind.Recipe(seed=seed, hidden=blind.HIDE.validate_python(BIG))
        c = Comparison(blind.build(r), A, B)
        gaps.append((c.delta - sum(blind.truth(r).values())) / c.total_a)
    assert abs(np.mean(gaps)) < 0.01


def test_finds_what_a_visitor_hides(web):
    r = go(web, {"source": "blind", "hide": BIG})
    s = r["blind"]
    assert s["seal"] == r["config"]["seal"] == hashlib.sha256(s["opened"].encode()).hexdigest()
    assert [h["found"] for h in s["hidden"]] == [True, True, True]
    assert all(abs(h["cents"] - h["true_cents"]) < 0.35 * abs(h["true_cents"]) for h in s["hidden"])


def test_nothing_about_the_answer_leaves_before_the_end(web):
    r = go(web, {"source": "blind", "hide": BIG})
    before = json.dumps([r["config"], r["events"]])
    assert "percent\": 20" not in before and "salt" not in before and "opened" not in before


def test_agents_never_receive_the_recipe(tmp_path):
    seen = []

    class Spy(RuleTeam):
        def investigate(self, b):
            seen.append(b)
            return super().investigate(b)
    from fastapi.testclient import TestClient
    app = create_app(Settings({"EVIDRANT_VAR": str(tmp_path), "OPENAI_API_KEY": "test"}), team=Spy())
    with TestClient(app) as c:
        go(c, {"source": "blind", "hide": BIG, "ai": True})
    assert seen
    for b in seen:
        d = b.cmp.ds
        assert set(vars(b)) == {"agent", "lever", "cmp", "settlement", "accepted", "refused"}
        assert not any(isinstance(v, blind.Recipe) for v in [*vars(d).values(), *b.cmp.memo.values()]) and "hid" not in (d.note + d.name).lower()


def test_surprise_is_sealed_and_changes(web):
    a, b = (go(web, {"source": "blind"}) for _ in range(2))
    assert a["config"]["seal"] != b["config"]["seal"] and len(a["blind"]["hidden"]) <= 3


def test_nothing_hidden_is_allowed(web):
    assert go(web, {"source": "blind", "hide": []})["blind"]["hidden"] == []


@pytest.mark.parametrize("hide", [BIG[:1] * 2, [{"kind": "price", "where": "East", "percent": 5}], [{"kind": "price", "where": "Web", "percent": 0}],
                                  [{"kind": "price", "where": "Web", "percent": 900}], [*BIG, {"kind": "rain"}]])
def test_bad_choices_are_refused(web, hide):
    assert post(web, {"source": "blind", "hide": hide}).status_code == 422


def test_rows_can_be_downloaded_and_read_back(web, tmp_path):
    r = go(web, {"source": "blind", "hide": BIG})
    res = web.post("/api/blind/rows", data={"recipe": r["blind"]["opened"]})
    p = tmp_path / "x.csv"
    p.write_bytes(res.content)
    s = intake.inspect(p)["suggest"]
    assert res.status_code == 200 and s["date"] == "date" and s["amount"] == "revenue"
    assert web.post("/api/blind/rows", data={"recipe": "{}"}).status_code == 422


def test_a_tiny_price_wobble_is_not_a_cause():
    from evidrant.claims import PriceClaim
    from evidrant.skeptic import review
    c = Comparison(blind.build(blind.Recipe(seed=1002, hidden=())), A, B)
    v = review(c, [], PriceClaim(title="Average price fell", reason="Largest gap here", mode="flat", where={"region": "South"}))
    assert v.grade == "rejected"