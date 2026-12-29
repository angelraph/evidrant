# Architecture

Four views: [the whole system](#the-whole-system), [one investigation](#one-investigation), [the blind test](#the-blind-test) and [when things go wrong](#when-things-go-wrong).

## The whole system

```mermaid
flowchart TB
    subgraph B["Visitor's browser"]
        UI["Website<br/>React, 18 ready-made pages"]
        T["Answer and steps<br/>kept in this tab only"]
    end
    subgraph V["Server on Vercel, keeps no session"]
        API["Web API<br/>visit limits and spending caps"]
        IN["Data intake<br/>checks files and sheets"]
        subgraph E["Engine"]
            SCH["Scheduler<br/>who goes next, when to stop"]
            AG["Specialist agents<br/>Calendar, Price, Demand,<br/>Mix, Data Quality"]
            SK["Skeptic<br/>code tests, then AI wording check"]
            LED["Ledger<br/>exact amounts and the remainder"]
            LOG["Step-by-step log"]
        end
        FR["Fixed rules<br/>take over if AI is off or fails"]
    end
    GS["Google Sheets<br/>shared sheets only"]
    OA["OpenAI<br/>gets names, averages and dates,<br/>never rows"]
    UI -->|"file, sheet link or blind test"| API
    API --> IN
    GS -.->|"latest rows"| IN
    IN -->|"daily totals"| SCH
    SCH -->|"task"| AG
    AG -->|"claim"| SK
    SK -->|"accepted"| LED
    LED -->|"unexplained remainder"| SCH
    E --> LOG
    LOG -->|"each step as it happens"| T
    AG <-.->|"when AI is on"| OA
    SK <-.->|"when AI is on"| OA
    FR -.->|"stands in"| AG
    classDef code fill:#dff1f0,stroke:#038f8d,color:#001a34
    classDef ai fill:#0b3a66,stroke:#5fa8d8,color:#ffffff
    classDef out fill:#fdf1da,stroke:#e9a11f,color:#001a34
    class API,IN,SCH,LED,LOG,FR,UI,T code
    class AG,SK ai
    class GS,OA out
    style B fill:none,stroke:#7a8b9a
    style V fill:none,stroke:#7a8b9a
    style E fill:none,stroke:#7a8b9a
```

Blue boxes can use AI. Yellow boxes are outside services. Everything else is plain code.

## One investigation

```mermaid
sequenceDiagram
    participant L as Ledger
    participant S as Scheduler
    participant A as Specialist agent
    participant K as Skeptic
    loop until no lead is worth following
        L->>S: What is still unexplained, by kind
        S->>A: You could explain the most, so look here
        A->>A: Uses its own read-only tools
        A->>K: Claim, such as "average price rose for Web"
        Note over K: Code tests it on other periods.<br/>Then AI, if on, checks the wording.
        alt passes
            K->>L: Accepted, with a grade
            L->>L: Measures all accepted causes together
        else fails
            K->>S: Turned down, with the reason
        end
    end
    Note over L,K: Causes + unexplained = exact change
```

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
| `evidrant/blind.py` | The blind test: hides changes, seals them, scores the answer | No |
| `evidrant/intake.py`, `api.py` | CSV reading, web API, limits | No |
| `evidrant/sheet.py` | Reads a shared Google Sheet, and nothing else on the internet | No |
| `web/` | The website. Every page is written as HTML at build time | No |

## Evidence checks

- **Outside factors** must predict days they were not trained on, keep the same direction in six splits, and beat the same factor with its dates shifted. The second period is never used for learning.
- **Price moves** are compared with back-to-back stretches of the same length elsewhere in the history. Ordinary moves are rejected.
- **Activity moves** are compared with every earlier stretch of the same length, after allowing for weekdays, proven outside factors and the causes already accepted. A move counts only if the chance that it is luck is 10% or less. Every group the agents could have picked counts as a try, so searching more makes the test stricter.
- **Changes that cross**, such as Web orders and orders in the North, are measured together, because some orders belong to both.
- **What it could miss** is worked out for every group: the smallest activity change it would find about 19 times in 20. The report lists these sizes.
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
| Connection drops, or the server restarts | The browser sends back the steps it has, and the run continues from there. A step in progress is repeated |
| Spending limit reached | New runs use fixed rules, and the app says so |
| Server storage wiped by a restart | The spending count restarts too, so on Vercel paid AI is off until the owner turns it on. A hard limit on the OpenAI project is the final stop, and fixed rules take over when it is reached |

## Security and privacy

- Text from files is passed to the model as data. Even if it misleads an agent, the agent can only submit a typed claim, which code then checks.
- OpenAI receives category names, averages and dates, never rows. We ask it not to store responses, but it may keep logs for up to 30 days to check for misuse. The upload page says this.
- **Nothing is stored.** The file is read from a temporary copy, which is deleted before the request ends. The answer lives in the visitor's browser tab.
- Steps sent back by a browser to continue a run are checked for shape and can only affect that visitor's own answer. Code measures every amount again.
- **Google Sheets:** the pasted text is never used as an address. Only the sheet id and tab number are taken from it, redirects may only go to Google, and at most 4 MB is read. The sheet must be shared by link, so Evidrant never asks for a Google sign-in.
- Compressed uploads stop unpacking at 25 MB, so a tiny file cannot fill the server.
- Visitor addresses are stored only as salted hashes.

## How a request works

`POST /api/runs` answers with one JSON object per line: the setup, each step as it happens, then the report. The report includes the answer for every set of causes a reader could reject, 64 at most, so rejecting a cause is instant and needs no server.

## The blind test

```mermaid
sequenceDiagram
    participant Y as Your browser
    participant W as Server
    participant A as Agents
    Y->>W: Hide these changes
    W->>W: Makes a new shop and applies them
    W->>Y: Seal, a SHA-256 fingerprint of the secret
    W->>A: Sales rows only
    A->>W: Causes, checked and measured
    W->>Y: The answer and the opened secret
    Y->>Y: Works out the fingerprint again
    Note over Y: Same fingerprint, so the secret never changed
```

1. The server makes a shop from a random seed and applies the hidden changes, chosen by the visitor or drawn at random.
2. It sends the SHA-256 fingerprint of the full recipe **before** the first agent starts. A random salt stops anyone guessing the recipe from the fingerprint.
3. The engine receives the sales rows only. A test checks that no agent brief contains the recipe.
4. At the end the recipe is sent. The browser works out the fingerprint itself and compares it with the first one.
5. True amounts come from the recipe, before random noise, and overlaps are shared with the same Shapley method the ledger uses.
6. The rows can be downloaded and given to any other tool.

The fingerprint proves the secret did not change after the start. That the agents never see it is shown by the public code and its test, not by the fingerprint.

## Scaling

The server keeps no session, so any copy of it can answer any request, and Vercel can run many at once. Two things are kept per copy: the visit limit and the spending count. To enforce them across copies, move those two tables from SQLite to a shared store such as Redis.
