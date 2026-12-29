import { useEffect, useRef, useState } from "react";
import blind from "./data/blind.json";
import Console, { usePace } from "./Console";
import { Sizes } from "./Pages";
import { byWhom, size, GRADE, Hide, money, Opened, Report, Run, status, Status, useRun } from "./api";
import { Link } from "./router";

const trial = new Run(), CHANNELS = ["Web", "Store", "Partner"], REGIONS = ["North", "South", "East", "West"];
const SIZES = [30, 20, 15, 10, 5, -5, -10, -15, -20, -30];
type Pick = { kind: "" | Hide["kind"]; where: string; percent: number; days: number };
const none: Pick = { kind: "", where: "Web", percent: 15, days: 1 };
const start = (picks: Pick[]) => picks.filter(p => p.kind).map(p => p.kind === "closed" ? { kind: p.kind, days: p.days } : p.kind === "rain" ? { kind: p.kind } : { kind: p.kind, where: p.where, percent: p.percent } as Hide);
const name = (p: Pick) => p.kind === "closed" || p.kind === "rain" ? p.kind : p.kind + p.where;
const tally = { tests: 0, hidden: 0, found: 0, wrong: 0, last: "" };

/** Drawn with CSS. The flap turns back and the letter rises when it opens. */
export function Envelope({ open, code }: { open: boolean; code?: string }) {
  return <div className={"envelope" + (open ? " open" : "")} aria-hidden="true"><i className="back" /><i className="letter"><b /><b /><b /></i><i className="front" /><i className="flap" /><span>{code ? code.slice(0, 8) : "sealed"}</span></div>;
}

export default function Blind() {
  const run = useRun(trial), { seen, done, skip } = usePace(run.events, run.phase === "done", 420);
  const [open, setOpen] = useState(false), [again, setAgain] = useState(false), top = useRef<HTMLDivElement>(null);
  const idle = run.phase === "idle" || again, seal = run.config?.seal;
  const begin = (hide: Hide[] | undefined, ai: boolean) => { setOpen(false); setAgain(false); trial.start({ source: "blind", hide, ai }); requestAnimationFrame(() => top.current?.scrollIntoView({ block: "start" })); };
  const step = idle ? 0 : done && open ? 2 : 1;
  return <>
    <section className="head"><h1 tabIndex={-1}>Blind test. <span>Hide the answer. See if the agents find it.</span></h1>
      <ol className="stepper">{["Hide a change", "Agents investigate", "Open the envelope"].map((s, i) => <li key={s} className={i < step ? "past" : i === step ? "now" : ""} aria-current={i === step ? "step" : undefined}>{s}</li>)}</ol></section>
    <div className="anchor" ref={top} />
    {idle ? <Choose begin={begin} /> : run.phase === "failed" ? <section className="wide"><p className="error" role="alert">{run.error}</p><div className="actions"><button className="button" onClick={() => { trial.forget(); setAgain(false); }}>Start again</button></div></section> :
      done && open && run.answer?.blind ? <Truth o={run.answer.blind} seal={seal!} spots={run.answer.report.blind_spots ?? []} by={run.answer.report.by} left={run.answer.report.unexplained} change={run.answer.report.change} again={() => setAgain(true)} /> :
      <section className="wide"><div className="sealed"><Envelope open={false} code={seal} /><div><strong>{done ? "The agents have finished. Were they right?" : "Your secret is sealed."}</strong>
          <p>{done ? "Open the envelope to compare their answer with the truth." : "The agents get the shop's sales rows and nothing else."}</p>{seal && <p className="code">Seal {seal.slice(0, 32)}</p>}</div>
          <button className="button" disabled={!done} onClick={() => { setOpen(true); requestAnimationFrame(() => top.current?.scrollIntoView({ block: "start" })); }}>Open the envelope</button></div>
        <Console run={run} seen={seen} bar={<p><strong>A new shop</strong> March 2025 compared with March 2026</p>}
          foot={<><p>{run.config?.ai ? "OpenAI agents are working live. This takes about a minute." : "Fixed-rule agents are working live, without AI."}</p><button className="button quiet small" onClick={skip} disabled={run.phase !== "done" || done}>Skip to the end</button></>} /></section>}
    <section className="wide proof"><div><h2>We took it {blind.tests} times <span>New shops every time, with up to three random changes in each. Fixed-rule agents, no AI.</span></h2>
        <p className="small">They found {blind.found} of {blind.hidden}. A wrong cause slipped in during {blind.tests_with_a_wrong_cause} tests, and {blind.wrong_called_proven === 0 ? "none was called proven" : `${blind.wrong_called_proven} were called proven`}. <Link to="/accuracy">All our tests</Link></p></div><Sizes /></section>
  </>;
}

function Choose({ begin }: { begin: (h: Hide[] | undefined, ai: boolean) => void }) {
  const [picks, setPicks] = useState<Pick[]>([{ ...none, kind: "price" }, none, none]), [s, setS] = useState<Status | null>(null), [ai, setAi] = useState(false);
  useEffect(() => { status().then(setS).catch(() => {}); }, []);
  const set = (i: number, p: Partial<Pick>) => setPicks(x => x.map((o, j) => { if (i !== j) return o; const n = { ...o, ...p }; if (n.kind === "price" && !CHANNELS.includes(n.where)) n.where = "Web"; return n; }));
  const names = picks.filter(p => p.kind).map(name), twice = new Set(names).size < names.length;
  return <section className="wide choose">
    <form onSubmit={e => { e.preventDefault(); if (!twice) begin(start(picks), ai); }}><h2>What will you hide?</h2>
      {picks.map((p, i) => <fieldset key={i}><legend>Secret {i + 1}</legend><div>
        <label>Change<select value={p.kind} onChange={e => set(i, { kind: e.target.value as Pick["kind"] })}><option value="">Nothing</option><option value="price">Prices</option><option value="volume">Number of orders</option><option value="closed">Shop closed</option><option value="rain">Very rainy month</option></select></label>
        {(p.kind === "price" || p.kind === "volume") && <><label>Where<select value={p.where} onChange={e => set(i, { where: e.target.value })}>{[...CHANNELS, ...(p.kind === "volume" ? REGIONS : [])].map(w => <option key={w}>{w}</option>)}</select></label>
          <label>By how much<select value={p.percent} onChange={e => set(i, { percent: +e.target.value })}>{SIZES.map(n => <option key={n} value={n}>{n > 0 ? "Up" : "Down"} {Math.abs(n)}%</option>)}</select></label></>}
        {p.kind === "closed" && <label>For<select value={p.days} onChange={e => set(i, { days: +e.target.value })}>{[1, 2, 3].map(n => <option key={n} value={n}>{n} day{n > 1 ? "s" : ""}</option>)}</select></label>}</div></fieldset>)}
      {twice && <p className="error" role="alert">Two of your secrets are the same. Please change one.</p>}
      {s?.ai && <label className="check"><input type="checkbox" checked={ai} onChange={e => setAi(e.target.checked)} /><span>Use the OpenAI agents<small>Takes about a minute. Otherwise fixed-rule agents answer in seconds.</small></span></label>}
      <div className="actions"><button className="button" disabled={twice}>Seal it and start</button><button type="button" className="button quiet" onClick={() => begin(undefined, ai)}>Surprise me</button></div>
      <p className="small">"Surprise me" hides up to three random changes. Sometimes it hides nothing, to see if the agents make something up.</p></form>
    <aside><Envelope open={false} /><h3>Why you can trust this</h3><ul><li>The shop is made for you, so nobody has seen it before.</li><li>Your secret is sealed with a fingerprint before the agents start. Changing the secret later would break it.</li><li>You can download the exact rows the agents saw and give them to any other tool.</li></ul></aside>
  </section>;
}

function Truth({ o, seal, spots, by, left, change, again }: { o: Opened; seal: string; spots: NonNullable<Report["blind_spots"]>; by: string[]; left: number; change: number; again: () => void }) {
  const [ok, setOk] = useState<boolean | null>(null), [up, setUp] = useState(false), [err, setErr] = useState("");
  const found = o.hidden.filter(h => h.found).length, wrong = o.also.filter(a => !a.real), real = o.also.filter(a => a.real);
  if (tally.last !== seal) { tally.last = seal; tally.tests++; tally.hidden += o.hidden.length; tally.found += found; tally.wrong += wrong.length; }
  useEffect(() => { const t = setTimeout(() => setUp(true), 60);
    crypto.subtle?.digest("SHA-256", new TextEncoder().encode(o.opened)).then(b => setOk([...new Uint8Array(b)].map(x => x.toString(16).padStart(2, "0")).join("") === seal)); return () => clearTimeout(t); }, [seal]);
  const rows = async () => { try { setErr(""); const f = new FormData(); f.append("recipe", o.opened); const r = await fetch("/api/blind/rows", { method: "POST", body: f }); if (!r.ok) throw 0;
    const u = URL.createObjectURL(await r.blob()), x = document.createElement("a"); x.href = u; x.download = "evidrant-blind-test.csv"; x.click(); setTimeout(() => URL.revokeObjectURL(u), 1000); } catch { setErr("The rows could not be downloaded. Please try again."); } };
  const off = (h: Opened["hidden"][number]) => h.cents === null || !h.true_cents ? "" : (x => x < 1 ? "under 1%" : `${Math.round(x)}%`)(100 * Math.abs(h.cents - h.true_cents) / Math.abs(h.true_cents));
  const title = !o.hidden.length ? (wrong.length ? "Nothing was hidden, but the agents accepted a wrong cause." : "Nothing was hidden, and the agents made nothing up.") : found === o.hidden.length ? `Found ${["", "the hidden change", "both hidden changes"][found] ?? `all ${found} hidden changes`}.` : found ? `Found ${found} of ${o.hidden.length} hidden changes.` : `Missed ${["", "the hidden change", "both hidden changes"][o.hidden.length] ?? `all ${o.hidden.length} hidden changes`}.`;
  return <section className="wide truth"><div className="verdict"><Envelope open={up} code={seal} /><div><h2 aria-live="polite">{title}</h2>
      <p className="code">{ok === null ? "Checking the seal" : ok ? "Seal checked in your browser. The secret was not changed." : "The seal does not match."}</p></div></div>
    {o.hidden.length > 0 && <div className="scroll" tabIndex={0} role="region" aria-label="Hidden changes against the agents' answer"><table className="data"><thead><tr><th scope="col">What was hidden</th><th scope="col">True effect</th><th scope="col">Agents said</th><th scope="col">Off by</th><th scope="col">Result</th></tr></thead>
      <tbody>{o.hidden.map((h, i) => <tr key={h.key} style={{ animationDelay: `${0.5 + i * 0.18}s` }}><th scope="row">{h.label}</th><td>{money(h.true_cents, true)}</td><td>{h.cents === null ? "Nothing" : money(h.cents, true)}</td><td>{off(h)}</td><td><span className={"chip " + (h.found ? "supported" : "rejected")}>{h.found ? "Found" : "Missed"}</span></td></tr>)}</tbody></table></div>}
    {o.hidden.filter(h => !h.found).map(h => { const s = spots.find(g => g.key === h.key), p = Math.abs(+(h.label.match(/(\d+)%/)?.[1] ?? 100)); return s && p <= Math.ceil(s.percent) &&
      <p key={h.key} className="notice">Evidrant works out what it could miss before the envelope is opened, and this one was on the list. In this shop, {s.group} orders go up and down enough that a change under about {size(s.percent)} can look like an ordinary month.</p>; })}
    {wrong.map(a => <p key={a.key} className="error">Wrong cause accepted: {a.title}, {money(a.cents, true)}. It was marked "{GRADE[a.grade].toLowerCase()}".</p>)}
    {real.length > 0 && <p>Also counted, and real: {real.map(a => `${a.title.toLowerCase()} (${money(a.cents, true)})`).join(" and ")}. No two months have the same calendar and weather.</p>}
    <p>The total changed by {money(change, true)}. {money(Math.abs(left))} stayed unexplained. Investigated by {byWhom(by)}.</p>
    {tally.tests > 1 && <p className="tally">Your score so far: {tally.tests} tests, {tally.found} of {tally.hidden} hidden changes found, {tally.wrong} wrong cause{tally.wrong === 1 ? "" : "s"}.</p>}
    <div className="actions"><button className="button" onClick={again}>Try to beat them again</button><button className="button quiet" onClick={rows}>Download the rows they saw</button></div>
    {err && <p className="error" role="alert">{err}</p>}
    <p className="small">Put the same file into any other tool and compare. "Off by" compares with the recipe that made the shop, before random day-to-day noise.</p></section>;
}