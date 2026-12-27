import json
from pathlib import Path

import pytest

from evidrant.agents.rules import RuleTeam
from evidrant.api import EXAMPLES, example
from evidrant.dataset import Comparison
from evidrant.engine import Engine
from evidrant.events import Store
from evidrant.ledger import settle
from tests.test_ledger import C

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def cmp():
    return Comparison(*example("taxi"))


def test_total_matches_the_cleaned_trips(cmp):
    assert (cmp.total_a, cmp.total_b) == (8032796724, 8979470629)


def test_fee_alone_matches_the_citys_records(cmp):
    """After every other change is counted, the fee must be worth what the trips say was charged."""
    true = sum(r["fee_cents"] for r in json.loads((ROOT / "data/taxi/check.json").read_text())["rows"])
    fee = float((cmp.n_b * cmp.fee_step).sum())
    assert fee == pytest.approx(true, rel=0.001)


def test_real_investigation_adds_up_and_finds_the_fee(cmp):
    s = Store()
    s.create("r", {})
    r = Engine(s, cmp, RuleTeam()).run("r")
    got = {c["key"]: c for c in r["causes"]}
    assert sum(c["cents"] for c in r["causes"]) + r["unexplained"] == r["change"] == 946673905
    assert got["charge"]["grade"] == "supported" and got["volume:payment=Flex Fare (app)"]["grade"] == "located"


def test_a_fee_and_a_price_change_are_not_counted_twice(cmp):
    both = settle(cmp, [C("charge"), C("price", mode="flat")])
    alone = settle(cmp, [C("price", mode="flat")])
    assert sum(both.amounts.values()) == pytest.approx(sum(alone.amounts.values()), rel=0.02)


def test_examples_exist():
    assert all(example(e)[0].rows["n"].sum() > 0 for e in EXAMPLES)
