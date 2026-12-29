import { useEffect, useState } from "react";
import Chart from "./Chart";
import Console, { Log, usePace } from "./Console";
import { Answer, byWhom, current, status, Status, day, GRADE, markdown, money, Run, savedRun, size, span, useRun, without } from "./api";
import { go, Link } from "./router";

/** The visitor's own investigation. It lives in this browser tab only. */
export function Live() {
  const run = useRun(current), [ready, setReady] = useState(false), [back, setBack] = useState(false);
  useEffect(() => { setBack(current.state.phase === "idle" && current.recall()); setReady(true); }, []);
  if (!ready) return <Wait />;
  if (run.phase === "idle") return <section className="plain"><h1 tabIndex={-1}>Nothing to show yet</h1><p className="lead">Investigations stay in your browser tab, so a new tab starts empty.</p>
    <div className="actions"><Link className="button" to="/new">Use my data</Link><Link className="button quiet" to="/examples">See examples</Link></div></section>;
  return <View key={back ? "back" : "new"} run={current} instant={back} />;
}

const viewers = new Map<string, Run>();
export function Saved({ id }: { id: string }) {
  const [err, setErr] = useState(""), [run, setRun] = useState<Run | null>(viewers.get(id) ?? null);
  useEffect(() => { if (!run) savedRun(id).then(a => { const r = new Run(); r.show(a); viewers.set(id, r); setRun(r); }).catch(e => setErr(e.message)); }, [id]);
  if (err) return <section className="plain"><h1 tabIndex={-1}>We could not open this</h1><p className="error" role="alert">{err}</p><div className="actions"><Link className="button" to="/examples">Back to examples</Link></div></section>;
  return run ? <View run={run} /> : <Wait />;
}

const Wait = () => <section className="plain"><h1 tabIndex={-1}>Opening the investigation</h1><p className="lead">This takes a moment.</p></section>;

function View({ run: r, instant = false }: { run: Run; instant?: boolean }) {
  const run = useRun(r), { seen, done, skip } = usePace(run.events, run.phase === "done", 420, instant);
  useEffect(() => { if (done && (document.activeElement === document.body || !document.activeElement)) document.querySelector<HTMLElement>("h1")?.focus(); }, [done]);
  if (run.phase === "failed") return <section className="plain"><h1 tabIndex={-1}>We hit a problem</h1><p className="error" role="alert">{run.error}</p>
    <div className="actions"><Link className="button" to="/new">Start again</Link><Link className="button quiet" to="/examples">See examples</Link></div></section>;
  if (done && run.answer) return <Result a={run.answer} />;
  const c = run.config;
  return <section className="wide"><h1 tabIndex={-1} className="mid">Looking for the reasons</h1>
    <Console run={run} seen={seen} bar={<p>{c ? <><strong>{c.name}</strong> {span(c.a)} compared with {span(c.b)}</> : "Reading your data"}</p>}
      foot={<><p>{run.answer?.recorded_at ? `Replaying a real OpenAI run saved on ${day(run.answer.recorded_at)}.` : run.config?.ai ? "OpenAI agents are working live. This takes about a minute." : "Fixed-rule agents are working live."}</p>
        <button className="button quiet small" onClick={skip} disabled={run.phase !== "done"}>{run.phase === "done" ? "Skip to the result" : "Agents are working"}</button></>} /></section>;
}

function Result({ a }: { a: Answer }) {
  const [mark, setMark] = useState<Record<string, "keep" | "reject">>({}), gone = Object.keys(mark).filter(k => mark[k] === "reject"), rep = without(a, gone), c = a.config;
  const decide = (k: string, v: "keep" | "reject") => setMark(m => ({ ...m, [k]: v }));
  const download = () => { const u = URL.createObjectURL(new Blob([markdown(rep, c)], { type: "text/markdown" })), x = document.createElement("a"); x.href = u; x.download = "evidrant-report.md"; x.click(); setTimeout(() => URL.revokeObjectURL(u), 1000); };
  const pct = a.report.before ? ` (${(100 * Math.abs(rep.change) / Math.abs(a.report.before)).toFixed(1)}%)` : "";
  return <>
    <section className="wide result">
      <p className="over">{c.name}, {span(c.a)} compared with {span(c.b)}{a.recorded_at && <em>Saved AI run, {day(a.recorded_at)}</em>}</p>
      <h1 tabIndex={-1}>{rep.change === 0 ? "The total did not change." : <>The total {rep.change < 0 ? "fell" : "rose"} by {money(Math.abs(rep.change))}{pct}. <span>{rep.unexplained ? `${money(Math.abs(rep.unexplained))} is still unexplained.` : "Everything is accounted for."}</span></>}</h1>
      {a.recorded_at && <div className="replay"><LiveNow a={a} /></div>}
      <dl className="cells four">
        <div><dt>Backed by evidence</dt><dd>{money(rep.supported, true)}</dd></div>
        <div><dt>Found where, not why</dt><dd>{money(rep.located, true)}</dd></div>
        <div><dt>Could not explain</dt><dd>{money(rep.unexplained, true)}</dd></div>
        <div><dt>Total change</dt><dd>{money(rep.change, true)}</dd></div>
      </dl>
      <div className="sheet"><Chart causes={rep.causes.map(x => ({ key: x.key, label: x.title, cents: x.cents }))} unexplained={rep.unexplained} change={rep.change} />
        <p className="small">{rep.stopped} Investigated by {byWhom(rep.by)}. Code calculated every amount.{rep.usd > 0 && ` AI cost: $${rep.usd.toFixed(3)}.`}</p></div>
    </section>
    <section className="wide causes"><h2>The causes <span>Keep the ones you agree with. Reject one and the rest is worked out again.</span></h2>
      <div aria-live="polite">{gone.length > 0 && <p className="tally">You rejected {gone.length}. <strong>{money(Math.abs(rep.unexplained))}</strong> is now unexplained.</p>}</div>
      {a.report.causes.length === 0 && <p>No cause passed our checks, so we are not going to guess. A longer history or more category columns may help.</p>}
      {a.report.causes.map(o => { const x = rep.causes.find(y => y.key === o.key);
        return <article key={o.key} className={x ? "" : "gone"}>
          <div><h3>{o.title}</h3><p className={"chip " + o.grade}>{GRADE[o.grade]}</p></div>
          <div><h4>How we know</h4><p>{o.how_we_know}</p></div>
          <div><h4>What would change our mind</h4><p>{o.would_change_our_mind}</p></div>
          <div className="call"><strong>{x ? money(x.cents, true) : "Rejected"}</strong>
            <div role="group" aria-label={"Your decision on " + o.title}><button className="tiny" aria-pressed={mark[o.key] === "keep"} onClick={() => decide(o.key, "keep")}>Keep</button><button className="tiny" aria-pressed={mark[o.key] === "reject"} onClick={() => decide(o.key, "reject")}>Reject</button></div></div>
        </article>; })}
    </section>
    {!!a.report.blind_spots?.length && <section className="wide unseen"><h2>What could still be hiding <span>Every group goes up and down a little. A change in activity smaller than this can look like an ordinary month, so we could miss it.</span></h2>
      <dl>{a.report.blind_spots.map(g => <div key={g.key}><dt>{g.group}</dt><dd>under about {size(g.percent)}</dd></div>)}</dl></section>}
    <section className="wide"><div className="actions"><button className={a.recorded_at ? "button quiet" : "button"} onClick={download}>Download the report</button><Link className="button quiet" to="/new">Use my data</Link>
      {!a.recorded_at && <button className="button quiet" onClick={() => { current.forget(); go("/"); }}>Clear this investigation</button>}</div>
      {c.note && <p className="small">{c.note}</p>}
      <details className="steps"><summary>See every step the agents took</summary><Log seen={a.events.filter(e => e.text)} /></details></section>
  </>;
}

/** Uses AI when it is on and within its limits, otherwise the free fixed rules, and says which before the click. */
function LiveNow({ a }: { a: Answer }) {
  const [s, setS] = useState<Status | null>(null), source = a.config.name.includes("taxi") ? "taxi" : "practice";
  useEffect(() => { status().then(setS).catch(() => {}); }, []);
  const start = (ai: boolean) => { current.start({ source, ai }); go("/run"); };
  return <><p>{s?.ai ? "This is a saved run. Ask the OpenAI agents the same question now, live. It can take about a minute, and the answer may differ." : "This is a saved run. Ask the same question now, live, with our free fixed-rule agents. The answer may differ."}</p>
    <button className="button small" onClick={() => start(!!s?.ai)}>{s?.ai ? "Run it live with AI" : "Run it live"}</button></>;
}
