import { AnchorHTMLAttributes, MouseEvent, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";
import { savedRun } from "./api";

/* Every page is a real address with its own HTML file. Once one is open, the rest are already loaded and change instantly. */
const subs = new Set<() => void>(), clean = (p: string) => p.replace(/\/+$/, "") || "/";
const tell = () => subs.forEach(f => f());
if (typeof window !== "undefined") addEventListener("popstate", () => { tell(); });

export function go(to: string) {
  const [path, spot] = to.split("#"), same = clean(path || location.pathname) === clean(location.pathname);
  history.pushState(null, "", to);
  const land = () => { flushSync(tell); const el = spot && document.getElementById(spot);
    if (el) el.scrollIntoView(); else if (!same) { scrollTo(0, 0); document.querySelector<HTMLElement>("h1")?.focus({ preventScroll: true }); } };
  if (!same && document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) document.startViewTransition(land); else land();
}
export const usePath = (first: string) => useSyncExternalStore(f => { subs.add(f); return () => { subs.delete(f); }; }, () => clean(location.pathname), () => first);

export function Link({ to, ...rest }: { to: string } & AnchorHTMLAttributes<HTMLAnchorElement>) {
  const click = (e: MouseEvent<HTMLAnchorElement>) => { rest.onClick?.(e); if (!e.defaultPrevented && e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) { e.preventDefault(); go(to); } };
  const warm = () => { if (to.startsWith("/saved/")) savedRun(to.slice(7)).catch(() => {}); };
  return <a {...rest} href={to} onClick={click} onPointerEnter={warm} onFocus={warm} />;
}
