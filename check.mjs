// Opens every page of site/dist in Chrome at three widths and both tones,
// and lists what looks wrong: console errors, a page wider than the window,
// a live scene that did not start, and a press that repainted nothing.
//
//   node site/check.mjs [PAGE.html ...] [--shots DIR]
//
// Needs Node 22 or newer (for WebSocket) and Chrome or Edge. It serves
// site/dist itself on a free port.

import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, extname, join } from "node:path";
import { fileURLToPath } from "node:url";

const DIST = join(dirname(fileURLToPath(import.meta.url)), "dist");
const WIDTHS = [390, 1180, 1440];
const TONES = ["dark", "light"];
const TYPES = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".wasm": "application/wasm", ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain" };

const args = process.argv.slice(2);
const shotsAt = args.indexOf("--shots");
const shots = shotsAt >= 0 ? args[shotsAt + 1] : "";
const pages = args.filter((a, i) => a.endsWith(".html") && i !== shotsAt + 1);
const list = pages.length ? pages : readdirSync(DIST).filter((f) => f.endsWith(".html"));
if (shots) mkdirSync(shots, { recursive: true });

function chromePath() {
  const found = [
    process.env.CHROME,
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
  ].find((p) => p && existsSync(p));
  if (!found) throw new Error("no Chrome or Edge found; set CHROME");
  return found;
}

function serve() {
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/+/, "") || "index.html";
    const file = join(DIST, path);
    if (!file.startsWith(DIST) || !existsSync(file)) {
      res.writeHead(404);
      res.end();
      return;
    }
    res.writeHead(200, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" });
    res.end(readFileSync(file));
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server)));
}

// A minimal client of the DevTools protocol over one page target.
class Tab {
  static async open(port) {
    let target;
    for (let i = 0; i < 50 && !target; i++) {
      try {
        const res = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" });
        target = await res.json();
      } catch {
        await new Promise((r) => setTimeout(r, 100));
      }
    }
    const tab = new Tab();
    tab.ws = new WebSocket(target.webSocketDebuggerUrl);
    tab.next = 1;
    tab.waiting = new Map();
    tab.events = [];
    tab.ws.onmessage = (m) => {
      const msg = JSON.parse(m.data);
      if (msg.id && tab.waiting.has(msg.id)) {
        const { ok, fail } = tab.waiting.get(msg.id);
        tab.waiting.delete(msg.id);
        msg.error ? fail(new Error(msg.error.message)) : ok(msg.result);
      } else if (msg.method) tab.events.push(msg);
    };
    await new Promise((r) => (tab.ws.onopen = r));
    return tab;
  }
  send(method, params = {}) {
    const id = this.next++;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((ok, fail) => this.waiting.set(id, { ok, fail }));
  }
  async eval(expr) {
    const r = await this.send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.text);
    return r.result.value;
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}`;
  const profile = mkdtempSync(join(tmpdir(), "ovel-check-"));
  const port = 9300 + Math.floor(Math.random() * 500);
  const chrome = spawn(chromePath(), ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--hide-scrollbars", "--no-first-run", "about:blank"], { stdio: "ignore" });
  const problems = [];
  try {
    const tab = await Tab.open(port);
    await tab.send("Page.enable");
    await tab.send("Runtime.enable");
    await tab.send("Log.enable");
    for (const file of list) {
      for (const tone of TONES) {
        for (const width of WIDTHS) {
          const where = `${file} ${width}px ${tone}`;
          tab.events.length = 0;
          await tab.send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
          await tab.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: tone }] });
          await tab.send("Page.navigate", { url: `${base}/${file}` });
          await sleep(300);
          await tab.eval(`localStorage.removeItem("tone"); document.documentElement.dataset.tone = ${JSON.stringify(tone)}; document.dispatchEvent(new Event("tone")); 1`);
          // Bring every live scene near the view so each one starts.
          await tab.eval(`(async () => { for (let y = 0; y < document.body.scrollHeight; y += 700) { scrollTo(0, y); await new Promise(r => setTimeout(r, 60)); } scrollTo(0, 0); return 1 })()`);
          await sleep(400);
          for (const ev of tab.events) {
            if (ev.method === "Runtime.exceptionThrown") problems.push(`${where}: ${ev.params.exceptionDetails.exception?.description ?? ev.params.exceptionDetails.text}`);
            if (ev.method === "Log.entryAdded" && ev.params.entry.level === "error") problems.push(`${where}: ${ev.params.entry.text}`);
            if (ev.method === "Runtime.consoleAPICalled" && ev.params.type === "error") problems.push(`${where}: console.error ${JSON.stringify(ev.params.args.map((a) => a.value))}`);
          }
          const report = await tab.eval(`(() => {
            const out = { wide: document.documentElement.scrollWidth - innerWidth, off: [], small: [] };
            for (const f of document.querySelectorAll("figure.live")) if (!f.classList.contains("on")) out.off.push(f.dataset.name);
            for (const el of document.querySelectorAll("a, button, input")) {
              const r = el.getBoundingClientRect();
              if (r.width && r.height && (r.height < 24 || r.width < 24) && !el.closest(".foot, .prose, .words, .comp-words, .lede, .hero-note, .race-note, .mem-note")) out.small.push((el.textContent || el.getAttribute("aria-label") || el.tagName).trim().slice(0, 30));
            }
            return out;
          })()`);
          if (report.wide > 0) problems.push(`${where}: page is ${report.wide}px wider than the window`);
          if (report.off.length) problems.push(`${where}: live scenes did not start: ${report.off.join(", ")}`);
          if (report.small.length) problems.push(`${where}: small things to tap: ${[...new Set(report.small)].join(" | ")}`);
          if (shots) {
            const { data } = await tab.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
            writeFileSync(join(shots, `${file.replace(".html", "")}-${width}-${tone}.png`), Buffer.from(data, "base64"));
          }
        }
      }
      // A press on the first checkbox of the page repaints its box.
      const press = await tab.eval(`(async () => {
        const f = [...document.querySelectorAll("figure.live")].find(f => f.dataset.name === "settings" || f.dataset.name === "checkbox");
        if (!f) return null;
        f.scrollIntoView({ block: "center" });
        await new Promise(r => setTimeout(r, 300));
        const c = f.querySelector(".screen"), r = c.getBoundingClientRect(), k = r.width / +f.dataset.w;
        const y = f.dataset.name === "settings" ? 32 : 12;
        return { x: r.left + 14 * k, y: r.top + y * k, f: f.dataset.name };
      })()`);
      if (press) {
        for (const type of ["mousePressed", "mouseReleased"]) await tab.send("Input.dispatchMouseEvent", { type, x: press.x, y: press.y, button: "left", clickCount: 1 });
        await sleep(200);
        const after = await tab.eval(`(() => { const f = [...document.querySelectorAll("figure.live")].find(f => f.dataset.name === ${JSON.stringify(press.f)}); const g = (k) => f.querySelector('[data-r="' + k + '"]')?.textContent; return { what: g("what"), written: g("written"), px: g("px") }; })()`);
        if (after.what !== "Last change" || after.written === "0") problems.push(`${file}: a press on the ${press.f} checkbox repainted nothing (${JSON.stringify(after)})`);
        else console.log(`${file}: a press on the ${press.f} checkbox wrote ${after.written} instances and repainted ${after.px} px`);
      }
    }
    tab.ws.close();
  } finally {
    chrome.kill();
    server.close();
    await sleep(300);
    rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  }
  if (problems.length) {
    console.log(problems.map((p) => `- ${p}`).join("\n"));
    process.exitCode = 1;
  } else {
    console.log(`${list.length} pages, ${WIDTHS.length} widths, both tones: nothing wrong found`);
  }
}

main().catch((err) => {
  console.error(err.message);
  process.exit(1);
});
