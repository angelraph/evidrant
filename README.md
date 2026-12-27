# Evidrant

**Your number moved. Find out why, down to the last cent.**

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

Open http://localhost:8000 and choose **Try the example**. Without a key, fixed rules investigate instead of AI, and the app says so.

To use AI agents, create a file named `.env` in this folder with your [OpenAI API key](https://platform.openai.com/api-keys), then restart the server. Git ignores this file.

```
OPENAI_API_KEY=your-key-here
```

| Setting | Default | Meaning |
|---|---|---|
| `EVIDRANT_AI` | `auto` | `auto` uses AI when `OPENAI_API_KEY` is set. `off` uses rules only |
| `EVIDRANT_MODEL` | `gpt-6.2-sol` | The OpenAI model |
| `EVIDRANT_RUN_USD` | `0.60` | An investigation starts no new round after spending this much |
| `EVIDRANT_DAY_USD` | `10` | No new AI investigation starts if it could pass this daily amount |
| `EVIDRANT_RUNS_PER_HOUR` | `10` | Investigations per visitor per hour |
| `EVIDRANT_KEEP_HOURS` | `24` | When data and investigations are deleted |

## Test it

```
uv run pytest
```

The tests cover exact totals in any order, resuming after a crash, service faults, tool permissions, hostile text in files, and broken CSVs.

## Measured results

Real data has no known right answer, so we planted causes in made-up data. Reproduce with `python -m bench.planted --seeds 20 --first 100 --name rules`. Every run is saved in [bench/results/rules.json](bench/results/rules.json).

These results use the **fixed-rule agents, not AI**, on 40 datasets that were not used for tuning.

| | Evidrant | Same system, agents take turns |
|---|---:|---:|
| Totals exact | 40 of 40 | 40 of 40 |
| Planted causes found | 99 of 100 | 97 of 100 |
| Average error in amounts | 4.1% | 6.8% |
| Agent turns needed | 297 | 384 |
| Wrong causes accepted | 20 | 30 |
| Wrong causes called "backed by evidence" | 0 | 1 |

**With AI agents:** one real run on the example, saved in [recordings/practice-shop.json](recordings/practice-shop.json), used OpenAI's `gpt-6.2-sol`. It found all five planted causes, with an average error of 2.9% in the amounts, accepted no wrong cause, and cost $0.04. This is a single run, so it does not show how often AI does this well.

**Where it falls short:** in the fixed-rule test above, it still accepted 20 wrong causes in 40 datasets, all of them labelled "we found where, not why". The made-up data is also simpler than a real business.

## Limits

- It cannot find a cause that left no trace in the data.
- "Backed by evidence" means a cause passed our checks. It is not proof.
- Learning an outside factor needs at least 56 days of history outside the second period.
- On Render's free plan, storage is lost on restart, so unfinished investigations are lost too. Resuming after a restart needs a persistent disk.

Credits: [CREDITS.md](CREDITS.md)
