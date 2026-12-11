// Nimmt echte Screenshots der Live-Website fuer die Story-Clips auf.
// Kein Puppeteer, kein bezahltes Tool: Chrome headless + DevTools Protocol
// ueber den in Node eingebauten WebSocket-Client.
//
//   node scripts/campaign/capture-demo.mjs --all
//   node scripts/campaign/capture-demo.mjs --lang de --query "Torstraße 1, Berlin"
//
// Ergebnis je Sprache in scripts/assets/demo/<lang>/ (1080x1920):
//   home.png     Startseite, Karte + Suche
//   search.png   echte Strassentreffer in der Suchliste
//   street.png   Karte nach Auswahl, Panel eingeklappt
//   pixel.png    Strasse in z17 (Nahaufnahme)
//   form.png     Checkout-Dialog oben
//   cta.png      echter Kauf-Button ("Weiter zu Stripe · 1,00 €")
//   share.png    /p/216300736 (echter eigener Kauf, "My Home")
import fs from "fs";
import path from "path";
import os from "os";
import { spawn } from "child_process";

const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..", "..");
const arg = (n, d) => {
  const i = process.argv.indexOf(n);
  return i > -1 ? process.argv[i + 1] : d;
};
const OUT = path.resolve(arg("--out", path.join(ROOT, "scripts/assets/demo")));
const BASE = arg("--base", "https://pixelmaps.org");
const W = 540, H = 960, DPR = 2;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const cfgFile = path.join(ROOT, "scripts/campaign/demo-queries.json");
const all = JSON.parse(fs.readFileSync(cfgFile, "utf8"));
const jobs = process.argv.includes("--all")
  ? all
  : [{ lang: arg("--lang", "de"), query: arg("--query", "Torstraße 1, Berlin") }];

fs.mkdirSync(OUT, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "pm-chrome-"));

const chrome = spawn(CHROME, [
  "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
  "--no-default-browser-check", "--disable-extensions",
  "--remote-debugging-port=0", `--user-data-dir=${profile}`,
  `--window-size=${W},${H}`, "about:blank",
], { stdio: "ignore" });

async function readPort() {
  const f = path.join(profile, "DevToolsActivePort");
  for (let i = 0; i < 150; i++) {
    if (fs.existsSync(f)) {
      const first = fs.readFileSync(f, "utf8").trim().split("\n")[0];
      if (first) return Number(first);
    }
    await sleep(100);
  }
  throw new Error("DevTools port not found");
}

class CDP {
  constructor(ws) {
    this.ws = ws; this.id = 0; this.pending = new Map(); this.events = new Map();
    ws.addEventListener("message", (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
      } else if (msg.method) {
        for (const fn of this.events.get(msg.method) || []) fn(msg.params);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  once(method, timeout = 30000) {
    return new Promise((resolve, reject) => {
      const fn = (p) => {
        clearTimeout(t);
        this.events.set(method, (this.events.get(method) || []).filter((x) => x !== fn));
        resolve(p);
      };
      const t = setTimeout(() => reject(new Error("timeout " + method)), timeout);
      this.events.set(method, [...(this.events.get(method) || []), fn]);
    });
  }
}

async function ev(cdp, expression) {
  const r = await cdp.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.text || "js error");
  return r.result?.value;
}

async function shot(cdp, file) {
  const { data } = await cdp.send("Page.captureScreenshot", { format: "png", fromSurface: true });
  fs.writeFileSync(file, Buffer.from(data, "base64"));
}

async function shotClip(cdp, file, rect) {
  const { data } = await cdp.send("Page.captureScreenshot", {
    format: "png", fromSurface: true,
    clip: { x: rect.x, y: rect.y, width: rect.width, height: rect.height, scale: DPR },
  });
  fs.writeFileSync(file, Buffer.from(data, "base64"));
}

async function capture(cdp, lang, query) {
  const dir = path.join(OUT, lang);
  fs.mkdirSync(dir, { recursive: true });
  const f = (n) => path.join(dir, n + ".png");
  console.log("== " + lang + " ==");

  await cdp.send("Page.navigate", { url: BASE + "/" });
  await cdp.once("Page.loadEventFired");
  await sleep(1500);
  await ev(cdp, `localStorage.setItem('pixelmaps-consent','necessary');
    localStorage.setItem('pixelmaps-language','${lang}'); 1`);
  await cdp.send("Page.reload");
  await cdp.once("Page.loadEventFired");
  await sleep(3800);
  await ev(cdp, "window.scrollTo(0,0); 1");
  await shot(cdp, f("home"));

  const listed = await ev(cdp, `(async () => {
    const inp = document.getElementById('address-search');
    inp.focus(); inp.value = ${JSON.stringify(query)};
    inp.dispatchEvent(new Event('input', {bubbles:true}));
    await doSearch(new Event('submit'));
    await new Promise(r => setTimeout(r, 1600));
    const box = document.getElementById('search-results');
    return { open: !box.classList.contains('hidden'), n: box.querySelectorAll('button').length };
  })()`);
  console.log("  search:", JSON.stringify(listed));
  await sleep(300);
  await shot(cdp, f("search"));

  const picked = await ev(cdp, `(async () => {
    const b = document.querySelector('#search-results button');
    if (!b) return 'no-result';
    b.click();
    await new Promise(r => setTimeout(r, 4200));
    const m = document.getElementById('checkout-modal');
    m.classList.add('hidden'); m.style.display = 'none';
    document.getElementById('side-panel').classList.add('minimized');
    await new Promise(r => setTimeout(r, 600));
    return lastSearch ? { lat: lastSearch.lat, lon: lastSearch.lon } : null;
  })()`);
  console.log("  picked:", JSON.stringify(picked));
  await shot(cdp, f("street"));

  await ev(cdp, `(async () => {
    if (!lastSearch) return 0;
    map.setView([lastSearch.lat, lastSearch.lon], 17, { animate: false });
    await new Promise(r => setTimeout(r, 2400));
    return 1;
  })()`);
  await shot(cdp, f("pixel"));

  await ev(cdp, `(async () => {
    const m = document.getElementById('checkout-modal');
    m.classList.remove('hidden'); m.style.display = 'flex';
    const sc = m.firstElementChild;
    if (sc) sc.scrollTop = 0;
    await new Promise(r => setTimeout(r, 900));
    return 1;
  })()`);
  await shot(cdp, f("form"));
  await ev(cdp, `(async () => {
    const b = document.getElementById('submit-btn');
    if (!b) return 0;
    b.scrollIntoView({ block: 'center' });
    await new Promise(r => setTimeout(r, 900));
    return 1;
  })()`);
  const rect = await ev(cdp, `(() => {
    const b = document.getElementById('submit-btn');
    if (!b) return null;
    const r = b.getBoundingClientRect();
    return { x: r.x - 8, y: r.y - 8, width: r.width + 16, height: r.height + 16 };
  })()`);
  if (rect) await shotClip(cdp, f("cta"), rect);
  console.log("  cta rect:", JSON.stringify(rect));

  await cdp.send("Page.navigate", { url: BASE + "/p/216300736" });
  await cdp.once("Page.loadEventFired");
  await sleep(4200);
  await shot(cdp, f("share"));

  fs.writeFileSync(path.join(dir, "meta.json"), JSON.stringify({
    lang, query, place: picked, capturedAt: new Date().toISOString(),
  }, null, 2));
}

async function main() {
  const port = await readPort();
  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const page = targets.find((t) => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => {
    ws.addEventListener("open", res, { once: true });
    ws.addEventListener("error", rej, { once: true });
  });
  const cdp = new CDP(ws);
  await cdp.send("Page.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Network.enable");
  await cdp.send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: DPR, mobile: true });
  await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });

  for (const job of jobs) {
    await cdp.send("Network.setExtraHTTPHeaders", {
      headers: { "Accept-Language": `${job.lang},en;q=0.6` },
    });
    try {
      await capture(cdp, job.lang, job.query);
    } catch (e) {
      console.error("FAILED", job.lang, e.message);
    }
  }

  ws.close();
  chrome.kill("SIGKILL");
  fs.rmSync(profile, { recursive: true, force: true });
}

main().catch((e) => {
  console.error("ERR", e.message);
  try { chrome.kill("SIGKILL"); } catch (_) {}
  process.exit(1);
});
