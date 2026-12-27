import { useEffect, useState } from "react";
import { call, post, day, Saved, Status } from "./api";

export default function Start({ status }: { status: Status | null }) {
  const [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const [saved, setSaved] = useState<Saved[]>([]);
  useEffect(() => { call<Saved[]>("/recordings").then(setSaved).catch(() => {}); }, []);
  const example = async (source: string) => {
    setBusy(true); setErr("");
    try { location.hash = "/run/" + (await post<{ id: string }>("/runs", { source })).id; }
    catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  return <>
    <section className="hero">
      <div>
        <h1 tabIndex={-1}>Your number moved. Find out why.</h1>
        <p className="lead">Evidrant's agents trace a change in sales to its causes. Every dollar is accounted for, including the part nobody can explain.</p>
        <div className="actions">
          <button className="button" onClick={() => example("taxi")} disabled={busy}>{busy ? "Starting…" : "See a real example"}</button>
          <a className="button quiet" href="#/setup">Use my data</a>
        </div>
        <p className="small">No account needed. The example asks why New York taxi revenue rose between January 2024 and January 2025, using 6.3 million real trips.</p>
        <p className="small">Want a test with known answers? <button className="link" onClick={() => example("practice")} disabled={busy}>Try the made-up practice shop</button></p>
        {err && <p className="error" role="alert">{err}</p>}
        {status && !status.ai && <p className="notice">{!status.ai_configured ? "AI agents are switched off on this server." : status.ai_needs_link ? "Live AI agents need a judge link." : "AI agents are resting because the spending limit was reached."} Investigations use fixed rules instead, and every check still runs.</p>}
      </div>
      <Picture />
    </section>
    {saved.length > 0 && <section><h2>Saved investigations</h2><ul className="saved">{saved.map(s =>
      <li key={s.id}><a href={"#/saved/" + s.id}>{s.title}</a> <span className="small">Recorded {day(s.recorded_at)}</span></li>)}</ul></section>}
  </>;
}

/* An illustration of the idea. It carries no figures, so it cannot be mistaken for a result. */
const Picture = () => <svg className="picture" viewBox="0 0 420 300" role="img" aria-label="Illustration: a change broken into causes, with a small unexplained part left over">
  <defs><pattern id="hp" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="3" height="7" fill="#fff" opacity=".75" /></pattern></defs>
  <g fill="#fff" fontSize="15">
    <text x="28" y="44">What changed</text><rect x="28" y="54" width="364" height="26" rx="3" opacity=".95" />
    <text x="28" y="112">Weather</text><rect x="28" y="122" width="168" height="26" rx="3" fill="#ffb38f" />
    <text x="196" y="112">Closed day</text><rect x="198" y="122" width="84" height="26" rx="3" fill="#ffd9a0" />
    <text x="284" y="180">Partner sales</text><rect x="284" y="190" width="80" height="26" rx="3" fill="#a9dbe0" />
    <text x="392" y="248" textAnchor="end">Still unexplained</text><rect x="366" y="258" width="26" height="26" rx="3" fill="url(#hp)" stroke="#fff" />
  </g>
</svg>;
