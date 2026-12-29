"""The numbers people read must be the numbers that were saved, and every link inside the repository must work."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
read = lambda p: (ROOT / p).read_text(encoding="utf-8")
PAGES = [ROOT / "README.md", ROOT / "CREDITS.md", ROOT / "recordings" / "README.md", *sorted((ROOT / "docs").glob("*.md"))]


def test_blind_test_numbers():
    s = json.loads(read("bench/results/blind.json"))["summary"]
    found, wrong, error = f"{s['found']:,} of {s['hidden']:,}", f"{s['tests_with_a_wrong_cause']} of", f"{100 * s['amount_error_when_found']:.1f}%"
    big = [v for k, v in s["by_size"].items() if k != "5-9%"]
    most = f"{sum(v['found'] for v in big)} of {sum(v['hidden'] for v in big)}"
    small = f"{s['by_size']['5-9%']['found']} of {s['by_size']['5-9%']['hidden']}"
    for page in ("README.md", "docs/EVIDENCE.md", "docs/DEVPOST.md"):
        t = read(page)
        assert found in t and wrong in t and error in t and f"{s['tests']}" in t, page
    assert most in read("README.md") and small in read("README.md") and most in read("docs/DEVPOST.md")
    t = read("docs/EVIDENCE.md")
    assert all(f"{v['found']} of {v['hidden']}" in t for v in s["by_size"].values())
    assert f"all {s['by_kind']['closed']['hidden']} closures and all {s['by_kind']['rain']['hidden']} rainy months" in t
    assert s["by_kind"]["closed"]["found"] == s["by_kind"]["closed"]["hidden"] and s["by_kind"]["rain"]["found"] == s["by_kind"]["rain"]["hidden"]
    misses = s["by_kind"]["volume"]["hidden"] - s["by_kind"]["volume"]["found"]
    assert misses == s["hidden"] - s["found"] and f"{misses} changes were missed" in t
    assert s["missed_and_not_warned"] == 0 and s["wrong_called_proven"] == 0 and s["totals_exact"]
    assert f"In {s['nothing_hidden_and_a_wrong_cause']} of those tests, nothing had been hidden" in t


def test_steering_numbers():
    s, t = json.loads(read("bench/results/rules.json"))["summary"], read("docs/EVIDENCE.md")
    a, b = s["remainder"], s["round_robin"]
    wrong = lambda r: r["false_causes_when_planted"] + r["false_causes_when_nothing_happened"]
    assert f"| Agent turns needed | {a['agent_turns']} | {b['agent_turns']} |" in t
    assert f"| Planted causes found | {a['planted_found']} | {b['planted_found']} |" in t
    assert f"| Average error in amounts | {100 * a['amount_error']:.1f}% | {100 * b['amount_error']:.1f}% |" in t
    assert f"| Wrong causes accepted | {wrong(a)} | {wrong(b)} |" in t
    assert f"{100 * (1 - a['agent_turns'] / b['agent_turns']):.0f}% fewer turns" in t


def test_taxi_numbers():
    from evidrant.agents.rules import RuleTeam
    from evidrant.api import example
    from evidrant.dataset import Comparison
    from evidrant.engine import Engine
    from evidrant.events import Store
    r = Engine(Store(), Comparison(*example("taxi")), RuleTeam()).run("r")
    t, money = read("docs/EVIDENCE.md"), lambda c: f"{'-' if c < 0 else '+'}${abs(c) / 100:,.0f}"
    for cents in [c["cents"] for c in r["causes"]] + [r["unexplained"]]:
        assert f"| {money(cents)} |" in t, money(cents)
    assert money(r["change"])[1:] in read("README.md")
    fee = next(c["cents"] for c in r["causes"] if c["kind"] == "charge" or c["key"] == "charge")
    assert money(fee)[1:] in read("web/src/Pages.tsx")


def test_ai_runs():
    t = read("docs/EVIDENCE.md")
    for name in ("blind-test-live-ai-2", "blind-test-live-ai"):
        d = json.loads(read(f"recordings/{name}.ndjson").strip().splitlines()[-1])
        hidden = d["blind"]["hidden"]
        assert f"Found {sum(h['found'] for h in hidden)} of {len(hidden)} hidden changes, no wrong cause" in t and all(a["real"] for a in d["blind"]["also"])
        assert f"${d['report']['usd']:.4f}" in t
    for name in ("new-york-taxis", "practice-shop"):
        assert f"${json.loads(read(f'recordings/{name}.json'))['report']['usd']:.3f}" in t


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name if p.parent != ROOT / "recordings" else "recordings")
def test_links_inside_the_repository_work(page):
    text = page.read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|href)="([^"]+)"', text)
    for link in links:
        if re.match(r"[a-z]+:", link):
            continue
        path, _, anchor = link.partition("#")
        target = (page.parent / path).resolve() if path else page
        assert target.exists(), link
        if anchor:
            heads = [re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)]
            assert anchor in heads, link
