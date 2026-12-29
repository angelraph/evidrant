import { FormEvent, useEffect, useRef, useState } from "react";
import { Built, current, day, pack, send as post, sheet, status as ask, Status, Upload } from "./api";
import { go, Link } from "./router";

const COUNTS = "Each row is one sale";
export default function Setup() {
  const [status, setStatus] = useState<Status | null>(null), file = useRef<Blob>(null), [name, setName] = useState(""), moved = useRef(false);
  useEffect(() => { ask().then(setStatus).catch(() => {}); }, []);
  const [up, setUp] = useState<Upload | null>(null), [built, setBuilt] = useState<Built | null>(null);
  const [busy, setBusy] = useState(""), [err, setErr] = useState(""), [drag, setDrag] = useState(false);
  const [c, setC] = useState({ date: "", date_format: "", amount: "", count: "", fee: "", groups: [] as string[], factors: [] as string[] });
  const [p, setP] = useState({ a0: "", a1: "", b0: "", b1: "" }), [ai, setAi] = useState(false);
  const step = built ? 3 : up ? 2 : 1;

  useEffect(() => { if (moved.current) document.querySelector<HTMLElement>("h1")?.focus(); moved.current = true; }, [step]);

  const act = async (label: string, f: () => Promise<void>) => { setBusy(label); setErr(""); try { await f(); } catch (e) { setErr((e as Error).message); } setBusy(""); };
  const [link, setLink] = useState("");
  const send = (f?: File) => f && act("Reading your file", () => read(f));
  const online = (e: FormEvent) => { e.preventDefault(); act("Getting the latest rows from Google Sheets", async () => read(await sheet(link))); };
  const read = async (f: File) => {
    if (f.size > (status?.max_mb ?? 25) * 1048576) throw new Error(`Files can be up to ${status?.max_mb ?? 25} MB.`);
    const small = await pack(f);
    if (small.size > (status?.max_sent_mb ?? 4) * 1048576) throw new Error("This file is too large to send, even compressed. Try daily totals per category instead.");
    file.current = small; setName(f.name);
    const u = await post<Upload>("/api/inspect", { file: small });
    setC({ ...u.suggest, count: u.suggest.count ?? "", fee: u.suggest.fee ?? "", factors: [] }); setUp(u);
  };
  const picked = { ...c, count: c.count || null, fee: c.fee || null };
  const columns = (e: FormEvent) => { e.preventDefault(); act("Preparing your data", async () => {
    const b = await post<Built>("/api/columns", { file: file.current!, columns: JSON.stringify(picked) });
    const { a, b: q } = b.periods; setP({ a0: a[0], a1: a[1], b0: q[0], b1: q[1] }); setBuilt(b);
  }); };
  const start = (e: FormEvent) => { e.preventDefault();
    if (p.a1 >= p.b0 && p.b1 >= p.a0) { setErr("The two periods overlap. Please choose dates that do not."); return; }
    current.start({ source: "file", columns: picked, a: [p.a0, p.a1], b: [p.b0, p.b1], ai: ai && !!status?.ai }, file.current!); go("/run"); };
  const flip = (k: "groups" | "factors", v: string) => setC({ ...c, [k]: c[k].includes(v) ? c[k].filter(x => x !== v) : [...c[k], v] });

  const dates = up?.columns.filter(x => Object.keys(x.dates).length) ?? [], nums = up?.columns.filter(x => x.number) ?? [];
  const fmts = Object.keys(dates.find(x => x.name === c.date)?.dates ?? {});
  const groups = up?.columns.filter(x => !Object.keys(x.dates).length && x.distinct >= 2 && x.distinct <= 200 && x.name !== c.amount && x.name !== c.count && !x.number) ?? [];
  const facts = nums.filter(x => x.name !== c.amount && x.name !== c.count && x.name !== c.fee);

  return <section className="plain form">
    <ol className="stepper" aria-label={`Step ${step} of 3`}>{["Data", "Columns", "Periods"].map((s, i) => <li key={s} className={i + 1 < step ? "past" : i + 1 === step ? "now" : ""}>{s}</li>)}</ol>
    <h1 tabIndex={-1}>{["Add your sales data", "Check the columns", "Pick two periods to compare"][step - 1]}</h1>
    <div aria-live="polite">{busy && <p className="notice">{busy}</p>}</div>
    {err && <p className="error" role="alert">{err}</p>}

    {step === 1 && <>
      <label className={"drop" + (drag ? " over" : "")} onDragOver={e => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); send(e.dataTransfer.files[0]); }}>
        <strong>Drop a CSV file here, or choose one</strong>
        <span>It needs a date column and an amount column. Categories such as store or channel make the answer better.</span>
        <input type="file" accept=".csv,text/csv" disabled={!!busy} onChange={e => { send(e.target.files?.[0]); e.target.value = ""; }} />
      </label>
      <form className="link" onSubmit={online}><h2>Or connect a Google Sheet</h2>
        <p>Evidrant reads the latest rows each time you paste the link, so there is no file to export.</p>
        <div><label htmlFor="sheet">Link to the sheet</label><input id="sheet" type="url" required value={link} onChange={e => setLink(e.target.value)} placeholder="https://docs.google.com/spreadsheets/..." autoComplete="off" />
          <button className="button" disabled={!!busy}>Read the sheet</button></div>
        <p className="small">In Google Sheets, choose Share, then "Anyone with the link" as Viewer. Anyone who has that link can open the sheet, so leave out private details.</p></form>
      <p>Not sure about the format? Read the <Link to="/guide">file guide</Link> or <a href="/sample.csv" download>download a sample file</a>.</p>
      <h2>What happens to your data</h2>
      <ul>
        <li>We read it to answer you, then delete it. The answer stays in this browser tab.</li>
        <li>Nothing goes to OpenAI unless you turn on AI agents. Then it receives column and category names, averages and dates, never your rows. It may keep them for up to 30 days to check for misuse.</li>
        <li>Please leave out names, emails and other personal details.</li>
      </ul>
    </>}

    {step === 2 && up && <form onSubmit={columns}>
      <p>We read {up.rows.toLocaleString()} rows from {name}. Here is what we think each column is. Change anything that looks wrong.</p>
      <div className="fields">
        <Pick id="date" label="Date" value={c.date} set={v => setC({ ...c, date: v, date_format: Object.keys(dates.find(x => x.name === v)!.dates)[0] })} options={dates.map(x => x.name)} />
        <Pick id="fmt" label="Date is written as" value={c.date_format} set={v => setC({ ...c, date_format: v })} options={fmts} show={f => up.formats[f]} />
        <Pick id="amount" label="Amount" value={c.amount} set={v => setC({ ...c, amount: v })} options={nums.map(x => x.name)} />
        <Pick id="count" label="Number of sales" value={c.count} set={v => setC({ ...c, count: v })} options={["", ...nums.map(x => x.name).filter(x => x !== c.amount)]} show={v => v || COUNTS} />
        <Pick id="fee" label="Fee included in the amount (optional)" value={c.fee} set={v => setC({ ...c, fee: v, factors: c.factors.filter(x => x !== v) })} options={["", ...nums.map(x => x.name).filter(x => x !== c.amount && x !== c.count)]} show={v => v || "No separate fee"} />
      </div>
      {up.date_is_ambiguous && <p className="notice">Your dates could be read two ways. With this choice, the file runs from {(dates.find(x => x.name === c.date)?.dates[c.date_format] ?? []).map(day).join(" to ")}. Please check that this is right.</p>}
      {groups.length > 0 && <fieldset><legend>Categories to look into (up to 3)</legend>{groups.map(g =>
        <Check key={g.name} label={g.name} hint={g.sample.join(", ")} on={c.groups.includes(g.name)} off={!c.groups.includes(g.name) && c.groups.length >= 3} set={() => flip("groups", g.name)} />)}</fieldset>}
      {facts.length > 0 && <fieldset><legend>Outside factors that may affect sales (optional)</legend><p className="small">For example rain, temperature or advertising spend. We use the daily average.</p>{facts.map(g =>
        <Check key={g.name} label={g.name} hint={g.sample.join(", ")} on={c.factors.includes(g.name)} off={!c.factors.includes(g.name) && c.factors.length >= 5} set={() => flip("factors", g.name)} />)}</fieldset>}
      <div className="actions"><button className="button" disabled={!!busy}>Continue</button><button type="button" className="button quiet" onClick={() => { setUp(null); setErr(""); }}>Choose other data</button></div>
    </form>}

    {step === 3 && built && <form onSubmit={start}>
      <p>Your data covers {day(built.periods.first)} to {day(built.periods.last)}. We suggest the periods below.{built.skipped_rows > 0 && ` We skipped ${built.skipped_rows.toLocaleString()} rows that could not be read.`}</p>
      <fieldset className="period"><legend>Before</legend><Day id="a0" label="From" v={p.a0} set={v => setP({ ...p, a0: v })} b={built} /><Day id="a1" label="To" v={p.a1} set={v => setP({ ...p, a1: v })} b={built} /></fieldset>
      <fieldset className="period"><legend>After</legend><Day id="b0" label="From" v={p.b0} set={v => setP({ ...p, b0: v })} b={built} /><Day id="b1" label="To" v={p.b1} set={v => setP({ ...p, b1: v })} b={built} /></fieldset>
      {status?.ai ? <Check label="Use AI agents" hint="Sends category names, averages and dates to OpenAI, never your rows" on={ai} set={() => setAi(!ai)} />
        : <p className="notice">Fixed-rule agents will investigate. Every check still runs, and nothing is sent to OpenAI.</p>}
      <div className="actions"><button className="button" disabled={!!busy}>Find out why</button><button type="button" className="button quiet" onClick={() => { setBuilt(null); setErr(""); }}>Back</button></div>
    </form>}
  </section>;
}

const Pick = ({ id, label, value, set, options, show = v => v }: { id: string; label: string; value: string; set: (v: string) => void; options: string[]; show?: (v: string) => string }) =>
  <div><label htmlFor={id}>{label}</label><select id={id} value={value} onChange={e => set(e.target.value)}>{options.map(o => <option key={o} value={o}>{show(o)}</option>)}</select></div>;
const Check = ({ label, hint, on, off, set }: { label: string; hint: string; on: boolean; off?: boolean; set: () => void }) =>
  <label className="check"><input type="checkbox" checked={on} disabled={off} onChange={set} /><span>{label}<small>{hint}</small></span></label>;
const Day = ({ id, label, v, set, b }: { id: string; label: string; v: string; set: (v: string) => void; b: Built }) =>
  <div><label htmlFor={id}>{label}</label><input id={id} type="date" required value={v} min={b.periods.first} max={b.periods.last} onChange={e => set(e.target.value)} /></div>;
