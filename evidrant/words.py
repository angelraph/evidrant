"""Plain sentences for people. All figures come from the ledger."""
from __future__ import annotations

from .engine import NAMES, WHY

GRADE = {"supported": "Backed by evidence", "located": "We found where, not why", "rejected": "Not counted"}
AREA = {"days": "the number of days", "volume": "how much activity there was", "price": "average prices", "entry_exit": "new or vanished groups"}
FAULT = {"rate_limited": "The AI service is busy", "timeout": "The AI service took too long", "offline": "The AI service could not be reached",
         "no_credit": "The AI account has no credit left", "no_access": "The AI service refused access", "refusal": "The AI service declined this step"}


def money(cents: int, sign: bool = False) -> str:
    s = "-" if cents < 0 else "+" if sign and cents > 0 else ""
    return f"{s}${abs(cents) / 100:,.2f}"


def sentence(e: dict) -> str:
    d, t = e["data"], e["type"]
    if t == "started":
        return f"The total went from {money(d['before'])} to {money(d['after'])}. Looking for the reasons."
    if t == "assigned":
        return f"{d['name']} agent is checking {AREA[d['lever']]}, the most promising place to look right now."
    if t == "found":
        k = len(d["claims"])
        return f"{NAMES[d['agent']]} agent proposed {k} possible cause{'s' if k > 1 else ''}." if k else f"{NAMES[d['agent']]} agent found nothing new here."
    if t == "judged":
        title = d["claim"]["title"].rstrip(".")
        g = d["verdict"]["grade"]
        if g == "rejected":
            return f"Skeptic turned down \"{title}\". {d['verdict']['how_we_know']}"
        return f"Skeptic accepted \"{title}\" at {money(d['amounts'][d['key']], True)}. {GRADE[g]}."
    if t == "agent_failed":
        return f"{FAULT.get(d['kind'], 'The AI service had a problem')}. Fixed rules took over this step."
    if t == "stopped":
        return f"Finished. {WHY[d['why']]}"
    return ""


def headline(r: dict) -> str:
    c = r["change"]
    if c == 0:
        return "The total did not change."
    pct = f" ({abs(c) / abs(r['before']):.1%})" if r["before"] else ""
    out = f"The total {'fell' if c < 0 else 'rose'} by {money(abs(c))}{pct}."
    if r["causes"]:
        top = max(r["causes"], key=lambda x: abs(x["cents"]))
        out += f" Biggest cause: {top['title'].rstrip('.')} ({money(top['cents'], True)})."
    return out + (f" {money(abs(r['unexplained']))} is still unexplained." if r["unexplained"] else " Everything is accounted for.")


def markdown(r: dict, cfg: dict) -> str:
    safe = lambda s: "".join("\\" + ch if ch in "\\`*_[]<>|#" else ch for ch in str(s).replace("\n", " "))
    a, b = cfg["a"], cfg["b"]
    out = [f"# What changed: {safe(cfg['name'])}", "", f"{a[0]} to {a[1]}, compared with {b[0]} to {b[1]}", "", safe(headline(r)), "",
           "| Cause | Amount | Confidence |", "|---|---:|---|"]
    out += [f"| {safe(c['title'])} | {money(c['cents'], True)} | {GRADE[c['grade']]} |" for c in r["causes"]]
    out += [f"| We could not explain | {money(r['unexplained'], True)} | |", f"| **Total change** | **{money(r['change'], True)}** | |", ""]
    for c in r["causes"]:
        out += [f"## {safe(c['title'])}", "", f"How we know: {safe(c['how_we_know'])}", "", f"What would change our mind: {safe(c['would_change_our_mind'])}", ""]
    if r["removed"]:
        out += ["Causes rejected by the reader: " + safe(", ".join(r["removed"])), ""]
    who = ", ".join("fixed rules (no AI)" if x == "rules" else x for x in r["by"]) or "calendar facts only"
    return "\n".join(out + [f"Investigated by: {who}. Amounts are calculated by code, not by AI.", ""])
