import { ReactNode, useEffect, useState } from "react";
import agents from "./data/agents.json";
import bench from "./data/bench.json";
import blind from "./data/blind.json";
import examples from "./data/examples.json";
import Chart from "./Chart";
import { current, status, Status } from "./api";
import { go, Link } from "./router";

const REPO = "https://github.com/angelraph/evidrant";
const Out = ({ href, children }: { href: string; children: ReactNode }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>;

/** A heading, a side index that follows the reader, and the sections it points to. */
function Indexed({ title, lead, parts, top }: { title: string; lead: string; top?: ReactNode; parts: { id: string; name: string; body: ReactNode }[] }) {
  const [at, setAt] = useState(parts[0]?.id), ids = parts.map(p => p.id).join();
  useEffect(() => {
    const f = () => { let now = parts[0]?.id; for (const p of parts) { const el = document.getElementById(p.id); if (el && el.getBoundingClientRect().top < innerHeight * 0.35) now = p.id; } setAt(now); };
    f(); addEventListener("scroll", f, { passive: true }); return () => removeEventListener("scroll", f);
  }, [ids]);
  return <><section className="head"><h1 tabIndex={-1}>{title} <span>{lead}</span></h1>{top}</section>
    <div className="indexed"><nav aria-label="On this page"><ul>{parts.map(p => <li key={p.id}><a href={"#" + p.id} aria-current={at === p.id || undefined}>{p.name}</a></li>)}</ul></nav>
      <div>{parts.map(p => <section key={p.id} id={p.id}><h2>{p.name}</h2>{p.body}</section>)}</div></div></>;
}

export const How = () => <Indexed title="How it works." lead="The part we cannot explain runs the investigation."
  top={<div className="loop"><ol><li className="gapbox"><strong>Unexplained</strong><span>The part of the change still without a cause</span></li><li><strong>Next agent</strong><span>Whoever could explain the most</span></li><li><strong>Claim</strong><span>A possible cause, without an amount</span></li><li><strong>Skeptic</strong><span>Tests it against other periods</span></li><li><strong>Ledger</strong><span>Code measures what is accepted</span></li></ol><p>What is left goes round again</p></div>} parts={[
  { id: "measure", name: "Measure the gap", body: <><p>Code compares your two periods and works out the exact change, to the cent. At first, all of it is unexplained.</p><p>Then it splits the gap into kinds: the number of days, how much was sold, average prices, and groups that appear in only one period.</p></> },
  { id: "choose", name: "Choose the next agent", body: <><p>Each agent gets a score for how much of the gap it could still explain. The highest score works next.</p><p>An agent that finds nothing waits until something changes. So the unexplained amount decides who works, not a fixed list.</p></> },
  { id: "claim", name: "Make a claim", body: <><p>The agent looks at the data with its own read-only tools, then hands in up to two claims, such as "average price rose for Web orders".</p><p>A claim is a small form. It has no field for an amount or for code, so an agent cannot invent a number.</p></> },
  { id: "challenge", name: "Challenge it", body: <><p>Code tests every claim against other periods. A move that also happens in ordinary months is turned down.</p><p>When AI is on, a Skeptic then reads the claim and the test results, but never the agent's reasoning. It can soften a claim or lower its grade. It can never raise one.</p></> },
  { id: "count", name: "Count it once", body: <><p>Causes overlap. If prices rose and sales fell, some of the change belongs to both. Evidrant shares it using Shapley values, an established method for splitting credit fairly.</p><p>The order in which agents worked does not affect the split. Causes plus the unexplained part always equal the total change.</p></> },
  { id: "stop", name: "Know when to stop", body: <><p>It stops when less than 5% is left, when no agent has a lead worth following, when it holds six causes, or when it reaches a limit.</p><p>Whatever is left is shown as unexplained. You then keep or reject each cause, and the amounts update.</p><div className="actions"><Link className="button" to="/#live">Watch it work</Link><Link className="button quiet" to="/agents">Meet the agents</Link></div></> },
]} />;

export const Agents = () => <Indexed title="Six agents." lead="Each has one job, its own tools, and no way to state an amount." parts={agents.map(a => ({ id: a.id, name: a.name, body: <>
  <p>{a.job}</p>
  <dl className="facts"><div><dt>Can use</dt><dd>{a.tools}</dd></div><div><dt>Can claim</dt><dd>{a.claims}</dd></div><div><dt>Works by</dt><dd>{a.by}</dd></div></dl>
  {a.said && <figure className="said"><blockquote>{a.said}</blockquote><figcaption>From the <Link to="/saved/new-york-taxis">recorded AI run on taxi data</Link></figcaption></figure>}</> }))} />;

export function Examples() {
  const [s, setS] = useState<Status | null>(null);
  useEffect(() => { status().then(setS).catch(() => {}); }, []);
  const start = (source: "taxi" | "practice", ai: boolean) => { current.start({ source, ai }); go("/run"); };
  const card = (source: "taxi" | "practice", id: string, title: string, text: string, tag: string) => <article>
    <p className="chip">{tag}</p><h2>{title}</h2><p>{text}</p>
    <Chart {...examples[source]} />
    <div className="actions"><Link className="button" to={"/saved/" + id}>Replay the AI run</Link><button className="button quiet" onClick={() => start(source, false)}>Run it now, no AI</button>
      {s?.ai && <button className="button quiet" onClick={() => start(source, true)}>Run it now with OpenAI</button>}</div></article>;
  return <><section className="head"><h1 tabIndex={-1}>Examples. <span>Replay a recorded AI investigation, or run a new one yourself.</span></h1></section>
    <section className="wide pair">
      {card("taxi", "new-york-taxis", "Why did New York taxi revenue rise?", "January 2024 against January 2025, from 6.3 million real trips in public city records. Here is what the AI run answered.", "Real data")}
      {card("practice", "practice-shop", "Why did this shop's sales fall?", "A made-up shop with five hidden causes, so you can check whether the agents find them all. Here is what the AI run answered.", "Made-up data")}</section>
    <section className="wide note"><p className="small">Recorded runs are real and unedited. Each was run once: the taxi run cost $0.058 and the shop run cost $0.037. {s?.ai_needs_link && s.ai_configured && "Running OpenAI agents live needs a judge link, because every run costs money."}</p></section></>;
}

export const Sizes = () => <div className="scroll" tabIndex={0} role="region" aria-label="Results by size of change"><table className="data sizes"><thead><tr><th scope="col">Size of the hidden change</th><th scope="col">Found</th><th scope="col"><span className="sr">Share found</span></th></tr></thead><tbody>
  {Object.entries(blind.by_size).map(([k, v]) => <tr key={k}><th scope="row">{k.replace("-", " to ")}</th><td>{v.found} of {v.hidden}</td><td><i style={{ width: `${100 * v.found / v.hidden}%` }} /></td></tr>)}</tbody></table></div>;
const n = (r: typeof bench.remainder) => r.false_causes_when_planted + r.false_causes_when_nothing_happened;
export const Accuracy = () => <Indexed title="Accuracy." lead="What we tested, what went wrong, and what we have not shown." parts={[
  { id: "hidden", name: "Hidden causes", body: <><p>Real data has no answer sheet. So we made {bench.remainder.datasets} datasets that were not used for tuning, hid causes in half of them, and left the other half without any.</p>
    <div className="scroll" tabIndex={0} role="region" aria-label="Test results"><table className="data"><thead><tr><th scope="col">Fixed-rule agents, no AI</th><th scope="col">Evidrant</th><th scope="col">Agents take turns</th></tr></thead><tbody>
      <tr><th scope="row">Hidden causes found</th><td>{bench.remainder.planted_found}</td><td>{bench.round_robin.planted_found}</td></tr>
      <tr><th scope="row">Average error in amounts</th><td>{(100 * bench.remainder.amount_error).toFixed(1)}%</td><td>{(100 * bench.round_robin.amount_error).toFixed(1)}%</td></tr>
      <tr><th scope="row">Wrong causes accepted</th><td>{n(bench.remainder)}</td><td>{n(bench.round_robin)}</td></tr>
      <tr><th scope="row">Wrong causes called proven</th><td>{bench.remainder.false_called_proven}</td><td>{bench.round_robin.false_called_proven}</td></tr>
      <tr><th scope="row">Agent turns used</th><td>{bench.remainder.agent_turns}</td><td>{bench.round_robin.agent_turns}</td></tr></tbody></table></div>
    <p>In this test, letting the gap choose the next agent took {Math.round(100 * (1 - bench.remainder.agent_turns / bench.round_robin.agent_turns))}% fewer turns. The amounts came out equally close both ways.</p></> },
  { id: "blind", name: "Small changes", body: <><p>We ran the <Link to="/blind-test">blind test</Link> {blind.tests} times on new shops, with up to three random changes hidden in each. The agents found {blind.found} of {blind.hidden}. The smaller the change, the more it looks like an ordinary month.</p>
    <Sizes />
    <p>When they found a change, the amount was off by {(100 * blind.amount_error_when_found).toFixed(1)}% on average. They also accepted a wrong cause in {blind.tests_with_a_wrong_cause} of the {blind.tests} tests. {blind.wrong_called_proven === 0 && "None of those was called proven."}</p>
    <p>Before the answer is opened, Evidrant also says how small a change it could miss in each group. {blind.missed_and_not_warned === 0 ? `All ${blind.hidden - blind.found} misses were inside those limits.` : `${blind.missed_and_not_warned} of the ${blind.hidden - blind.found} misses were larger than it said.`} We corrected how these limits are worked out after the first 300 tests, so only the other 300 are a fresh check of them.</p>
    <p>We ran this test before, on 300 other shops, and it showed where Evidrant was weak. It found 455 of 487 changes, 28 of 47 of those under 10%, and accepted a wrong cause in 34 tests. So we changed how it judges ordinary ups and downs, practised on separate shops, and took the test again on these new ones.</p></> },
  { id: "real", name: "A check on real data", body: <><p>New York added a congestion fee for trips in part of Manhattan in January 2025. Its amount is in the city's own records, so we can check that part of the answer.</p>
    <p>The trips add up to $1,684,862 in fees. The fixed-rule agents credit the fee with $1,531,568. The rest is not missing: there were also more trips, so part of that money is shared with other causes.</p></> },
  { id: "ai", name: "With OpenAI agents", body: <><p>We ran the OpenAI agents once on each example and saved both runs.</p><ul><li><Link to="/saved/practice-shop">Made-up shop</Link>: found all five hidden causes, with an average error of 2.9% in the amounts, and accepted no wrong cause. We made the Skeptic stricter after this run.</li><li><Link to="/saved/new-york-taxis">New York taxis</Link>: found the congestion fee and the rise in app-booked trips. $457,786 stayed unexplained.</li></ul><p>Two runs do not show how often AI does this well.</p></> },
  { id: "limits", name: "Where it falls short", body: <ul><li>Made-up data is simpler than a real business, so expect more mistakes on real data.</li><li>It can miss a cause that left no trace in your records.</li><li>Very small changes look the same as ordinary ups and downs. No method can tell them apart for certain, so each result says how small a change could still be hiding.</li><li>"Found where, not why" means just that. More app bookings explain where taxi revenue rose, not why people used the app.</li><li>"Backed by evidence" means a cause passed our checks. It is not absolute proof.</li></ul> },
  { id: "repeat", name: "Check it yourself", body: <p>The test, its settings and every result are in the <Out href={REPO + "/tree/main/bench"}>public code</Out>. The README gives the exact command.</p> },
]} />;

export const Guide = () => <Indexed title="Prepare your data." lead="A date and an amount are enough. Categories make the answer better." parts={[
  { id: "columns", name: "What to include", body: <><div className="scroll" tabIndex={0} role="region" aria-label="Columns"><table className="data"><thead><tr><th scope="col">Column</th><th scope="col">Needed?</th><th scope="col">What it does</th></tr></thead><tbody>
    <tr><th scope="row">Date</th><td>Yes</td><td>Any common format. We ask you if it could be read two ways.</td></tr>
    <tr><th scope="row">Amount</th><td>Yes</td><td>Plain numbers or money, such as 1250.00 or $1,250.00.</td></tr>
    <tr><th scope="row">Number of sales</th><td>Optional</td><td>Use it if one row covers several sales. Otherwise each row counts as one.</td></tr>
    <tr><th scope="row">Categories</th><td>Up to 3</td><td>Such as store, region or channel. They show where a change happened.</td></tr>
    <tr><th scope="row">A fee</th><td>Optional</td><td>A fee that is already included in the amount, such as delivery.</td></tr>
    <tr><th scope="row">Outside factors</th><td>Up to 5</td><td>Such as rainfall or advertising spend. They can help show why.</td></tr></tbody></table></div>
    <div className="actions"><a className="button quiet" href="/sample.csv" download>Download a sample file</a></div></> },
  { id: "history", name: "How much history", body: <><p>Include more than the two periods you want to compare. Evidrant uses the other days to learn what is normal.</p><p>A year or more works best. With only two periods, it can still split the change, but it can prove much less.</p></> },
  { id: "sheet", name: "Connect a Google Sheet", body: <><p>In Google Sheets, choose Share, then "Anyone with the link" as Viewer. Paste the link into Evidrant. It reads the tab you were looking at, with the latest rows, up to 4 MB.</p><p>Many shop and payment tools can keep a Google Sheet up to date by themselves. Then you only need the link.</p></> },
  { id: "save", name: "Or save it as CSV", body: <><p>In Excel, choose Save As, then "CSV UTF-8".</p><p>Put column names in the first row, and give each column its own name. Files can be up to 25 MB, 1,000,000 rows and 60 columns.</p></> },
  { id: "private", name: "Leave out personal details", body: <><p>Evidrant does not need names, emails or addresses, so please remove them first.</p><div className="actions"><Link className="button" to="/new">Use my data</Link></div></> },
]} />;

const QA: [string, string, [string, ReactNode][]][] = [
  ["start", "Getting started", [
    ["What does Evidrant do?", "It explains why a total changed between two periods. You get a list of causes with amounts, how sure we are of each, and the part nobody can explain."],
    ["Do I need an account?", "No. You can use it straight away."],
    ["What data do I need?", <>A CSV file or a Google Sheet with a date column and an amount column. The <Link to="/guide">file guide</Link> has the details and a sample.</>],
    ["How do I know the demo is not staged?", <>Take the <Link to="/blind-test">blind test</Link>. You hide the changes, and the agents have to find them.</>],
    ["Can I try it without a file?", <>Yes. Pick two months on the <Link to="/#live">first page</Link>, or open an <Link to="/examples">example</Link>.</>]]],
  ["answers", "Understanding answers", [
    ["What does \"backed by evidence\" mean?", "The cause passed our checks against other days or periods, or it is a plain fact such as the calendar. It is strong support, not absolute proof."],
    ["What does \"found where, not why\" mean?", "We are confident the change happened in that group, for example web orders. Your data does not show the reason."],
    ["Why is some of it unexplained?", "Because we do not guess. The rest may come from something your file does not record, or from ordinary ups and downs."],
    ["How small a change can it see?", "It depends on your data. Busy, steady groups show small changes, and small groups hide them. Each result lists the size below which a change in a group could be missed."],
    ["Can the unexplained part be larger than the change?", "Yes, while agents work or after you reject causes. It happens when real causes pull in opposite directions."],
    ["What happens when I reject a cause?", "The remaining causes are measured again without it, and the unexplained part changes. The total stays the same."]]],
  ["ai", "AI and accuracy", [
    ["Does AI calculate the amounts?", "No. Code calculates every amount. AI can only suggest causes from a fixed set of types."],
    ["Which AI does it use?", "The saved runs used OpenAI's GPT-6.2 Sol. Live runs may use a smaller, cheaper OpenAI model, and the result page names the one that worked. A fixed-rule version of each agent takes over if AI is off or fails."],
    ["Can I run the AI agents live?", "Yes, whenever AI is switched on. The Examples page shows the button. Every AI run costs us money, so there are limits per visitor and per day. When a limit is reached, fixed rules take over."],
    ["How accurate is it?", <>See the <Link to="/accuracy">accuracy page</Link>. It includes the mistakes and what we have not tested.</>]]],
  ["privacy", "Your data", [
    ["Do you keep my file?", "No. It is read to answer your request and then deleted. The answer stays in your browser tab."],
    ["Does OpenAI see my file?", "Never the file or its rows. If you turn AI on, OpenAI receives column and category names, averages and dates. With fixed rules, it receives nothing."],
    ["Can Evidrant change anything in my systems?", "No. It only reads the file you add or the Google Sheet you link to."],
    ["What happens with a Google Sheet?", "Our server reads the latest rows and hands them to your browser. We do not store the rows or the link. The sheet must be shared with anyone who has the link, so leave out private details."]]],
];
export function Faq() {
  const [q, setQ] = useState(""), words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const text = (x: ReactNode): string => typeof x === "string" ? x : Array.isArray(x) ? x.map(text).join("") : x && typeof x === "object" && "props" in x ? text((x.props as { children?: ReactNode }).children) : "";
  const hit = QA.map(([id, name, list]) => ({ id, name, list: list.filter(([a, b]) => words.every(w => (a + " " + text(b)).toLowerCase().includes(w))) })).filter(g => g.list.length);
  return <Indexed title="Questions." lead="Short answers about files, results, AI and privacy."
    top={<div className="find"><label htmlFor="q">Search the questions</label><input id="q" type="search" value={q} onChange={e => setQ(e.target.value)} autoComplete="off" /><p aria-live="polite" className={hit.length ? "sr" : ""}>{hit.length ? `${hit.reduce((s, g) => s + g.list.length, 0)} questions` : <>No question matches. You can <Out href={REPO + "/issues"}>ask us on GitHub</Out>.</>}</p></div>}
    parts={hit.map(g => ({ id: g.id, name: g.name, body: <div className="qa">{g.list.map(([a, b]) => <details key={a} open={words.length > 0 || undefined}><summary>{a}</summary><p>{b}</p></details>)}</div> }))} />;
}

const Paper = ({ title, lead, children }: { title: string; lead: string; children: ReactNode }) => <><section className="head"><h1 tabIndex={-1}>{title} <span>{lead}</span></h1></section><section className="paper">{children}</section></>;

export const About = () => <Paper title="About Evidrant." lead="Built for teams who are asked why, and want to be honest about it.">
  <h2>The problem</h2><p>When sales change, several causes usually overlap: the calendar, prices, weather, a closed shop. Most explanations count some of it twice, or leave a gap and say nothing.</p>
  <h2>Our answer</h2><p>We put the gap in charge. It chooses which agent works next, it decides when to stop, and it stays on the page until something real explains it.</p>
  <h2>What is new, and what is not</h2><p>Splitting a change into causes, Shapley values and tests against other periods are all established methods. What we add is the combination, and an unexplained amount that steers the agents.</p>
  <h2>Who made it</h2><p>One student built Evidrant in December 2026 for the Zyrelyx Global AI Hackathon. The code is <Out href={REPO}>public</Out>. For questions or problems, <Out href={REPO + "/issues"}>open an issue</Out>.</p>
  <div className="actions"><Link className="button" to="/how-it-works">How it works</Link><Link className="button quiet" to="/credits">Credits</Link></div></Paper>;

export const Privacy = () => <Paper title="Privacy." lead="Your data is read, answered and forgotten.">
  <h2>Your file</h2><p>Your browser sends the file when you add it, when you confirm the columns and when you start. Each time, our server reads it from a temporary copy and deletes that copy before the request ends. We do not store it.</p>
  <h2>A Google Sheet</h2><p>If you paste a link, our server asks Google for the rows and passes them to your browser. After that, they are treated like a file. We do not store the rows or the link. Google can see that the sheet was opened.</p>
  <h2>Your answer</h2><p>The answer is kept in your browser tab so you can refresh the page. Close the tab, or press "Clear this investigation", and it is gone.</p>
  <h2>OpenAI</h2><p>Fixed-rule investigations send nothing to OpenAI. If you turn on AI agents, OpenAI receives column names, category names, factor names, averages and dates. It never receives your file or its rows. We ask OpenAI not to store the answers, but it may keep logs for up to 30 days to check for misuse.</p>
  <h2>Visits</h2><p>To stop one visitor using up the site, we count requests for an hour against a scrambled form of the internet address. Our host, Vercel, also keeps ordinary request logs. We use no cookies, adverts or analytics.</p>
  <h2>Please leave out personal details</h2><p>Evidrant does not need them. Remove names, emails and addresses before you add a file.</p></Paper>;

export const Terms = () => <Paper title="Terms of use." lead="Plain rules for a student project.">
  <h2>Using the site</h2><p>Evidrant is free to try. Only add files you are allowed to use, and leave out personal details. Please do not try to break the site or get around its limits.</p>
  <h2>What the answers are</h2><p>Answers are estimates from the data you provide. They can be wrong or incomplete. Check them before you make a decision, and do not treat them as financial, tax or legal advice.</p>
  <h2>No guarantee</h2><p>This is a hackathon project, provided as it is. It may change, stop working or go offline at any time.</p></Paper>;

export const Credits = () => <Paper title="Credits." lead="The work and data that Evidrant builds on.">
  <h2>Data</h2><ul><li><Out href="https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page">New York City TLC trip records</Out>, October 2023 to March 2025, summarised into daily totals. The city does not promise that they are accurate. The City of New York does not endorse this project.</li><li><Out href="https://open-meteo.com/">Weather data by Open-Meteo.com</Out>, under <Out href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</Out>, unchanged.</li><li>The practice shop is made up by our own code.</li></ul>
  <h2>AI</h2><p>The product's AI agents use GPT models by OpenAI. The saved runs used GPT-6.2 Sol. Claude Code by Anthropic helped design, write and test the project under the maker's direction.</p>
  <h2>Design study</h2><p>We studied the public websites of Stripe, Linear and Attio to learn how they structure pages. No code, text or artwork was copied from them.</p>
  <h2>Open source</h2><p>FastAPI, Pydantic, DuckDB, pandas, NumPy, React, Vite and the Hanken Grotesk typeface. The full list with licences is in the <Out href={REPO + "/blob/main/CREDITS.md"}>code repository</Out>.</p></Paper>;

export const Missing = () => <section className="plain"><h1 tabIndex={-1}>We could not find that page</h1><p className="lead">The address may be wrong, or the page may have moved.</p><div className="actions"><Link className="button" to="/">Go to the first page</Link><Link className="button quiet" to="/faq">Read the questions</Link></div></section>;
