# Devpost text

*Note for us, not for Devpost: put the judge link only in a field that judges alone can see, never in public text.*

**Name:** Evidrant

**Tagline:** AI agents that explain why your sales changed. Don't take my word for it: hide the answer yourself and see if they find it.

## Inspiration

If you've ever been asked "why did sales change?", you know how it goes. You have a few hours, everyone has a theory, and the theories overlap. Prices went up, but it also rained all month, and the shop was closed for a day. Add everything up and it doesn't match the real number. So people round it off and move on.

That bothered me. I wanted something that gives an answer that really adds up, and just says "I don't know" about the rest.

## What it does

You pick two periods, from the examples or your own data, either a CSV file or a link to a Google Sheet. Five AI agents go looking for reasons. A sixth one, the Skeptic, tries to prove them wrong. Whatever survives gets measured by normal code, not by AI.

You end up with a list of causes, an amount for each, and the part it couldn't explain. Together they always equal the total change. If you think a cause is wrong, reject it and everything is worked out again.

**If you only try one thing, please try the blind test.** When I watch AI demos I always wonder if the example was picked because it works. So here you pick it. You hide something in a brand new shop, like a price rise or two closed days. Your secret gets sealed, the agents go to work without seeing it, and then you open the envelope and see if they got it. You can also download the same data and try it in another tool.

## How I built it

The main idea is that the unexplained part runs the show. After each step, Evidrant works out which agent could explain the most of what's left, and that agent goes next. When nobody has a good lead, it stops. I didn't use an agent framework, because this loop was the thing I wanted to try.

The agents are never allowed to write a dollar amount. They fill in a small form, like "average price went up for Web orders", and code does the maths. When two causes overlap, the credit is split fairly using Shapley values, so nothing is counted twice.

It's built with Python, FastAPI, DuckDB, React and OpenAI models. If OpenAI is slow or the budget runs out, simpler rule-based versions of the agents take over, and the log tells you. If your connection drops halfway, it carries on from the last step. (A blind test starts again with a new shop instead.) Your file is deleted after it's read, and a Google Sheet link is never saved.

## Challenges I ran into

The Skeptic gave me the most trouble. At first it was too strict. It threw out New York's new congestion fee, which is completely real, because other taxi prices were falling at the same time. Then I loosened it and it started believing things it shouldn't.

The blind test also caught a mistake a few days before the deadline. In a shop with very steady prices, the Skeptic was accepting a 0.4% price change as a real cause. I fixed that and ran 300 tests on new shops.

Those tests showed me the real weak spot, which was small changes. It found only 28 of the 47 changes under 10%, and it accepted a wrong cause in 34 of the 300 tests. I didn't want to submit it like that. It turned out I was comparing each month with too few others, and two changes that share some orders could hide each other. So I rewrote that part, practised on separate shops, and ran the whole test again on shops it had never seen.

## Accomplishments that I'm proud of

The new version took the blind test 600 times with the free rule-based agents, always on new shops. They found 1,004 of 1,029 hidden changes, and the amounts were off by 4.9% on average. When a price or the number of orders moved by 10% or more, they caught 487 of 488. They still get things wrong sometimes: in 19 of the 600 tests they accepted a cause that wasn't real, though they never called one of those proven.

Very small changes look just like an ordinary good or bad month, and I don't think any tool can always tell them apart. So Evidrant now tells you, for each group, how small a change it could miss. All 25 changes it missed were inside the limits it gave. The accuracy page has all of this, including the bad parts.

I also ran one blind test on the live site with the OpenAI agents. They found both changes I hid in 33 seconds, and it cost $0.0024. And on real data, 6.3 million New York taxi trips, they explained a $9.5 million rise in revenue and spotted the congestion fee that started that month. That run cost $0.058. Those are single runs, so please don't read them as averages.

## What I learned

An answer can add up perfectly and still be wrong. I didn't really get that until I started hiding causes and checking. In the end I spent more time trying to catch Evidrant out than building the agents.

## What's next for Evidrant

You can already paste a Google Sheet link, so next I'd like to connect shop and payment systems directly. And I'd love for a business to run the blind test on a copy of its own numbers before deciding whether to trust it.
## Built with

python, fastapi, duckdb, pandas, numpy, pydantic, openai, react, typescript, vite, vercel

## Try it out

- https://evidrant.vercel.app/blind-test
- https://evidrant.vercel.app
- https://github.com/angelraph/evidrant

## Credits and disclosure

Data: New York City TLC trip records and weather from Open-Meteo.com (CC BY 4.0). Shapley values and placebo tests are established methods, not mine. I used Claude Code to help design, write and test the project, and to edit the video. The video's voice is Kokoro, a free computer voice. I designed the logo. The full list with licences is in CREDITS.md in the repository.