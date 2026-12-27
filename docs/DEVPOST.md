# Devpost text (draft)

*Note for us, not for Devpost: put the judge link only in a field that judges alone can see, never in public text.*

**Name:** Evidrant
**Tagline:** Agents that explain why your number moved, and admit what they cannot explain.

## Inspiration
When sales change, several causes overlap. Teams double-count some and miss others, and nobody shows the gap.

## What it does
Pick two periods, or upload a CSV. Specialist agents look for causes, a Skeptic tests each one, and a ledger measures them. Causes plus the unexplained part always equal the total change, to the cent. You keep or reject each cause and download a report.

## How we built it
Python, FastAPI, DuckDB, SQLite, React and OpenAI's GPT-6.2 Sol. We wrote our own agent loop, because the unexplained remainder decides who works next and when to stop. Agents submit typed claims, never amounts.

## Challenges
Real data showed us our mistakes. Our Skeptic first rejected New York's new congestion fee, because other prices fell at the same time. It also accepted too many coincidences: search enough groups and something always looks unusual. We fixed both, then measured again on datasets we had not used for tuning.

## What we are proud of
Using fixed-rule agents, it explains a real $9.5 million rise in New York taxi revenue from 6.3 million trips, including the new congestion fee. In 40 made-up datasets using fixed-rule agents, it found all 100 planted causes and accepted 2 wrong ones, neither called proven.

With OpenAI agents, one run on the taxi question cost $0.058 and found the fee as well. One run on our practice shop found all five planted causes for $0.04, with an average error of 2.9% in the amounts. These are single runs, not averages.

## What we learned
Adding up is not the same as being right. A breakdown can match the total exactly and still name the wrong cause.

## What's next
Live data connections and more kinds of cause.

## How to test it
Open https://evidrant.vercel.app and pick two months under **Watch it investigate**. No account is needed. Visitors get fixed-rule agents. The Examples page replays our recorded OpenAI runs.

To run the OpenAI agents live, use the private judge link in the testing instructions. We limit it because every AI run costs money.

## Built with
See `CREDITS.md`, including AI coding help from Claude Code. Shapley values and placebo tests are established methods.
