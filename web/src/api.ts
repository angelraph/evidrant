import { useSyncExternalStore } from "react";

export type Grade = "supported" | "located" | "rejected";
export type Cause = { key: string; kind: string; title: string; cents: number; grade: Grade; how_we_know: string; would_change_our_mind: string; checks: Record<string, unknown>; agent: string };
export type Report = { before: number; after: number; change: number; causes: Cause[]; supported: number; located: number; unexplained: number; stopped: string | null; by: string[]; usd: number; rounds: number; removed: string[]; headline: string; blind_spots?: { key: string; group: string; percent: number }[] };
export type Ev = { seq: number; at: number; type: string; text: string; data: any };
export type Config = { source: string; name: string; note: string; a: [string, string]; b: [string, string]; ai: boolean; seal?: string };
export type Variant = { cents: Record<string, number>; supported: number; located: number; unexplained: number; stopped: string };
export type Hide = { kind: "price" | "volume"; where: string; percent: number } | { kind: "closed"; days: number } | { kind: "rain" };
export type Opened = { opened: string; seal: string; hidden: { key: string; label: string; true_cents: number; found: boolean; cents: number | null; grade: Grade | null }[];
  also: { key: string; title: string; cents: number; grade: Grade; real: boolean; true_cents: number | null }[] };
export type Answer = { blind?: Opened; config: Config; events: Ev[]; report: Report; variants: Record<string, Variant>; ms?: number; recorded_at?: string };
export type Status = { ai: boolean; ai_configured: boolean; ai_needs_link: boolean; max_mb: number; max_sent_mb: number };
export type Column = { name: string; dates: Record<string, [string, string]>; number: boolean; distinct: number; sample: string[] };
export type Upload = { rows: number; columns: Column[]; formats: Record<string, string>; date_is_ambiguous: boolean;
  suggest: { date: string; date_format: string; amount: string; count: string | null; fee: string | null; groups: string[] } };
export type Columns = Upload["suggest"] & { factors: string[] };
export type Built = { rows: number; skipped_rows: number; days: number; periods: { a: [string, string]; b: [string, string]; first: string; last: string } };
export type Spec = { source: "taxi" | "practice" | "file" | "blind"; hide?: Hide[]; columns?: Columns; a?: [string, string]; b?: [string, string]; ai?: boolean };

const CODE = "evidrant-ai-code", LAST = "evidrant-last-run";
const keep = (k: string, v?: string): string => { try { if (v !== undefined) sessionStorage.setItem(k, v); return sessionStorage.getItem(k) ?? ""; } catch { return ""; } };
export const keepCode = (c: string) => { keep(CODE, c); known = null; };

class Refused extends Error {}
async function ask(path: string, init?: RequestInit): Promise<Response> {
  const code = keep(CODE);
  let r: Response;
  try { r = await fetch(path, { ...init, headers: code && path.startsWith("/api") ? { "X-AI-Code": code } : {} }); }
  catch { throw new Error("We could not reach Evidrant. Check your connection and try again."); }
  if (r.ok) return r;
  const body = await r.json().catch(() => null);
  throw new Refused(typeof body?.detail === "string" ? body.detail : r.status === 413 ? "This file is too large to send." : "Something went wrong. Please try again.");
}
export const get = async <T,>(path: string) => (await ask(path)).json() as Promise<T>;
export const send = async <T,>(path: string, parts: Record<string, string | Blob>) => (await ask(path, { method: "POST", body: form(parts) })).json() as Promise<T>;
export const sheet = async (link: string) => new File([await (await ask("/api/sheet", { method: "POST", body: form({ link }) })).blob()], "your Google Sheet", { type: "text/csv" });
const form = (parts: Record<string, string | Blob>) => { const f = new FormData(); for (const [k, v] of Object.entries(parts)) f.append(k, v); return f; };

let known: Promise<Status> | null = null;
export const status = () => known ??= get<Status>("/api/status").catch(e => { known = null; throw e; });
const saved = new Map<string, Promise<Answer>>();
export const savedRun = (id: string) => { if (!saved.has(id)) saved.set(id, get<Answer>(`/saved/${id}.json`).catch(e => { saved.delete(id); throw e; })); return saved.get(id)!; };

/** Spreadsheets shrink about ten times, so big files travel quickly and fit the host's limit. */
export async function pack(file: File): Promise<Blob> {
  if (typeof CompressionStream === "undefined") return file;
  return new Response(file.stream().pipeThrough(new CompressionStream("gzip"))).blob();
}

/** One investigation. Steps arrive as they happen. If the connection drops, it sends back the steps it has and carries on. */
export type RunState = { phase: "idle" | "running" | "done" | "failed"; spec: Spec | null; config: Config | null; events: Ev[]; answer: Answer | null; error: string };
const EMPTY: RunState = { phase: "idle", spec: null, config: null, events: [], answer: null, error: "" };
export class Run {
  state = EMPTY;
  private subs = new Set<() => void>();
  private stop: AbortController | null = null;
  constructor(private remember = false) {}
  subscribe = (f: () => void) => { this.subs.add(f); return () => { this.subs.delete(f); }; };
  private set(s: Partial<RunState>) { this.state = { ...this.state, ...s }; this.subs.forEach(f => f()); }

  show(answer: Answer) { this.stop?.abort(); this.set({ ...EMPTY, phase: "done", config: answer.config, events: answer.events, answer }); }

  async start(spec: Spec, file?: Blob, have: Ev[] = []) {
    this.stop?.abort();
    const mine = this.stop = new AbortController();
    this.set({ ...EMPTY, phase: "running", spec, events: have });
    for (let tries = 0; ; tries++) {
      // Every blind test is a new shop, so a dropped one starts again.
      if (tries && spec.source === "blind") this.set({ config: null, events: [] });
      try {
        const parts: Record<string, string | Blob> = { spec: JSON.stringify({ ...spec, log: this.state.events }) };
        if (file) parts.file = file;
        const r = await ask("/api/runs", { method: "POST", body: form(parts), signal: mine.signal });
        const read = r.body!.pipeThrough(new TextDecoderStream()).getReader();
        for (let rest = ""; ;) {
          const { done, value } = await read.read();
          if (done) break;
          const lines = (rest + value).split("\n"); rest = lines.pop()!;
          for (const l of lines) this.take(JSON.parse(l));
        }
        if (this.state.phase !== "running") return;
        throw new Error("The connection ended early.");
      } catch (e) {
        if (mine.signal.aborted) return;
        if (e instanceof Refused || tries >= 3) { this.set({ phase: "failed", error: (e as Error).message }); return; }
        await new Promise(ok => setTimeout(ok, 800 * (tries + 1)));
        if (mine.signal.aborted) return;
      }
    }
  }
  private take(m: any) {
    if (m.config) this.set({ config: m.config });
    if (m.event) this.set({ events: [...this.state.events, m.event] });
    if (m.error) this.set({ phase: "failed", error: m.error });
    if (m.report) this.set({ phase: "done", answer: { config: this.state.config!, events: this.state.events, report: m.report, variants: m.variants, ms: m.ms, blind: m.blind } });
    if (this.remember && this.state.answer) keep(LAST, JSON.stringify(this.state.answer));
  }
  /** After a page refresh, the answer comes back from this browser tab. Nothing is kept on the server. */
  recall() {
    if (this.state.phase !== "idle") return true;
    try { const a = JSON.parse(keep(LAST)); if (a?.report) { this.show(a); return true; } } catch { /* Nothing saved. */ }
    return false;
  }
  forget() { this.stop?.abort(); try { sessionStorage.removeItem(LAST); } catch { /* Nothing saved. */ } this.set(EMPTY); }
}
export const current = new Run(true);
export const useRun = (r: Run) => useSyncExternalStore(r.subscribe, () => r.state, () => EMPTY);

/** The answer with some causes rejected. Every combination was worked out by the server in advance. */
export function without(a: Answer, gone: string[]): Report {
  const v = a.variants[[...gone].sort().join("|")];
  if (!v) return a.report;
  return { ...a.report, ...v, removed: gone, causes: a.report.causes.filter(c => c.key in v.cents).map(c => ({ ...c, cents: v.cents[c.key] })) };
}

const two = { minimumFractionDigits: 2, maximumFractionDigits: 2 };
export const money = (c: number, sign = false) => (c < 0 ? "−" : sign && c > 0 ? "+" : "") + "$" + (Math.abs(c) / 100).toLocaleString("en-US", two);
export const short = (c: number, sign = false) => { const d = Math.abs(c) / 100, s = c < 0 ? "−" : sign && c > 0 ? "+" : "";
  return s + "$" + (d >= 1e6 ? (d / 1e6).toFixed(2) + "M" : d >= 1e4 ? (d / 1e3).toFixed(1) + "K" : d.toLocaleString("en-US", two)); };
const at = (s: string) => new Date(s + "T12:00:00Z");
export const day = (s: string) => at(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
export const month = (s: string) => at(s).toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
/** "January 2024" for a whole month, otherwise both dates. */
export const span = (p: [string, string]) => p[0].endsWith("-01") && +p[1].slice(8) === new Date(Date.UTC(+p[0].slice(0, 4), +p[0].slice(5, 7), 0)).getUTCDate() && p[0].slice(0, 7) === p[1].slice(0, 7) ? month(p[0]) : `${day(p[0])} to ${day(p[1])}`;
/** 6.4 -> "7%". Rounded up, so it never promises more than the data can show. */
export const size = (p: number) => `${Math.ceil(p)}%`;
export const limit = (p: number) => p > 100 ? "even a doubling" : `under about ${size(p)}`;
export const GRADE: Record<Grade, string> = { supported: "Backed by evidence", located: "Found where, not why", rejected: "Not counted" };
export const byWhom = (by: string[]) => by.map(b => b === "rules" ? "fixed rules, without AI" : `OpenAI ${b}`).join(" and ") || "calendar facts only";

export function markdown(r: Report, c: Config): string {
  const safe = (s: string) => s.replace(/\s+/g, " ").replace(/[\\`*_[\]<>|#]/g, "\\$&");
  return [`# What changed: ${safe(c.name)}`, `${c.a.join(" to ")}, compared with ${c.b.join(" to ")}`,
    `The total ${r.change < 0 ? "fell" : "rose"} by ${money(Math.abs(r.change))}. ${money(Math.abs(r.unexplained))} is unexplained.`,
    ["| Cause | Amount | Confidence |", "|---|---:|---|", ...r.causes.map(x => `| ${safe(x.title)} | ${money(x.cents, true)} | ${GRADE[x.grade]} |`),
      `| We could not explain | ${money(r.unexplained, true)} | |`, `| **Total change** | **${money(r.change, true)}** | |`].join("\n"),
    ...r.causes.map(x => `## ${safe(x.title)}\n\nHow we know: ${safe(x.how_we_know)}\n\nWhat would change our mind: ${safe(x.would_change_our_mind)}`),
    ...(r.removed.length ? [`Rejected by the reader: ${safe(r.removed.join(", "))}`] : []),
    ...(r.blind_spots?.length ? [`## What could still be hiding\n\nChanges in activity of this size can look like ordinary ups and downs in this data, so we could miss them:\n\n${r.blind_spots.map(g => `- ${safe(g.group)}: ${limit(g.percent)}`).join("\n")}`] : []),
    `Investigated by: ${byWhom(r.by)}. Amounts are calculated by code, not by AI.`].join("\n\n") + "\n";
}
