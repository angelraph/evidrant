// Writes one HTML file per page, so each opens with its content already in place.
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import { pathToFileURL } from "node:url";

const { pages } = await import(pathToFileURL("build/server.js"));
const base = readFileSync("dist/index.html", "utf8"), safe = s => s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
const hidden = ["/run", "/judge", "/404"];
for (const p of pages()) {
  const file = `dist${p.path === "/" ? "/index" : p.path}.html`;
  mkdirSync(dirname(file), { recursive: true });
  writeFileSync(file, base.replace("<html lang=\"en\">", `<html lang="en" data-page="${p.path}">`).replaceAll("__TITLE__", safe(p.title)).replaceAll("__ABOUT__", safe(p.about))
    .replace("__ROBOTS__", hidden.includes(p.path) ? "noindex" : "index").replace("<!--page-->", () => p.html));
}
rmSync("build", { recursive: true });
console.log(`${pages().length} pages written`);
