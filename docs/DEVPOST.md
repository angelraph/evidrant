# Devpost text

*Note for us, not for Devpost: put the judge link only in a field that judges alone can see, never in public text.*

**Name:** Evidrant

**Tagline:** AI agents that explain why your sales moved. Don't trust the demo: hide the answer yourself and see if they find it.

## Inspiration

Every month someone in a business gets asked "why did sales change?" and has a few hours to come up with something. Usually several things happened at once. Prices went up, it rained a lot, one day the shop was shut. So the answers overlap, some of it gets counted twice, and the part nobody understands quietly disappears from the slide.

I wanted the opposite: an answer that adds up to the cent, and that says "we don't know" out loud when it doesn't know.

## What it does

You give Evidrant two periods, from the examples or your own CSV. Five agents look for causes. A sixth, the Skeptic, tries to knock each cause down. Then plain code works out what every surviving cause is worth.

The causes plus the unexplained part always equal the total change. You can reject any cause you disagree with and the rest is worked out again.

**The part I'd love you to try is the blind test.** Most AI demos are chosen by the people who built them, so I made one where you hold the answer. Hide a price rise, a drop in orders or a few closed days in a brand new shop. Your secret is sealed before the agents start, they investigate without it, and then you open the envelope. You can even download the same rows and hand them to another tool.

## How I built it

The unexplained amount is the boss. After every step it scores each agent by how much of the gap that agent could still close, and the highest score works next. When nobody has a good lead, it stops. I wrote this loop instead of using an agent framework, because it is the idea I wanted to test.

Agents can't state an amount. They fill in a small typed form such as "average price rose for Web orders", and code does the measuring with Shapley values, so overlapping causes are never counted twice.

It runs on Python, FastAPI, DuckDB, React and OpenAI models. If the AI is slow, rate limited or out of budget, fixed-rule versions of the same agents take over and the log says so. If the connection drops, your browser sends back the steps it has and the run carries on. A blind test starts again with a new shop instead. Your file isn't kept.

## Challenges I ran into

The Skeptic was wrong in both directions. It first threw out New York's new congestion fee, which is real, because other taxi prices were falling at the same time. Then it was too kind: search enough groups and something always looks unusual.

The blind test caught another one days before the deadline. When a shop's prices were very steady, the Skeptic accepted a 0.4% wobble as a cause. I fixed it using one set of shops and measured it on 300 different ones.

## Accomplishments that I'm proud of

I ran the blind test 300 times on shops the agents had never seen, using the fixed-rule agents. They found 455 of 487 hidden changes, and the amounts were off by 5.7% on average. In 34 tests they accepted a wrong cause, but never once called it proven. Changes under 10% are still easy to miss: 28 of 47 were found. All of it is on the accuracy page, bad parts included.

The OpenAI agents passed a live blind test on the public site too. They found both hidden changes in 33 seconds for $0.0024. On real data, they explained a $9.5 million rise in New York yellow taxi revenue from 6.3 million trips, including the congestion fee that started that month, for $0.058. Those are single runs, so I don't claim them as averages.

## What I learned

Adding up isn't the same as being right. You can match a total perfectly and still blame the wrong thing. That's why I ended up spending more time on ways to prove it wrong than on the agents.

## What's next for Evidrant

Connecting to live sales data so nobody has to export a CSV, getting better at small changes, and letting a business run the blind test on a copy of its own numbers before deciding to trust it.
## Built with

python, fastapi, duckdb, pandas, numpy, pydantic, openai, react, typescript, vite, vercel

## Try it out

- https://evidrant.vercel.app/blind-test
- https://evidrant.vercel.app
- https://github.com/angelraph/evidrant

## Credits and disclosure

Data: New York City TLC trip records and weather from Open-Meteo.com (CC BY 4.0). Shapley values and placebo tests are established methods, not mine. I used Claude Code to help design, write and test the project, and to edit the video. The video's voice is Kokoro, a free computer voice. I designed the logo. The full list with licences is in CREDITS.md in the repository.