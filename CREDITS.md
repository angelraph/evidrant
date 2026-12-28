# Credits

All agent logic, prompts, checks, interface and artwork were made for the Zyrelyx Global AI Hackathon in December 2026.

**AI coding help:** Claude Code (Claude Opus 5.6) helped design, write and test this project under the team's direction.

**AI model in the product:** GPT models by OpenAI, through the official API. The saved runs used GPT-6.2 Sol.

| Open source | Licence |
|---|---|
| openai (Python SDK) | Apache-2.0 |
| FastAPI, Pydantic, DuckDB, python-multipart (Apache-2.0) | MIT unless noted |
| python-dotenv, Uvicorn, NumPy, pandas | BSD-3-Clause |
| pytest, Hypothesis (MPL-2.0), HTTPX (BSD-3-Clause) | MIT unless noted |
| React, Vite | MIT |
| TypeScript | Apache-2.0 |
| Hanken Grotesk (via Fontsource) | OFL-1.1 |

**Logo:** designed by a member of our team. We traced it into a vector drawing for this site.

**Demo video:** the narrator is a computer voice, [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache-2.0), run with kokoro-onnx (MIT). The clicks were driven with Playwright (Apache-2.0) and the video was put together with FFmpeg. We generated the music with our own script.

**Design study:** we studied the public websites of Stripe, Linear and Attio. Notes are in [docs/DESIGN.md](docs/DESIGN.md). No code, text or artwork was copied from them.

**Methods:** Shapley values (Lloyd Shapley, 1953) and placebo tests are established methods that we apply. We did not invent them.

**Data**
- [New York City TLC yellow taxi trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), October 2023 to March 2025, summarised into daily totals. The city makes no promise that the records are accurate. This project is not endorsed by the City of New York.
- [Weather data by Open-Meteo.com](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We use daily precipitation, snowfall and average temperature, unchanged.
- The practice shop is made up by `evidrant/practice.py`. No customer data is included.
