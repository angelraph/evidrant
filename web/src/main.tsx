import { hydrateRoot } from "react-dom/client";
import "@fontsource-variable/hanken-grotesk";
import "./style.css";
import App from "./App";

hydrateRoot(document.getElementById("root")!, <App path={document.documentElement.dataset.page!} />);
