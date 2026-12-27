# Architecture

## One investigation

1. **Compare.** Rows become daily totals per category. For each weekday and category, revenue is exactly `days x sales per day x average price`.
2. **Measure the gap.** The ledger splits what is unexplained into days, activity, price, and groups that exist in only one period.
3. **Schedule.** Each agent scores the gap it could close. The highest score goes next. Agents that just found nothing wait until the ledger changes.
4. **Investigate.** The agent uses its own read-only tools, then submits up to two claims.
5. **Challenge.** Code checks each claim. The Skeptic model then sees the claim and the results, never the reason. It can soften a title or lower a grade. It cannot raise a grade or change an amount.
6. **Settle.** Accepted causes are measured together, and the loop returns to step 2.
7. **Stop** when under 5% is left, no lead is worth following, six causes are held, or a limit is reached.

## Parts

| File | Job | Uses AI |
|---|---|---|
| `evidrant/dataset.py` | Daily data and the comparison | No |
| `evidrant/claims.py` | The only things an agent may assert | No |
| `evidrant/ledger.py` | Exact amounts and the remainder | No |
| `evidrant/scheduler.py` | Who works next, when to stop | No |
| `evidrant/skeptic.py` | Evidence checks | No |
| `evidrant/agents/model.py` | Price, Demand, Mix, Data Quality agents and the Skeptic's second opinion | Yes |
| `evidrant/agents/rules.py` | The same jobs by fixed rules. Calendar facts always use this | No |
| `evidrant/engine.py`, `events.py` | The loop and its append-only log | No |
| `evidrant/intake.py`, `api.py` | CSV reading, web API, limits | No |

## Evidence checks

- **Outside factors** must predict days they were not trained on, keep the same direction in six splits, and beat the same factor with its dates shifted. The second period is never used for learning.
- **Price and activity moves** are compared with back-to-back stretches of the same length elsewhere in the history. Ordinary moves are rejected. The more groups an agent could have picked from, the more unusual a move must be.
- **Unusual days** are judged after allowing for known outside factors.
- A cause inferred from the gap must shrink that gap, not only the net total. Recorded facts and factors proven on other days may enlarge it, because real causes can pull in opposite directions.
- **Recorded fees** are read from their own column. Only the fee itself is counted, not customers who changed their plans because of it.

## When things go wrong

| Problem | What happens |
|---|---|
| Rate limit, timeout, network fault, server error | The SDK retries. Then fixed rules take that step, and the log says so |
| Model declines, or the account has no credit | Fixed rules take that step |
| Answer is cut off | Nothing in it is used. Fixed rules take that step |
| Tool misuse or an invalid claim | The agent gets the error and can correct itself, up to five turns |
| Skeptic model unavailable | Code checks still decide. The missing second opinion is recorded |
| Server restart | The run continues from its last saved step. A step in progress is repeated |
| Spending limit reached | New runs use fixed rules, and the app says so |
| Server storage wiped by a restart | The spending count restarts too, so on a public site paid AI also needs a private judge link |

## Security and privacy

- Text from files is passed to the model as data. Even if it misleads an agent, the agent can only submit a typed claim, which code then checks.
- OpenAI receives category names, averages and dates, never rows. We ask it not to store responses, but it may keep logs for up to 30 days to check for misuse. The upload page says this.
- The original file is deleted when the investigation starts, or within about an hour. Everything else goes after 24 hours or on request.
- Links to investigations are unguessable, but anyone with a link can open it.
- Visitor addresses are stored only as salted hashes.

## Scaling

The app runs as one process with three workers and SQLite. To grow, move the event log to Postgres and the workers to a queue. The engine reads only the log, so its logic would not change.
