import { renderToString } from "react-dom/server";
import App, { PAGES, titleOf } from "./App";

/** Used once, at build time, to write every page as ready-made HTML. */
export const pages = () => Object.keys(PAGES).map(path => ({ path, title: titleOf(path), about: PAGES[path][1], html: renderToString(<App path={path} />) }));
