import { useEffect, useRef, useState } from "react";
import bench from "./data/bench.json";
import first from "./data/first.json";
import Console, { ledger, usePace } from "./Console";
import Orbit from "./Orbit";
import { Answer, money, month, Run, short, useRun } from "./api";
import { Link } from "./router";
import { Envelope } from "./Blind";
import blind from "./data/blind.json";

const FIRST = first as unknown as Answer;
const MONTHS = Array.from({ length: 18 }, (_, i) => new Date(Date.UTC(2023, 9 + i, 1)).toISOString().slice(0, 10));
const whole = (m: string): [string, string] => [m, new Date(Date.UTC(+m.slice(0, 4), +m.slice(5, 7), 0)).toISOString().slice(0, 10)];
const demo = new Run();

export default function Home() {
  const run = useRun(demo), [a, setA] = useState("2024-01-01"), [b, setB] = useState("2025-01-01"), box = useRef<HTMLElement>(null);
  const live = run.phase !== "idle", state = live ? run : { ...run, phase: "done" as const, config: FIRST.config, events: FIRST.events, answer: FIRST };
  const { seen, done } = usePace(state.events, state.phase === "done", 300, !live);
  const start = (x: string, y: string) => { setA(x); setB(y); demo.start({ source: "taxi", a: whole(x), b: whole(y) }); };
  // The first live run starts when the working view comes on screen, so visitors see it from the beginning.
  useEffect(() => {
    if (demo.state.phase !== "idle") { const c = demo.state.config; if (c) { setA(c.a[0]); setB(c.b[0]); } return; }
    const eye = new IntersectionObserver(([e]) => { if (e.isIntersecting) { eye.disconnect(); if (demo.state.phase === "idle") start("2024-01-01", "2025-01-01"); } }, { threshold: 0.35 });
    eye.observe(box.current!); return () => eye.disconnect();
  }, []);
  const failed = run.phase === "failed", l = ledger(state.events.length ? state.events : FIRST.events), same = a === b;
  const pick = (id: string, label: string, v: string, set: (v: string) => void) => <label htmlFor={id}>{label}<select id={id} value={v} onChange={e => set(e.target.value)}>{MONTHS.map(m => <option key={m} value={m}>{month(m)}</option>)}</select></label>;
  const cfg = state.config ?? FIRST.config;

  return <>
    <section className="hero">
      <div className="say">
        <p className="ticker">New York yellow taxis, {month(cfg.a[0])} to {month(cfg.b[0])} <strong>{money(l.change, true)}</strong></p>
        <h1 tabIndex={-1}>Your number moved. <span>See where every cent went.</span></h1>
        <p className="lead">Evidrant's agents trace a change in sales to its causes. They show the evidence for each one, and the amount nobody can explain.</p>
        <div className="actions"><Link className="button" to="/new">Use my data</Link><Link className="button quiet" to="/#live">Watch it work</Link></div>
      </div>
      <Orbit a={cfg.a} b={cfg.b} />
    </section>

    <section className="wide" id="live" ref={box}>
      <h2 className="mid">Watch it investigate <span>Pick any two months of real taxi data. The agents work it out now, on this server.</span></h2>
      <Console run={state} seen={seen}
        bar={<form onSubmit={e => { e.preventDefault(); if (!same) start(...([a, b].sort() as [string, string])); }}>{pick("m1", "Why did revenue change from", a, setA)}{pick("m2", "to", b, setB)}
          <button className="button small" disabled={same || run.phase === "running"}>{run.phase === "running" || (live && !done && !failed) ? "Working" : "Find out why"}</button></form>}
        foot={<><p role={failed ? "alert" : undefined}>{failed ? run.error : same ? "Choose two different months." : !live ? "Saved result shown until the live one starts." : done && run.answer?.ms ? `Worked out live in ${(run.answer.ms / 1000).toFixed(1)} seconds, slowed down here so you can follow. Fixed-rule agents, no AI.` : "Working live. Fixed-rule agents, no AI."}</p>
          <Link to="/saved/new-york-taxis">See the OpenAI agents do this</Link></>} />
    </section>

    <section className="wide dare">
      <div><h2>Think it is staged? <span>Hide the answer yourself.</span></h2>
        <p className="lead">Secretly change prices, orders or opening days in a brand new shop. We seal your secret, the agents investigate without it, and then you open the envelope.</p>
        <div className="actions"><Link className="button" to="/blind-test">Take the blind test</Link></div>
        <p className="small">In {blind.tests} tests on shops they had never seen, the fixed-rule agents found {blind.found} of {blind.hidden} hidden changes.</p></div>
      <Envelope open={false} />
    </section>

    <section className="wide three">
      <Link to="/how-it-works"><div className="show gauge" aria-hidden="true">{[["Mix", 1], ["Demand", 0.82], ["Price", 0.46], ["Calendar", 0.2]].map(([k, v]) => <p key={k}><span>{k}</span><i style={{ transform: `scaleX(${v})` }} /></p>)}</div>
        <h3>The unexplained part is in charge</h3><p>It decides which agent works next and when to stop. No agent can declare itself right.</p><b>How it works</b></Link>
      <Link to="/agents"><div className="show quote" aria-hidden="true"><p>Average snowfall was lower in January 2025</p><p className="chip rejected">Turned down</p><small>On other days, this factor does not reliably move with activity.</small></div>
        <h3>A Skeptic says no</h3><p>Every idea is tested against other periods first. This one, from a real AI run, did not pass.</p><b>Meet the agents</b></Link>
      <Link to="/accuracy"><div className="show sum" aria-hidden="true"><p><span>Causes</span>{short(FIRST.report.change - FIRST.report.unexplained, true)}</p><p><span>Unexplained</span>{short(FIRST.report.unexplained, true)}</p><p><span>Total</span>{short(FIRST.report.change, true)}</p></div>
        <h3>AI never writes an amount</h3><p>Code measures every cause and splits overlaps fairly, so nothing is counted twice.</p><b>See the accuracy tests</b></Link>
    </section>

    <section className="wide proof">
      <h2>Tested where the answer is known <span>We hid causes in {bench.remainder.datasets} made-up datasets and let the fixed-rule agents look for them.</span></h2>
      <dl className="cells"><div><dt>Hidden causes found</dt><dd>{bench.remainder.planted_found}</dd></div><div><dt>Average error in amounts</dt><dd>{(100 * bench.remainder.amount_error).toFixed(1)}%</dd></div>
        <div><dt>Wrong causes accepted</dt><dd>{bench.remainder.false_causes_when_planted + bench.remainder.false_causes_when_nothing_happened}</dd></div></dl>
    </section>

    <section className="band"><div><h2>What happened to your number?</h2><p>Add a sales file or a Google Sheet link and pick two periods. No account, and we do not keep your data.</p></div><Link className="button light" to="/new">Use my data</Link></section>
  </>;
}
