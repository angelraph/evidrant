import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "@fontsource/libre-caslon-text/400.css";
import "./style.css";
import Start from "./Start";
import Setup from "./Setup";
import Investigation from "./Investigation";
import { call, keepCode, Status } from "./api";

const here = () => location.hash.replace(/^#\/?/, "").split("/");
/* A judge link looks like /#/judge/CODE. The part after # is never sent to a server or written in its logs. */
const takeCode = () => {
  const [page, ...rest] = here();
  if (page !== "judge") return false;
  try { keepCode(decodeURIComponent(rest.join("/"))); } catch { /* A damaged link: fixed rules still work. */ }
  history.replaceState(null, "", "#/");
  return true;
};
takeCode();

function App() {
  const [at, go] = useState(here);
  const [status, setStatus] = useState<Status | null>(null);
  useEffect(() => {
    const f = () => { if (takeCode()) { location.reload(); return; } go(here()); scrollTo(0, 0); };
    addEventListener("hashchange", f);
    call<Status>("/status").then(setStatus).catch(() => {});
    return () => removeEventListener("hashchange", f);
  }, []);
  useEffect(() => { document.querySelector<HTMLElement>("h1")?.focus({ preventScroll: true }); }, [at.join("/")]);
  const [page, id] = at;
  return <>
    <a className="skip" href="#main" onClick={e => { e.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to content</a>
    <header><a className="brand" href="#/"><img src="/icon.svg" alt="" width="28" height="28" />Evidrant</a>
      <nav aria-label="Main"><a href="#/how">How it works</a></nav></header>
    <main id="main" tabIndex={-1}>
      {page === "setup" ? <Setup status={status} />
        : page === "run" && id ? <Investigation key={id} id={id} />
        : page === "saved" && id ? <Investigation key={id} id={id} saved />
        : page === "how" ? <How />
        : <Start status={status} />}
    </main>
    <footer>Evidrant explains numbers. It never changes your systems or sends anything on your behalf.</footer>
  </>;
}

function How() {
  return <section className="narrow">
    <h1 tabIndex={-1}>How Evidrant works</h1>
    <p className="lead">The part we cannot explain is in charge. It decides which agent works next, and when to stop.</p>
    <ol className="steps">
      <li><h2>It measures the gap</h2><p>Code compares your two periods and works out the exact change, to the cent.</p></li>
      <li><h2>It sends the right agent</h2><p>Calendar, Data Quality, Price, Demand and Mix agents each have their own tools. The biggest unexplained area picks who goes next.</p></li>
      <li><h2>The Skeptic checks every idea</h2><p>Each possible cause is tested against other periods. The Skeptic never sees the agent's reasoning, and it can turn an idea down.</p></li>
      <li><h2>The ledger does the maths</h2><p>AI never supplies an amount. When causes overlap, the credit is split fairly, so no dollar is counted twice.</p></li>
      <li><h2>It says what it does not know</h2><p>Causes plus the unexplained part always equal the total change.</p></li>
    </ol>
    <h2>What it cannot do</h2>
    <p>Evidrant works from records, so it can miss a cause that left no trace in your data. "Backed by evidence" means a cause passed our checks. It is not absolute proof.</p>
    <p><a className="button" href="#/">Try it</a></p>
  </section>;
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
