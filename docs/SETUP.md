# Setup

## Run it

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node 22+. From the main folder:

```
uv sync
npm --prefix web ci
npm --prefix web run build
uv run uvicorn evidrant.api:create_app --factory --port 8000
```

Open http://localhost:8000 and pick two months under **Watch it investigate**.

## Test it

```
uv run pytest
```

No test uses OpenAI or costs money. They cover exact totals in any order, resuming after an interruption, service faults, tool permissions, hostile text in files, broken CSVs, and links that are not Google Sheets.

## Add OpenAI agents

Create a file named `.env` in the main folder with your [OpenAI API key](https://platform.openai.com/api-keys), then restart the server. Git and Vercel ignore this file.

```
OPENAI_API_KEY=your-key-here
```

## Settings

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

## Put it online

Run `./deploy.ps1`. It builds the website, copies it to `public`, and runs `vercel deploy --prod`. The settings are in `vercel.json`. A `Dockerfile` is also included, but it has not been tested.

**Protect your money.** On Vercel, the app's spending counters restart when the server does. The limit that truly protects you is OpenAI's own: put the key in its own OpenAI project and switch on **Enforce a hard limit**.

## Limits on data

- An uploaded file can be up to 25 MB, 1,000,000 rows and 60 columns. On Vercel it must also be under 4.5 MB after the browser compresses it.
- A Google Sheet must be shared with anyone who has the link, and can be up to 4 MB.
- Learning an outside factor, such as rain, needs at least 56 days of history outside the second period.
