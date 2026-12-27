import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Chart from "./Chart";
import { call, Cause, Config, day, Ev, GRADE, money, Report, Run, span } from "./api";

const PACE = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 550;

export default function Investigation({ id, saved = false }: { id: string; saved?: boolean }) {
  const [cfg, setCfg] = useState<Config | null>(null), [rep, setRep] = useState<Report | null>(null), [ev, setEv] = useState<Ev[]>([]);
  const [shown, setShown] = useState(0), [err, setErr] = useState(""), [retry, setRetry] = useState(0), [rec, setRec] = useState("");
  const [mark, setMark] = useState<Record<string, "keep" | "reject">>({}), [note, setNote] = useState("");
  const last = useRef(0), first = useRef(true);

  useEffect(() => {
    let off = false, t = 0, misses = 0;
    const tick = async () => {
      try {
        const r = await call<Run & { recorded_at?: string }>(saved ? `/recordings/${id}` : `/runs/${id}?after=${last.current}`);
        if (off) return;
        misses = 0; setErr(""); setCfg(r.config); setRep(r.report); if (r.recorded_at) setRec(r.recorded_at);
        // Someone returning to a finished investigation goes straight to the answer.
        if (first.current && r.report?.stopped && !saved && Date.now() / 1000 - r.events[r.events.length - 1].at > 20) setShown(1e9);
        first.current = false;
        if (r.events.length) { const n = r.events[r.events.length - 1].seq; if (n > last.current) { last.current = n; setEv(e => [...e, ...r.events]); } }
        if (!r.report?.stopped) t = window.setTimeout(tick, 800);
      } catch (e) {
        if (off) return;
        if (++misses >= 4 || first.current) setErr((e as Error).message); else t = window.setTimeout(tick, 1500 * misses);
      }
    };
    tick();
    return () => { off = true; clearTimeout(t); };
  }, [id, saved, retry]);

  const lines = useMemo(() => ev.filter(e => e.text), [ev]);
  useEffect(() => { if (shown < lines.length) { const t = setTimeout(() => setShown(s => s + 1), shown ? PACE : 0); return () => clearTimeout(t); } }, [shown, lines.length]);
  const done = !!rep?.stopped && shown >= lines.length;
  // The skip button disappears with the live view, so move keyboard focus to the answer.
  useEffect(() => { if (done && document.activeElement === document.body) document.querySelector<HTMLElement>("h1")?.focus(); }, [done]);
  const seen = lines.slice(0, shown);
  const change = lines[0]?.data.change ?? 0;
  const gap = [...seen].reverse().find(e => e.type === "judged")?.data.unexplained ?? change;
  const top = Math.max(1, ...[change, ...lines.filter(e => e.type === "judged").map(e => e.data.unexplained)].map(Math.abs));

  const without = (m: typeof mark) => Object.keys(m).filter(k => m[k] === "reject").map(k => "without=" + encodeURIComponent(k)).join("&");
  const all = useRef<Cause[]>([]);
  if (rep && !rep.removed.length) all.current = rep.causes;
  const decide = useCallback(async (k: string, v: "keep" | "reject") => {
    const m = { ...mark, [k]: v }; setNote("");
    try { setRep((await call<Run>(`/runs/${id}?after=1000000&${without(m)}`)).report); setMark(m); setNote(v === "reject" ? "Rejected. The remaining amounts were worked out again." : "Kept."); }
    catch (e) { setNote((e as Error).message); }
  }, [mark, id]);
  const forget = async () => {
    if (!confirm("Delete this investigation and its data? This cannot be undone.")) return;
    try { await call(`/runs/${id}`, { method: "DELETE" }); location.hash = "/"; } catch (e) { setNote((e as Error).message); }
  };

  if (err) return <section className="narrow"><h1 tabIndex={-1}>We hit a problem</h1><p className="error" role="alert">{err}</p>
    <div className="actions"><button className="button" onClick={() => { first.current = true; setErr(""); setRetry(retry + 1); }}>Try again</button><a className="button quiet" href="#/">Start over</a></div></section>;
  if (!cfg || !rep) return <section className="narrow"><h1 tabIndex={-1}>Getting ready…</h1><p>This takes a few seconds.</p></section>;

  const context = <p className="small">{cfg.name}: {span(cfg.a)}, compared with {span(cfg.b)}. {cfg.note}{saved && <strong> Recorded on {day(rec)}, not live.</strong>}</p>;
  const log = <ol className="log">{seen.map((e, i) => <li key={e.seq} className={e.type + (e.type === "judged" ? " " + e.data.verdict.grade : "") + (!done && i === seen.length - 1 ? " now" : "")}>{e.text}<Trace e={e} /></li>)}</ol>;

  if (!done) return <section className="live">
    <div>{context}<h1 tabIndex={-1}>Looking for the reasons</h1>
      <div className="meter"><span>Still unexplained</span><strong>{money(Math.abs(gap))}</strong>
        <div role="progressbar" aria-label="Share of the change still unexplained" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((100 * Math.abs(gap)) / top)}><i style={{ width: (100 * Math.abs(gap)) / top + "%" }} /></div>
        <p className="small">of a {money(Math.abs(change))} {change < 0 ? "drop" : "rise"}. This can grow for a moment when causes pull in opposite directions.</p></div>
      <button className="button quiet" onClick={() => setShown(1e9)} disabled={!rep.stopped}>{rep.stopped ? "Skip to the result" : "Agents are working…"}</button></div>
    <div><h2>What the agents are doing</h2>{log}<p className="sr" aria-live="polite">{seen[seen.length - 1]?.text}</p></div>
  </section>;

  const by = rep.by.map(b => b === "rules" ? "fixed rules, without AI" : `OpenAI ${b}`).join(" and ") || "calendar facts only";
  return <>
    <section className="result">
      {context}
      <h1 tabIndex={-1}>{rep.headline}</h1>
      <dl className="figures">
        <div><dt>Backed by evidence</dt><dd>{money(rep.supported, true)}</dd></div>
        <div><dt>Found where, not why</dt><dd>{money(rep.located, true)}</dd></div>
        <div><dt>Could not explain</dt><dd>{money(rep.unexplained, true)}</dd></div>
        <div><dt>Total change</dt><dd>{money(rep.change, true)}</dd></div>
      </dl>
      <Chart r={rep} />
      <p className="small">{rep.stopped} Investigated by {by}. Code calculated every amount.{rep.usd > 0 && ` AI cost: $${rep.usd.toFixed(3)}.`}</p>
    </section>
    <section><h2>Causes</h2>
      {!saved && all.current.length > 0 && <p>Keep the ones you agree with. If you reject one, we work out the rest again.</p>}
      <p aria-live="polite" className="small">{note}</p>
      {all.current.length === 0 && <p>No cause passed our checks, so we are not going to guess. A longer history or more category columns may help.</p>}
      <div className="causes">{all.current.map(c0 => {
        const c = rep.causes.find(x => x.key === c0.key), m = mark[c0.key];
        return <article key={c0.key} className={c ? "" : "gone"}>
          <div className="top"><h3>{c0.title}</h3><strong>{c ? money(c.cents, true) : "Rejected"}</strong></div>
          <p className={"grade " + c0.grade}><span aria-hidden="true">{c0.grade === "supported" ? "✓" : "?"}</span>{GRADE[c0.grade]}</p>
          <h4>How we know</h4><p>{c0.how_we_know}</p><h4>What would change our mind</h4><p>{c0.would_change_our_mind}</p>
          {!saved && <div className="actions" role="group" aria-label={"Your decision on " + c0.title}>
            <button className="button quiet" aria-pressed={m === "keep"} onClick={() => decide(c0.key, "keep")}>Keep</button>
            <button className="button quiet" aria-pressed={m === "reject"} onClick={() => decide(c0.key, "reject")}>Reject</button></div>}
        </article>;
      })}</div>
    </section>
    <section><div className="actions">
      {!saved && <a className="button" href={`/api/runs/${id}/report.md?${without(mark)}`} download>Download the report</a>}
      <a className="button quiet" href="#/setup">Use my data</a>{!saved && <button className="button quiet" onClick={forget}>Delete this investigation</button>}</div>
      <details><summary>See every step the agents took</summary>{log}</details>
    </section>
  </>;
}

function Trace({ e }: { e: Ev }) {
  const d = e.data, rows: [string, string][] = [];
  if (e.type === "assigned") for (const [k, v] of Object.entries(d.scores as Record<string, number>)) rows.push([k + " score", v.toFixed(3)]);
  if (e.type === "found") { rows.push(["worked by", d.by]); for (const s of d.steps) rows.push(["used " + s.tool, s.error ?? JSON.stringify(s.input)]); }
  if (e.type === "judged") for (const [k, v] of Object.entries(d.verdict.checks)) rows.push([k.replaceAll("_", " "), typeof v === "object" ? JSON.stringify(v) : String(v)]);
  if (d.usage?.usd) rows.push(["AI cost", "$" + d.usage.usd.toFixed(4)]);
  return rows.length ? <details className="trace"><summary>Details</summary><dl>{rows.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></details> : null;
}
