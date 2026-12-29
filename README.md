<h1 align="center">Evidrant</h1>

<p align="center"><b>Your number moved. See where every cent went.</b></p>

<p align="center">
<a href="https://evidrant.vercel.app">Live site</a> &nbsp;|&nbsp;
<a href="https://evidrant.vercel.app/blind-test">Take the blind test</a> &nbsp;|&nbsp;
<a href="https://youtu.be/Zsw0XPEQlbo">Watch the video (3:23)</a> &nbsp;|&nbsp;
<a href="docs/TOUR.md">App tour</a> &nbsp;|&nbsp;
<a href="docs/ARCHITECTURE.md">Architecture</a> &nbsp;|&nbsp;
<a href="docs/EVIDENCE.md">Evidence</a>
</p>

<p align="center"><a href="https://github.com/angelraph/evidrant/actions/workflows/tests.yml"><img src="https://github.com/angelraph/evidrant/actions/workflows/tests.yml/badge.svg" alt="Test status"></a></p>

<p align="center"><a href="https://evidrant.vercel.app"><img src="docs/tour/1-home.jpg" alt="The first page of Evidrant" width="860"></a></p>

When sales change, several causes usually overlap: the calendar, prices, weather, a closed shop. Most explanations count some of it twice, or quietly leave a gap.

**Evidrant sends a team of AI agents to investigate.** It returns a list of causes that always adds up to the exact change, including an honest "we could not explain this part".

## Don't trust the demo. Hide the answer yourself.

Demos are often picked because they work. So here, you pick. Hide a change in a brand new shop, let the agents look for it, then open the envelope.

| 1. You hide a change | 2. The agents investigate | 3. You open the envelope |
|---|---|---|
| [![Choosing what to hide](docs/tour/2-hide.jpg)](docs/tour/2-hide.jpg) | [![Agents at work](docs/tour/3-agents.jpg)](docs/tour/3-agents.jpg) | [![The answer next to the truth](docs/tour/4-envelope.jpg)](docs/tour/4-envelope.jpg) |

Your secret is sealed with a fingerprint before the agents start, and your own browser checks the seal afterwards. **[Try it now](https://evidrant.vercel.app/blind-test)**, no login needed. More screens are in the [app tour](docs/TOUR.md).

## Results at a glance

| Tested | Result |
|---|---|
| Hidden changes found, 600 new made-up shops | **1,004 of 1,029** |
| Price and order changes of 10% or more | **487 of 488** |
| Price and order changes under 10% | 102 of 126 |
| Tests where a wrong cause was accepted | 19 of 600, none called proven |
| Average error in the amounts | 4.9% |
| Causes plus the unexplained part equal the total | Every time, to the cent |

These are the free fixed-rule agents, not AI. The OpenAI agents have four saved single runs, which are too few for an average. **[The evidence page](docs/EVIDENCE.md)** has the proof behind every number, the command to repeat it, and what went wrong.

## How it works

The **unexplained remainder** runs the system. It decides which agent works next and when to stop. No agent can declare success.

```mermaid
flowchart TB
    D["Two periods<br/>of sales"] --> R{{"Unexplained<br/>remainder"}}
    R -->|"who could explain<br/>the most?"| S["Scheduler"]
    S --> A["One specialist agent<br/>Calendar, Price, Demand,<br/>Mix or Data Quality"]
    A -->|"a claim,<br/>never an amount"| K["Skeptic<br/>tries to prove it wrong"]
    K -->|"accepted"| L["Ledger<br/>code measures it"]
    K -->|"turned down"| R
    L -->|"what is left"| R
    R -->|"no lead worth following"| O["Causes + unexplained<br/>= exact change"]
    classDef gap fill:#e9a11f,stroke:#8a5a00,color:#001a34
    classDef code fill:#dff1f0,stroke:#038f8d,color:#001a34
    classDef ai fill:#0b3a66,stroke:#5fa8d8,color:#ffffff
    class R gap
    class S,L,O,D code
    class A,K ai
```

Blue boxes can use AI. Everything else is plain code.

- **Agents make claims, never amounts.** A claim is a small form, such as "average price rose for Web". It has no field for money or code, so an agent cannot invent a number.
- **The Skeptic checks every claim** against other periods, without seeing the agent's reasoning. Its AI part can lower a grade, never raise one.
- **The ledger is plain code.** It splits overlapping causes with exact Shapley values, in whole cents.
- **It says what it could miss.** Each result lists how large a change could still be hiding in each group.

The system diagram, the blind test step by step, and what happens when things fail are in [Architecture](docs/ARCHITECTURE.md).

## A real answer: New York taxis

Why did yellow taxi revenue rise by **$9,466,739 (11.8%)** between January 2024 and January 2025? This comes from 6.3 million real trips in public city records, investigated by the fixed-rule agents.

[![The taxi answer](docs/tour/5-answer.jpg)](docs/tour/5-answer.jpg)

New York started a congestion fee that month. The agents found it, and the city's own records make it possible to check. [See the check](docs/EVIDENCE.md#real-data-new-york-taxis).

## Run it on your computer

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 22+.

```
uv sync
npm --prefix web ci
npm --prefix web run build
uv run uvicorn evidrant.api:create_app --factory --port 8000
```

Open http://localhost:8000. It works without an OpenAI key: fixed rules investigate instead, and the app says so. To add a key, set limits or put it online, see [Setup](docs/SETUP.md).

## Find your way around

| Look here | For |
|---|---|
| [docs/TOUR.md](docs/TOUR.md) | The main screens, in order |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagrams, checks, failures, security |
| [docs/EVIDENCE.md](docs/EVIDENCE.md) | Each claim, its proof, and how to repeat it |
| [docs/SETUP.md](docs/SETUP.md) | Settings, spending limits, deployment |
| [evidrant/](evidrant) | The engine: agents, scheduler, Skeptic, ledger |
| [web/](web) | The website |
| [tests/](tests) | Automatic checks, run on every change |
| [bench/](bench) | The accuracy tests and [their saved results](bench/results) |
| [recordings/](recordings) | Real AI runs, saved step by step |
| [docs/COMPLIANCE.md](docs/COMPLIANCE.md) | The hackathon rules, one by one |

## What it cannot do

- It cannot find a cause that left no trace in the data.
- Very small changes look the same as ordinary ups and downs. No method can always tell them apart.
- "Backed by evidence" means a cause passed the checks. It is not absolute proof.
- Made-up data is simpler than a real business, so expect more mistakes on real data. No business has tested it yet.

Shapley values and placebo checks are established methods. What is new here is the combination, and a remainder that steers the agents.

Made by one student in December 2026 for the Zyrelyx Global AI Hackathon. Data, tools and AI help are listed in [CREDITS.md](CREDITS.md). The code is free to reuse under the [MIT licence](LICENSE). Data, fonts and other work by third parties keep their own terms.
