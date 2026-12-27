export type Grade = "supported" | "located" | "rejected";
export type Cause = { key: string; kind: string; title: string; cents: number; grade: Grade; how_we_know: string; would_change_our_mind: string; checks: Record<string, unknown>; agent: string };
export type Report = { before: number; after: number; change: number; causes: Cause[]; supported: number; located: number; unexplained: number; stopped: string | null; by: string[]; usd: number; rounds: number; removed: string[]; headline: string };
export type Ev = { seq: number; at: number; type: string; text: string; data: any };
export type Config = { source: string; name: string; note: string; a: [string, string]; b: [string, string]; ai: boolean };
export type Run = { config: Config; events: Ev[]; report: Report | null };
export type Status = { ai: boolean; ai_configured: boolean; ai_needs_link: boolean; keep_hours: number; max_mb: number; example: { a: [string, string]; b: [string, string] } };
export type Column = { name: string; dates: Record<string, [string, string]>; number: boolean; distinct: number; sample: string[] };
export type Upload = { id: string; name: string; rows: number; columns: Column[]; formats: Record<string, string>; date_is_ambiguous: boolean;
  suggest: { date: string; date_format: string; amount: string; count: string | null; fee: string | null; groups: string[] } };
export type Built = { source: string; rows: number; skipped_rows: number; days: number; periods: { a: [string, string]; b: [string, string]; first: string; last: string } };
export type Saved = { id: string; title: string; recorded_at: string; by: string[] };

const CODE = "evidrant-ai-code";
export const keepCode = (c: string) => { try { sessionStorage.setItem(CODE, c); } catch { /* Private mode: fixed rules still work. */ } };
const code = () => { try { return sessionStorage.getItem(CODE) ?? ""; } catch { return ""; } };

export async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try { r = await fetch("/api" + path, { ...init, headers: { ...init?.headers as Record<string, string>, ...(code() && { "X-AI-Code": code() }) } }); } catch { throw new Error("We could not reach Evidrant. Check your connection and try again."); }
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof body?.detail === "string" ? body.detail : "Something went wrong. Please try again.");
  return body as T;
}
export const post = <T,>(path: string, data: unknown) => call<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

export const money = (c: number, sign = false) =>
  (c < 0 ? "−" : sign && c > 0 ? "+" : "") + "$" + (Math.abs(c) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const day = (s: string) => new Date(s + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const span = (p: [string, string]) => `${day(p[0])} to ${day(p[1])}`;
export const GRADE: Record<Grade, string> = { supported: "Backed by evidence", located: "We found where, not why", rejected: "Not counted" };
