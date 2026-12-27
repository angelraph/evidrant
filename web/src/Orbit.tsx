import { useEffect, useRef, useState } from "react";
import daily from "./data/daily.json";
import { money } from "./api";

const DAY = 864e5, T0 = Date.parse(daily.start + "T00:00:00Z");
type Bar = { cents: number; trips: number; date: string; after: boolean };
const days = (p: [string, string], after: boolean): Bar[] => {
  const out: Bar[] = [];
  for (let t = Date.parse(p[0] + "T00:00:00Z"); t <= Date.parse(p[1] + "T00:00:00Z"); t += DAY) {
    const i = Math.round((t - T0) / DAY);
    if (i in daily.cents) out.push({ cents: daily.cents[i], trips: daily.trips[i], date: new Date(t).toISOString().slice(0, 10), after });
  }
  return out;
};
const long = (s: string) => new Date(s + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const TOP = Math.max(...daily.cents), TURN = 75, FRONT = Math.PI * 0.36;   // Seconds per turn, and where the amber marker sits.

/** The ring from the logo, made of real days. Bar height is that day's revenue, measured from zero. */
export default function Orbit({ a, b }: { a: [string, string]; b: [string, string] }) {
  const canvas = useRef<HTMLCanvasElement>(null), [paused, setPaused] = useState(false), [on, setOn] = useState<Bar>(() => days(b, true)[0]);
  const live = useRef({ paused: false, pointer: null as null | [number, number], bars: [] as Bar[], h: [] as number[], turn: 0.4, dirty: true });
  live.current.paused = paused;
  useEffect(() => { live.current.bars = [...days(a, false), ...days(b, true)]; live.current.dirty = true; }, [a.join(), b.join()]);

  useEffect(() => {
    const el = canvas.current!, g = el.getContext("2d")!, s = live.current, still = matchMedia("(prefers-reduced-motion: reduce)");
    let w = 0, h = 0, frame = 0, last = 0, seen = true, was = "";
    const size = new ResizeObserver(([e]) => { const d = Math.min(2, devicePixelRatio || 1); w = e.contentRect.width; h = e.contentRect.height; el.width = w * d; el.height = h * d; g.setTransform(d, 0, 0, d, 0, 0); s.dirty = true; wake(); });
    const eye = new IntersectionObserver(([e]) => { seen = e.isIntersecting; wake(); });
    const wake = () => { if (!frame && seen) { last = 0; frame = requestAnimationFrame(draw); } };
    if (still.matches) setPaused(true);

    const draw = (now: number) => {
      frame = 0;
      const dt = last ? Math.min(0.05, (now - last) / 1000) : 0; last = now;
      if (!s.paused && !s.pointer) s.turn += (dt * 2 * Math.PI) / TURN;
      const n = s.bars.length; let moving = false;
      s.h.length = n;
      for (let i = 0; i < n; i++) {
        const to = s.bars[i].cents / TOP, from = s.h[i] ?? (still.matches ? to : 0);
        s.h[i] = Math.abs(to - from) < 0.002 ? to : (moving = true, from + (to - from) * Math.min(1, dt * 7));
      }
      const R = Math.min(w * 0.44, h * 0.62), cx = w / 2, cy = h * 0.63, flat = 0.36, lean = 0.3, tall = Math.min(h * 0.36, R * 0.62), thick = Math.max(3, (R * Math.PI * 2) / n * 0.52);
      const spot = (t: number, r = R): [number, number, number] => { const x = Math.cos(t) * r, z = Math.sin(t); return [cx + x, cy + z * r * flat - x * lean, z]; };
      g.clearRect(0, 0, w, h);
      // The ring: wide at the front and thin at the back, as in the logo.
      const ribbon = (from: number, to: number, color: string) => { g.beginPath();
        for (let k = 0; k <= 60; k++) { const t = from + ((to - from) * k) / 60, p = spot(t, R * 1.1); k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); }
        for (let k = 60; k >= 0; k--) { const t = from + ((to - from) * k) / 60, p = spot(t, R * (1.1 + 0.055 * (1 + Math.sin(t)) / 2 + 0.004)); g.lineTo(p[0], p[1] + 5 * (1 + Math.sin(t))); }
        g.fillStyle = color; g.fill(); };
      ribbon(Math.PI, 2 * Math.PI, "#b9dcdc");
      const all = s.bars.map((b, i) => { const t = s.turn + (i / n) * 2 * Math.PI, p = spot(t); return { b, i, t, x: p[0], y: p[1], z: p[2], top: p[1] - s.h[i] * tall }; }).sort((p, q) => p.z - q.z);
      let pick = all[0], best = 1e9;
      for (const p of all) { const d = s.pointer ? Math.hypot(p.x - s.pointer[0], Math.min(0, s.pointer[1] - p.top) + Math.max(0, s.pointer[1] - p.y)) - p.z * 4 : Math.abs(Math.atan2(Math.sin(p.t - FRONT), Math.cos(p.t - FRONT))); if (d < best) { best = d; pick = p; } }
      for (const p of all) {
        const near = (p.z + 1) / 2, wide = thick * (0.72 + 0.4 * near);
        g.globalAlpha = p === pick ? 1 : 0.22 + 0.78 * near ** 1.3;
        g.fillStyle = p === pick ? "#eaa01c" : p.b.after ? "#048f8e" : "#011a34";
        g.fillRect(p.x - wide / 2, p.top, wide, p.y - p.top);
      }
      g.globalAlpha = 1;
      ribbon(0, Math.PI, "#048f8e");
      g.beginPath(); g.arc(pick.x, pick.top - thick * 1.5, Math.max(5, thick * 0.8), 0, 7); g.fillStyle = "#eaa01c"; g.fill();
      if (pick.b.date !== was) { was = pick.b.date; setOn(pick.b); }
      s.dirty = false;
      if (seen && (moving || !s.paused || s.pointer)) frame = requestAnimationFrame(draw); else last = 0;
    };
    const move = (e: PointerEvent) => { const r = el.getBoundingClientRect(); s.pointer = [e.clientX - r.left, e.clientY - r.top]; wake(); };
    const leave = () => { s.pointer = null; wake(); };
    el.addEventListener("pointermove", move); el.addEventListener("pointerleave", leave);
    size.observe(el); eye.observe(el);
    const poke = setInterval(() => { if (s.dirty || (!s.paused && !frame)) wake(); }, 300);
    return () => { cancelAnimationFrame(frame); clearInterval(poke); size.disconnect(); eye.disconnect(); el.removeEventListener("pointermove", move); el.removeEventListener("pointerleave", leave); };
  }, []);

  return <figure className="orbit">
    <canvas ref={canvas} role="img" aria-label="A turning ring of bars. Each bar is one real day of New York taxi revenue. Navy bars are the earlier month and teal bars are the later month." />
    <figcaption>
      <p><span>{long(on.date)}</span><strong>{money(on.cents)}</strong><span>{on.trips.toLocaleString("en-US")} trips</span></p>
      <button className="tiny" onClick={() => setPaused(!paused)} aria-pressed={paused}>{paused ? "Play" : "Pause"}</button>
    </figcaption>
  </figure>;
}
