<img src="web/public/logo.svg" alt="Evidrant" width="300">

**Your number moved. See where every cent went.**

Live site: https://evidrant.vercel.app

When sales change, several causes usually overlap: the calendar, prices, weather, a closed shop. Most explanations count some of it twice, or quietly leave a gap. Evidrant sends a team of agents to investigate and returns a breakdown that always adds up, including an honest "we could not explain this part".

## The idea

The **unexplained remainder** runs the system. It decides which agent works next and when to stop. No agent can declare success.

```
data -> exact change -> SCHEDULER -> specialist agent -> claim -> SKEPTIC -> LEDGER
                            ^                                                  |
                            +--------------- unexplained remainder ------------+
```

- **Agents make claims, never amounts.** A claim is a small typed form, such as "average price rose for Web". Agents cannot submit money figures or code.
- **The Skeptic checks every claim** against other periods, without seeing the agent's reasoning.
- **The ledger is plain code.** It splits overlapping causes with exact Shapley values in whole cents. The order in which agents work cannot change how a given set of causes is measured.

Driver breakdowns, Shapley values and placebo checks are established methods. What we add is the combination, and a remainder that steers the agents. More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Run it

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 22+.

```
uv sync
npm --prefix web ci
npm --prefix web run build
uv run uvicorn evidrant.api:create_app --factory --port 8000
```

Open http://localhost:8000 and pick two months under **Watch it investigate**. Without a key, fixed rules investigate instead of AI, and the app says so.

To use AI agents, create a file named `.env` in this folder with your [OpenAI API key](https://platform.openai.com/api-keys), then restart the server. Git and Vercel ignore this file.

```
OPENAI_API_KEY=your-key-here
```

| Setting | Default | Meaning |
|---|---|---|
| `EVIDRANT_AI` | `auto` | `auto` uses AI when `OPENAI_API_KEY` is set. `off` uses rules only |
| `EVIDRANT_MODEL` | `gpt-6.2-sol` | The OpenAI model |
| `EVIDRANT_RUN_USD` | `0.15` | An investigation starts no new round after spending this much |
| `EVIDRANT_DAY_USD` | `0.50` | No new AI investigation starts if it could pass this daily amount |
| `EVIDRANT_TOTAL_USD` | `2` | The same, over the whole life of the database |
| `EVIDRANT_AI_CODE` | none | When set, AI only runs for visitors who open `/judge#<code>`. Everyone else gets fixed rules |
| `EVIDRANT_PUBLIC_AI` | none | On Vercel, AI stays off until this is `1` or a judge code is set |
| `EVIDRANT_RUNS_PER_HOUR` | `120` | Investigations per visitor per hour |
| `EVIDRANT_AI_RUNS_PER_HOUR` | `5` | AI investigations per visitor per hour |
| `EVIDRANT_TRUST_PROXY` | none | Set to `1` only behind Cloudflare, to read the visitor's address from its header |
| `EVIDRANT_SALT` | random | Scrambles visitor addresses. Set a fixed value if you run several servers |

To put it online, run `./deploy.ps1`. It builds the website, copies it to `public`, and runs `vercel deploy --prod`. The settings are in `vercel.json`. A `Dockerfile` is also included, but we have not tested it.

## Test it

```
uv run pytest
```

The tests cover exact totals in any order, resuming after an interruption, service faults, tool permissions, hostile text in files, broken CSVs, and links that are not Google Sheets.

## A real answer: New York taxis

Why did yellow taxi revenue rise by **$9,466,739 (11.8%)** between January 2024 and January 2025? This uses 6.3 million real trips from public city records, investigated by the fixed-rule agents:

| Cause | Amount | Confidence |
|---|---:|---|
| More trips booked as Flex Fare, through apps | +$9,439,888 | We found where, not why |
| Average price fell for Flex Fare trips | -$1,583,560 | Backed by evidence |
| New Manhattan congestion fee | +$1,544,266 | Backed by evidence |
| Different calendar days | +$815,610 | Backed by evidence |
| Could not explain | -$749,465 | |

**What we checked it against**
- The fee appears on most trips from 5 January 2025, the start date in the [city's data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf). It averages $0.75, the rate the MTA publishes for yellow taxis. The records also show it on 401 trips dated 4 January.
- The trips add up to $1,684,862 in fees. Evidrant shows $1,544,266, because it shares the overlap between "a new fee" and "more trips" fairly between both.
- Flex Fare trips rose from 140,162 to 540,149 in the raw files. The data does not say whether they were new customers, or trips that were booked or recorded differently before.

**Cleaning:** we left out trips at $0 or less, trips above $1,000, and trips dated outside their month. One trip was recorded at $863,380. Counts are in [data/taxi/cleaning.json](data/taxi/cleaning.json). To rebuild from the original files: `python -m bench.get_taxi`, then `python -m bench.build_taxi`.

## Measured results

Real data has no complete answer key, so we also planted causes in made-up data. Reproduce with `python -m bench.planted --seeds 20 --first 200 --name rules`. Every run is saved in [bench/results/rules.json](bench/results/rules.json).

These results use the **fixed-rule agents, not AI**, on 40 datasets that were not used for tuning.

| | Evidrant | Same system, agents take turns |
|---|---:|---:|
| Totals exact | 40 of 40 | 40 of 40 |
| Planted causes found | 100 of 100 | 100 of 100 |
| Average error in amounts | 4.0% | 4.0% |
| Agent turns needed | 246 | 384 |
| Wrong causes accepted | 1 | 2 |
| Wrong causes called "backed by evidence" | 0 | 0 |

In this test, letting the unexplained part choose the next agent needed 36% fewer turns. The amounts came out equally close both ways.

**Blind test, 600 new made-up shops, no AI:** each hid up to three random changes. The agents found 1,004 of 1,029, with an average error of 4.9% in the amounts of those they found. They accepted a wrong cause in 19 of the 600 tests and called none of them proven. Of the price and activity changes, they found 487 of 488 that were 10% or more, and 102 of 126 under 10%. Run it with `python -m bench.blind --first 60000 --tests 600`, or [take the test yourself](https://evidrant.vercel.app/blind-test).

**What it could miss:** before the answer is opened, Evidrant states how small a change it could miss in each group. All 25 misses were inside those limits. We corrected how the limits are worked out after the first 300 tests, so only the other 300 are a fresh check of them.

**Before the last improvement**, the same kind of test on 300 other shops found 455 of 487 changes, 28 of 47 of those under 10%, and accepted a wrong cause in 34 tests. We then changed how ordinary ups and downs are judged, practised on separate shops, and measured again on these new ones.

**With AI agents, real data:** one run on the taxi question, saved in [recordings/new-york-taxis.json](recordings/new-york-taxis.json), cost $0.058 and took 55 seconds. It found the congestion fee (+$1,534,748) and the rise in Flex Fare trips (+$9,385,435), and left $457,786 unexplained.

**With AI agents, made-up data:** one run on the practice shop, saved in [recordings/practice-shop.json](recordings/practice-shop.json), used OpenAI's `gpt-6.2-sol`. It found all five planted causes, with an average error of 2.9% in the amounts, accepted no wrong cause, and cost $0.04. It was recorded before we made the Skeptic stricter. Two single runs do not show how often AI does this well.

**Where it falls short:** the made-up data is simpler than a real business, so expect more mistakes on real data.

## Limits

- It cannot find a cause that left no trace in the data.
- Very small changes look the same as ordinary ups and downs. No method can tell them apart for certain, so each result lists how small a change it could miss.
- "Backed by evidence" means a cause passed our checks. It is not proof.
- Learning an outside factor needs at least 56 days of history outside the second period.
- A Google Sheet must be shared with anyone who has the link, and can be up to 4 MB.
- On Vercel, a file must be under 4.5 MB after the browser compresses it, and spending counters restart when the server does. So the limit that truly protects your money is OpenAI's own: put the key in its own OpenAI project and switch on **Enforce a hard limit**.

Credits: [CREDITS.md](CREDITS.md)
