import { money } from "./api";

export type Step = { key: string; label: string; cents: number };
type Row = Step & { from: number; to: number; kind: "cause" | "gap" | "total" };

/** A waterfall of the change itself: it starts at zero and each step moves toward the total change. */
export default function Chart({ causes, unexplained, change }: { causes: Step[]; unexplained: number; change: number }) {
  let at = 0;
  const step = (s: Step, kind: Row["kind"]): Row => { const from = at; at += s.cents; return { ...s, from, to: at, kind }; };
  const rows = [...causes.map(c => step(c, "cause")), step({ key: "?", label: "We could not explain", cents: unexplained }, "gap")];
  rows.push({ key: "=", label: "Total change", from: 0, to: change, cents: change, kind: "total" });
  const lo = Math.min(0, ...rows.map(x => Math.min(x.from, x.to))), hi = Math.max(0, ...rows.map(x => Math.max(x.from, x.to))), w = hi - lo || 1;
  const pc = (v: number) => (100 * (v - lo)) / w;
  return <figure className="chart">
    <table><caption className="sr">How each cause adds up to the total change</caption>
      <thead className="sr"><tr><th>Cause</th><th>Chart</th><th>Amount</th></tr></thead>
      <tbody>{rows.map(x => { const l = pc(Math.min(x.from, x.to)), r = Math.max(pc(Math.max(x.from, x.to)), l + 0.6);
        return <tr key={x.key} className={x.kind} title={`${x.label}: ${money(x.cents, true)}`}>
          <th scope="row">{x.label}</th>
          <td className="plot" aria-hidden="true"><div><b style={{ left: pc(0) + "%" }} />
            <i className={x.kind === "cause" ? (x.cents < 0 ? "down" : "up") : x.kind} style={{ clipPath: `inset(0 ${100 - r}% 0 ${l}% round 3px)` }} /></div></td>
          <td className="amt">{money(x.cents, true)}</td></tr>; })}</tbody></table>
    <figcaption><span><i className="up" />Pushed the total up</span><span><i className="down" />Pushed it down</span><span><i className="gap" />Unexplained</span></figcaption>
  </figure>;
}
