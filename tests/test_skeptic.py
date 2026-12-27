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
