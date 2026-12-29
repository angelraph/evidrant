import pytest

from evidrant.dataset import Comparison
from evidrant.practice import A, B, practice
from evidrant.skeptic import review
from tests.test_ledger import C


@pytest.fixture(scope="module")
def cmp():
    return Comparison(practice(), A, B)


@pytest.mark.parametrize("claim,grade", [
    (C("driver", driver="rain_mm"), "supported"),
    (C("price", mode="flat", where={"channel": "Web"}), "supported"),
    (C("volume", where={"channel": "Partner"}), "located"),
    (C("missing_days"), "supported"),
    (C("price", mode="flat", where={"channel": "Store"}), "rejected"),
    (C("driver", driver="nonsense"), "rejected"),
    (C("event", dates=["2020-01-01"]), "rejected"),
    (C("price", mode="flat", where={"channel": "Moon"}), "rejected"),
])
def test_grades(cmp, claim, grade):
    v = review(cmp, [], claim)
    assert v.grade == grade, v


def test_same_cause_twice_is_refused(cmp):
    c = C("missing_days")
    assert review(cmp, [c], c).grade == "rejected"


def test_a_factor_with_no_real_effect_is_rarely_believed():
    """Temperature does nothing in the practice data, so believing it is a false alarm."""
    hits = [review(Comparison(practice(seed=s), A, B), [], C("driver", driver="temperature_c")).grade for s in range(12)]
    assert hits.count("supported") <= 1, hits


def test_ordinary_months_produce_few_causes():
    """Regression: an ordinary month once came back with 'unusual days' and a 0.2% price dip."""
    from bench.planted import one
    rows = [one((s, "nothing", "remainder", False)) for s in range(4)]
    assert sum(len(r["false"]) for r in rows) <= 4 and not any("supported" in f for r in rows for f in r["false"])


def test_chance_matches_the_t_table_and_counts_the_search():
    from evidrant.skeptic import chance
    assert chance(2.228, [1.0] * 10, 1) == pytest.approx(0.05, abs=0.001)      # published t value for 10 degrees of freedom
    assert chance(2.228, [1.0] * 10, 4) == pytest.approx(0.20, abs=0.004)


def _hunt(seed, *hidden):
    from evidrant import blind
    from evidrant.agents.rules import RuleTeam
    from evidrant.engine import Engine, fold
    from evidrant.events import Store
    from evidrant.skeptic import blind_spots
    r = blind.Recipe(seed=seed, hidden=blind.HIDE.validate_python([{"kind": "volume", "where": w, "percent": p} for w, p in hidden]))
    cmp, store = Comparison(blind.build(r), A, B), Store()
    rep = Engine(store, cmp, RuleTeam()).run("r")
    return blind.score(r, rep), blind_spots(cmp, fold(store.events("r"))[0].accepted), rep


def test_changes_that_cross_are_both_found_and_measured():
    """Regression: a change in one channel and one in a region share some orders, and used to hide each other."""
    for seed, up, down in ((900, 20, -15), (901, -20, 15), (902, 25, 20)):
        s, _, rep = _hunt(seed, ("Web", up), ("North", down))
        assert [h["found"] for h in s["hidden"]] == [True, True], (seed, s["hidden"])
        assert all(abs(h["cents"] - h["true_cents"]) < 0.4 * abs(h["true_cents"]) for h in s["hidden"]), s["hidden"]
        assert sum(c["cents"] for c in rep["causes"]) + rep["unexplained"] == rep["change"]


def test_says_what_it_could_miss():
    s, spots, _ = _hunt(903, ("Web", 25))
    names = {g["key"] for g in spots}
    assert s["hidden"][0]["found"] and "volume:channel=Web" not in names and {"volume:channel=Store", "volume:region=North"} <= names
    assert all(1 < g["percent"] < 40 for g in spots) and [g["percent"] for g in spots] == sorted(g["percent"] for g in spots)
