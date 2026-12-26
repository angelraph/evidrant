from datetime import date
from itertools import permutations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings, strategies as st

from evidrant.claims import parse_claim
from evidrant.dataset import Comparison, Dataset, Period
from evidrant.ledger import settle, shapley, to_cents
from evidrant.practice import A, B, practice


def C(kind, **k):
    return parse_claim({"kind": kind, "title": "some title", "reason": "some reason", **k})


POOL = [C("calendar"), C("missing_days"), C("driver", driver="rain_mm"), C("driver", driver="temperature_c"),
        C("price", mode="flat", where={"channel": "Web"}), C("price", mode="percent"),
        C("volume", where={"channel": "Partner"}), C("volume"), C("volume", where={"region": "East"}), C("entry_exit")]


@pytest.fixture(scope="session")
def cmp():
    return Comparison(practice(), A, B)


@settings(max_examples=60, deadline=None)
@given(st.permutations(POOL), st.integers(0, 6))
def test_always_adds_up_and_order_never_matters(order, k):
    c = Comparison(DS, A, B)
    pick = order[:k]
    one, two = settle(c, pick), settle(c, pick[::-1])
    assert sum(one.amounts.values()) + one.unexplained == c.delta
    assert one.amounts == two.amounts


DS = practice()


def test_every_order_of_four_causes_is_identical(cmp):
    want = settle(cmp, POOL[:4]).amounts
    assert all(settle(cmp, list(p)).amounts == want for p in permutations(POOL[:4]))


def test_gaps_are_a_true_split_of_what_is_left(cmp):
    for claims in ([], POOL[:3], POOL[4:9]):
        s = settle(cmp, claims)
        assert sum(s.gaps.values()) == pytest.approx(s.unexplained, abs=2)


def test_overlapping_claims_do_not_count_the_same_sales_twice(cmp):
    inner, outer = C("volume", where={"channel": "Partner"}), C("volume")
    both = sum(settle(cmp, [inner, outer]).amounts.values())
    target = settle(cmp, []).gaps["volume"]
    alone = sum(settle(cmp, [c]).amounts[c.key()] for c in (inner, outer))
    assert abs(both - target) < abs(alone - target)


def test_shapley_matches_hand_worked_example():
    # 10 days at 10/day and price 100, then 12/day at price 110. Extra from both together is 2*10*10 days = 2000.
    days = pd.date_range("2026-01-05", periods=28)
    rows = pd.DataFrame({"date": days, "g": "x", "n": [10] * 14 + [12] * 14, "cents": [1000] * 14 + [1320] * 14})
    c = Comparison(Dataset(rows, ["g"]), Period(date(2026, 1, 5), date(2026, 1, 18)), Period(date(2026, 1, 19), date(2026, 2, 1)))
    s = settle(c, [C("volume"), C("price", mode="percent")])
    assert s.amounts == {"volume:*": 14 * 210, "price:*": 14 * 110} and s.unexplained == 0


@given(st.lists(st.floats(-1e9, 1e9), min_size=1, max_size=6))
def test_rounding_is_exact(xs):
    d = {str(i): x for i, x in enumerate(xs)}
    t = round(sum(xs))
    r = to_cents(d, t)
    assert sum(r.values()) == t and all(abs(r[k] - d[k]) <= 2 for k in d)


def test_refunds_new_groups_and_zero_change():
    days = pd.date_range("2026-01-01", periods=40)
    rows = [(d, "old" if i < 20 else "new", 1, -500) for i, d in enumerate(days)] + [(d, "same", 2, 200) for d in days]
    c = Comparison(Dataset(pd.DataFrame(rows, columns=["date", "g", "n", "cents"]), ["g"]),
                   Period(date(2026, 1, 1), date(2026, 1, 20)), Period(date(2026, 1, 21), date(2026, 2, 9)))
    s = settle(c, [C("calendar"), C("entry_exit")])
    assert c.delta == 0 and sum(s.amounts.values()) + s.unexplained == 0
    assert all(np.isfinite(v) for v in s.gaps.values())


def test_bad_periods_are_refused():
    with pytest.raises(ValueError, match="overlap"):
        Comparison(DS, A, Period(date(2025, 3, 20), date(2025, 4, 2)))
    with pytest.raises(ValueError, match="no data"):
        Comparison(DS, A, Period(date(2030, 1, 1), date(2030, 1, 31)))
