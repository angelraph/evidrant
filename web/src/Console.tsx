import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import Chart from "./Chart";
import { Ev, money, RunState } from "./api";

export const TEAM = [["calendar", "Calendar"], ["quality", "Data Quality"], ["price", "Price"], ["demand", "Demand"], ["mix", "Mix"]] as const;
const quiet = () => typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Shows steps one at a time, at a speed people can follow. The server is usually faster than that. */
export function usePace(events: Ev[], over: boolean, ms: number, instant = false) {
  const lines = useMemo(() => events.filter(e => e.text), [events]);
  const [shown, set] = useState(instant ? 1e9 : 0), first = lines[0];
  const was = useRef(first);
  useEffect(() => { if (was.current !== first && !instant) { was.current = first; set(0); } }, [first, instant]);
  useEffect(() => { if (shown < lines.length) { const t = setTimeout(() => set(s => s + 1), quiet() ? 0 : ms); return () => clearTimeout(t); } }, [shown, lines.length, ms]);
  return { lines, seen: lines.slice(0, shown), done: over && lines.length > 0 && shown >= lines.length, skip: () => set(1e9) };
}

/** What the ledger held after the steps shown so far. */
export function ledger(seen: Ev[]) {
  const change: number = seen[0]?.data.change ?? 0, titles: Record<string, string> = {};
  let amounts: Record<string, number> = {}, unexplained = change;
  for (const e of seen) if (e.type === "judged" && e.data.verdict.grade !== "rejected") { titles[e.data.key] = e.data.claim.title; amounts = e.data.amounts; unexplained = e.data.unexplained; }
  return { change, unexplained, causes: Object.entries(amounts).map(([key, cents]) => ({ key, cents, label: titles[key] ?? key })) };
}

export function Log({ seen, now }: { seen: Ev[]; now?: boolean }) {
  return <ol className="log">{seen.map((e, i) => <li key={e.seq} className={e.type + (e.type === "judged" ? " " + e.data.verdict.grade : "") + (now && i === seen.length - 1 ? " now" : "")}>{e.text}<Trace e={e} /></li>)}</ol>;
}

/** The working view: who is on it, what is left, and every step. */
export default function Console({ run, seen, bar, foot }: { run: RunState; seen: Ev[]; bar: ReactNode; foot: ReactNode }) {
  const l = ledger(seen), turn = [...seen].reverse().find(e => e.type === "assigned"), last = seen[seen.length - 1];
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { const b = box.current; if (b) b.scrollTo({ top: b.scrollHeight, behavior: quiet() ? "auto" : "smooth" }); }, [seen.length]);
  const over = last?.type === "stopped", judging = last?.type === "found" && last.data.claims.length > 0;
  const top = Math.max(0.001, ...Object.values((turn?.data.scores ?? {}) as Record<string, number>));
  return <div className="console" aria-busy={run.phase === "running"}>
    <div className="bar">{bar}</div>
    <div className="panes">
      <div className="team"><h3>Agents</h3>
        <ul>{TEAM.map(([k, name]) => { const on = !over && !judging && turn?.data.agent === k, score = turn?.data.scores?.[k] ?? 0;
          return <li key={k} className={on ? "on" : ""}><span>{name}</span><small>{on ? "working" : over ? "finished" : score ? "waiting" : "resting"}</small><i style={{ transform: `scaleX(${over ? 0 : score / top})` }} /></li>; })}
          <li className={"skeptic" + (judging ? " on" : "")}><span>Skeptic</span><small>{judging ? "checking" : over ? "finished" : "waiting"}</small></li></ul>
        <p>The line under each agent shows how much it could still explain. The longest line goes next.</p></div>
      <div className="work">
        <div className="left"><span>Still unexplained</span><strong>{money(Math.abs(l.unexplained))}</strong><span>of a {money(Math.abs(l.change))} {l.change < 0 ? "drop" : "rise"}</span></div>
        <Chart {...l} /></div>
      <div className="feed" ref={box} tabIndex={0} role="region" aria-label="What the agents did"><Log seen={seen} now={!over} /></div>
    </div>
    <div className="foot">{foot}</div>
    <p className="sr" aria-live="polite">{over ? last.text : ""}</p>
  </div>;
}

function Trace({ e }: { e: Ev }) {
  const d = e.data, rows: [string, string][] = [];
  if (e.type === "assigned") for (const [k, v] of Object.entries(d.scores as Record<string, number>)) rows.push([k + " score", v.toFixed(3)]);
  if (e.type === "found") { rows.push(["worked by", d.by]); if (d.note) rows.push(["note", d.note]); for (const s of d.steps) rows.push(["used " + s.tool, s.error ?? JSON.stringify(s.input)]); }
  if (e.type === "judged") for (const [k, v] of Object.entries(d.verdict.checks)) rows.push([k.replaceAll("_", " "), typeof v === "object" ? JSON.stringify(v) : String(v)]);
  if (d.usage?.usd) rows.push(["AI cost", "$" + d.usage.usd.toFixed(4)]);
  return rows.length ? <details className="trace"><summary>Details</summary><dl>{rows.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></details> : null;
}
