# Evidence

Each claim, where the proof is saved, and how to repeat it. Run the commands from the main folder after `uv sync`. They use fixed rules only and cost nothing. An [automatic test](../tests/test_docs.py) compares the main numbers on this page with the saved results, so they cannot quietly drift apart.

## Summary

| Claim | Proof | Repeat it |
|---|---|---|
| Found 1,004 of 1,029 hidden changes in 600 new shops | [blind.json](../bench/results/blind.json), every test | `uv run python -m bench.blind --first 60000 --tests 600` |
| Letting the remainder choose saves 36% of agent turns | [rules.json](../bench/results/rules.json), every run | `uv run python -m bench.planted --seeds 20 --first 200 --name rules` |
| Causes plus the unexplained part always equal the change | [test_ledger.py](../tests/test_ledger.py), in random orders | `uv run pytest tests/test_ledger.py` |
| The New York fee matches the city's records | [check.json](../data/taxi/check.json) | `uv run pytest tests/test_taxi.py` |
| The agents never see the hidden answer | [test_blind.py](../tests/test_blind.py) | `uv run pytest tests/test_blind.py` |
| An interrupted run carries on without repeating work | [test_engine.py](../tests/test_engine.py), at every possible crash point | `uv run pytest tests/test_engine.py` |
| Real OpenAI agents did the work | [Four saved runs](#openai-agents) | On the [live site](https://evidrant.vercel.app/blind-test), tick "Use the OpenAI agents" |

## The blind test, 600 times

New made-up shops, each with up to three random changes. Fixed-rule agents, no AI.

| Size of the price or order change | Found |
|---|---:|
| 5 to 9% | 102 of 126 |
| 10 to 14% | 125 of 126 |
| 15 to 19% | 122 of 122 |
| 20 to 30% | 240 of 240 |

They also found all 207 closures and all 208 rainy months.

**What went wrong**
- 25 changes were missed. All were changes in the number of orders.
- A wrong cause was accepted in 19 of the 600 tests. None was called proven. In 5 of those tests, nothing had been hidden at all.
- For changes that were found, the amounts were off by 4.9% on average.

**What it said it could miss.** Before the envelope is opened, Evidrant works out how small a change it could miss in each group. All 25 misses were inside those limits. The way these limits are worked out was corrected after the first 300 tests, so only the other 300 are a fresh check of them.

### Before and after

An earlier version took the same kind of test on 300 other shops. It showed that small changes were a weak spot. The method was then changed, practised on separate shops, and tested again on the new ones above.

| | [Earlier version](https://github.com/angelraph/evidrant/blob/be0f7e5/bench/results/blind.json), 300 shops | [Now](../bench/results/blind.json), 600 shops |
|---|---:|---:|
| Hidden changes found | 455 of 487 (93%) | 1,004 of 1,029 (98%) |
| Changes under 10% found | 28 of 47 (60%) | 102 of 126 (81%) |
| Tests with a wrong cause | 34 (11%) | 19 (3%) |
| Average error in amounts | 5.7% | 4.9% |

## Does the remainder help?

40 made-up datasets that were not used for tuning: half with five planted causes, half with none. The same system runs twice, once steered by the remainder and once with agents taking turns.

| | Steered by the remainder | Taking turns |
|---|---:|---:|
| Planted causes found | 100 of 100 | 100 of 100 |
| Average error in amounts | 4.0% | 4.0% |
| Agent turns needed | 246 | 384 |
| Wrong causes accepted | 1 | 2 |

It needs 36% fewer turns. It does not make the amounts more accurate.

## Real data: New York taxis

January 2024 against January 2025, from 6.3 million trips. Fixed-rule agents, amounts rounded to the dollar.

| Cause | Amount | Confidence |
|---|---:|---|
| More trips booked as Flex Fare, through apps | +$9,439,888 | Found where, not why |
| Average price fell for Flex Fare trips | -$1,583,560 | Backed by evidence |
| New Manhattan congestion fee | +$1,531,568 | Backed by evidence |
| Fewer trips paid in cash | -$1,404,150 | Found where, not why |
| Different calendar days | +$809,833 | Backed by evidence |
| Could not explain | +$673,161 | |

**Checked against outside records**
- The fee appears on most trips from 5 January 2025, the start date in the [city's data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf). It averages $0.75, the rate the MTA publishes for yellow taxis. The records also show it on 401 trips dated 4 January.
- The trips add up to $1,684,862 in fees. Evidrant shows $1,531,568, because it shares the overlap between the fee and the other causes, such as more trips, fairly between them.
- Flex Fare trips rose from 140,162 to 540,149 in the raw files. The data does not say whether they were new customers, or trips that were booked or recorded differently before.

**Cleaning:** trips at $0 or less, trips above $1,000, and trips dated outside their month were left out. One trip was recorded at $863,380. Counts are in [cleaning.json](../data/taxi/cleaning.json). To rebuild from the original files, run `uv run python -m bench.get_taxi`, which is a large download, then `uv run python -m bench.build_taxi`.

## OpenAI agents

Four real runs, each saved step by step. Single runs do not show how often AI does this well.

| Run | Result | Cost |
|---|---|---:|
| [Blind test on the live site, second](../recordings/blind-test-live-ai-2.ndjson) | Found 3 of 3 hidden changes, no wrong cause. The amounts were off by 1%, 19% and 33% | $0.0029 |
| [Blind test on the live site, first](../recordings/blind-test-live-ai.ndjson) | Found 2 of 2 hidden changes, no wrong cause | $0.0024 |
| [New York taxis](../recordings/new-york-taxis.json) | Found the congestion fee and the rise in Flex Fare trips. $457,786 stayed unexplained | $0.058 |
| [Practice shop](../recordings/practice-shop.json) | Found all five planted causes, 2.9% average error, no wrong cause | $0.037 |

Only the first run in this table used the current version. The others were recorded before the Skeptic was improved. The two live runs used a smaller, cheaper OpenAI model than the two examples.

## What has not been shown

- No business has used it on its own numbers yet.
- Made-up shops are simpler than real ones, so expect more mistakes on real data.
- How accurate the OpenAI agents are on average has not been measured.
