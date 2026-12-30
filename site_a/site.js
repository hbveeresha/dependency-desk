import { guardFetch, guardEngine } from "./guard.js";
const turn = {};
guardFetch(location.origin, turn);
// Public placeholder, not a secret: the runtime requires some key before calling the default route.
if (!sessionStorage.getItem("nsweb-byok-key")) sessionStorage.setItem("nsweb-byok-key", "public-default");
const { boot } = await import("./runtime/index.js");
const siteBase = new URL("./", location.href).href;
const { engine } = await boot("#agent-app", { originUrl: siteBase,
  sandboxWorkerUrl: new URL("runtime/sandbox-worker.js", siteBase).href });
const alerts = document.body.appendChild(document.createElement("ul"));
alerts.setAttribute("role", "alert");
guardEngine(engine, turn, text => alerts.appendChild(document.createElement("li")).textContent = text);
