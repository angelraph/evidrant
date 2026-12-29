import { ReactNode, useEffect, useState } from "react";
import Blind from "./Blind";
import Home from "./Home";
import Logo from "./Logo";
import Setup from "./Setup";
import { Live, Saved } from "./Investigation";
import { About, Accuracy, Agents, Credits, Examples, Faq, Guide, How, Missing, Privacy, Terms } from "./Pages";
import { keepCode } from "./api";
import { go, Link, usePath } from "./router";

/** address: [title, description, page] */
export const PAGES: Record<string, [string, string, () => ReactNode]> = {
  "/": ["Evidrant: find out why your number moved", "AI agents trace a change in sales to its causes, show their evidence, and say what they cannot explain.", () => <Home />],
  "/blind-test": ["Blind test", "Hide a change in a shop, seal it, and see whether the agents find it.", () => <Blind />],
  "/how-it-works": ["How it works", "The unexplained part of a change decides which agent works next, and when to stop.", () => <How />],
  "/agents": ["The agents", "Six agents, each with one job, its own tools, and no way to state an amount.", () => <Agents />],
  "/examples": ["Examples", "Replay recorded AI investigations on real taxi data and a made-up shop, or run your own.", () => <Examples />],
  "/accuracy": ["Accuracy", "What we tested, what went wrong, and what we have not shown.", () => <Accuracy />],
  "/guide": ["Prepare your data", "How to prepare a sales file or Google Sheet for Evidrant.", () => <Guide />],
  "/faq": ["Questions", "Short answers about files, results, AI and privacy.", () => <Faq />],
  "/about": ["About", "Why we built Evidrant, and what is new about it.", () => <About />],
  "/privacy": ["Privacy", "Your data is read, answered and forgotten.", () => <Privacy />],
  "/terms": ["Terms of use", "Plain rules for using Evidrant.", () => <Terms />],
  "/credits": ["Credits", "The work and data that Evidrant builds on.", () => <Credits />],
  "/new": ["Use my data", "Add a sales file or a Google Sheet and find out why the total changed.", () => <Setup />],
  "/run": ["Your investigation", "Your investigation.", () => <Live />],
  "/judge": ["Judge link", "Turns on live AI agents for judges.", () => <Judge />],
  "/saved/new-york-taxis": ["New York taxis, recorded AI run", "OpenAI agents explain a rise in New York taxi revenue.", () => <Saved key="t" id="new-york-taxis" />],
  "/saved/practice-shop": ["Practice shop, recorded AI run", "OpenAI agents explain a fall in a made-up shop's sales.", () => <Saved key="p" id="practice-shop" />],
  "/404": ["Page not found", "This page does not exist.", () => <Missing />],
};
export const titleOf = (p: string) => p === "/" ? PAGES["/"][0] : `${(PAGES[p] ?? PAGES["/404"])[0]} | Evidrant`;

const NAV = [["/blind-test", "Blind test"], ["/how-it-works", "How it works"], ["/examples", "Examples"], ["/accuracy", "Accuracy"], ["/faq", "FAQ"]];
const FOOT: [string, string[][]][] = [["Product", [["/blind-test", "Blind test"], ["/how-it-works", "How it works"], ["/agents", "Agents"], ["/examples", "Examples"], ["/accuracy", "Accuracy"]]],
  ["Help", [["/new", "Use my data"], ["/guide", "Prepare your data"], ["/faq", "Questions"]]], ["Evidrant", [["/about", "About"], ["/credits", "Credits"], ["/privacy", "Privacy"], ["/terms", "Terms"]]]];

export default function App({ path }: { path: string }) {
  const at = usePath(path), [open, setOpen] = useState(false), page = PAGES[at] ?? PAGES["/404"];
  useEffect(() => { document.title = titleOf(at); setOpen(false); }, [at]);
  useEffect(() => { if (!open) return; const f = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); document.getElementById("menu")?.focus(); } }; addEventListener("keydown", f); return () => removeEventListener("keydown", f); }, [open]);
  const links = NAV.map(([to, name]) => <Link key={to} to={to} aria-current={at === to ? "page" : undefined}>{name}</Link>);
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <header><div><Link className="brand" to="/"><Logo /></Link>
      <nav aria-label="Main" className={open ? "open" : ""} id="nav">{links}</nav>
      <Link className="button small" to="/new">Use my data</Link>
      <button id="menu" className="menu" aria-expanded={open} aria-controls="nav" onClick={() => setOpen(!open)}>{open ? "Close" : "Menu"}</button></div></header>
    <main id="main" key={at} tabIndex={-1}>{page[2]()}</main>
    <footer><div><Link className="brand" to="/"><Logo /></Link><p>Evidrant explains numbers. It never changes your systems or sends messages for you.</p></div>
      {FOOT.map(([name, list]) => <nav key={name} aria-label={name}><h2>{name}</h2>{list.map(([to, n]) => <Link key={to} to={to}>{n}</Link>)}</nav>)}</footer>
  </>;
}

/** The code follows the # in the address, so it is never sent in the request or written to a server log. */
function Judge() {
  const [ok, setOk] = useState<boolean | null>(null);
  useEffect(() => { let c = ""; try { c = decodeURIComponent(location.hash.slice(1)); } catch { /* A damaged link. */ }
    if (c) { keepCode(c); history.replaceState(null, "", "/judge"); } setOk(!!c); }, []);
  return <section className="plain"><h1 tabIndex={-1}>{ok === false ? "This link has no code" : "Welcome, judge"}</h1>
    <p className="lead">{ok === false ? "Please use the full link from the testing instructions." : "In this tab you can now run the OpenAI agents live. Open the examples and choose \"Run it now with OpenAI\"."}</p>
    <div className="actions"><button className="button" onClick={() => go("/examples")}>Open the examples</button></div></section>;
}
