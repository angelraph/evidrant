# Devpost text (draft)

**Name:** Evidrant
**Tagline:** Agents that explain why your number moved, and admit what they cannot explain.

## Inspiration
When sales change, several causes overlap. Teams double-count some and miss others, and nobody shows the gap.

## What it does
Pick two periods, or upload a CSV. Specialist agents look for causes, a Skeptic tests each one, and a ledger measures them. Causes plus the unexplained part always equal the total change, to the cent. You keep or reject each cause and download a report.

## How we built it
Python, FastAPI, DuckDB, SQLite, React and OpenAI's GPT-6.2 Sol. We wrote our own agent loop, because the unexplained remainder decides who works next and when to stop. Agents submit typed claims, never amounts.

## Challenges
Our first checks were too easy. In an ordinary month, the system "found" unusual days and a tiny price dip. We made the Skeptic stricter, then measured it on datasets we had not used for tuning.

## What we are proud of
In 40 made-up datasets using fixed-rule agents, it found 99 of 100 planted causes and called no wrong cause proven. It still accepted 20 wrong causes, all labelled "we found where, not why".

In one real run with OpenAI agents, it found all five planted causes for $0.04, with an average error of 2.9% in the amounts. That is a single run, not an average.

## What we learned
Adding up is not the same as being right. A breakdown can match the total exactly and still name the wrong cause.

## What's next
Live data connections and more kinds of cause.

## Built with
See `CREDITS.md`, including AI coding help from Claude Code. Shapley values and placebo tests are established methods.
