import { Report, money } from "./api";

type Row = { key: string; label: string; from: number; to: number; cents: number; kind: "cause" | "gap" | "total" };

/** A waterfall of the change itself: it starts at zero and each step moves toward the total change. */
export default function Chart({ r }: { r: Report }) {
  let at = 0;
  const step = (key: string, label: string, cents: number, kind: Row["kind"]): Row => { const from = at; at += cents; return { key, label, from, to: at, cents, kind }; };
  const rows = [...r.causes.map(c => step(c.key, c.title, c.cents, "cause")), step("?", "We could not explain", r.unexplained, "gap")];
  rows.push({ key: "=", label: "Total change", from: 0, to: r.change, cents: r.change, kind: "total" });
  const lo = Math.min(0, ...rows.map(x => Math.min(x.from, x.to))), hi = Math.max(0, ...rows.map(x => Math.max(x.from, x.to))), w = hi - lo || 1;
  const pc = (v: number) => (100 * (v - lo)) / w;
  return <figure className="chart">
    <figcaption className="key"><span><i className="up" />Pushed the total up</span><span><i className="down" />Pushed it down</span><span><i className="gap" />Unexplained</span></figcaption>
    <table><caption className="sr">How each cause adds up to the total change</caption>
      <thead className="sr"><tr><th>Cause</th><th>Chart</th><th>Amount</th></tr></thead>
      <tbody>{rows.map(x => <tr key={x.key} className={x.kind} title={`${x.label}: ${money(x.cents, true)}`}>
        <th scope="row">{x.label}</th>
        <td className="plot" aria-hidden="true"><div><b className="zero" style={{ left: pc(0) + "%" }} />
          <i className={x.kind === "gap" ? "gap" : x.cents < 0 ? "down" : "up"} style={{ left: pc(Math.min(x.from, x.to)) + "%", width: `max(3px, ${(100 * Math.abs(x.cents)) / w}%)` }} /></div></td>
        <td className="amt">{money(x.cents, true)}</td></tr>)}</tbody></table>
  </figure>;
}
