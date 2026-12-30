// Builds the Ovel site into site/dist. Needs Node and Blood, no packages.
//
//   node site/build.mjs
//
// It builds the `web` package to WebAssembly, renders the first frame of
// every live scene in both tones as a picture for readers without
// scripts, sets the big numbers and the logo in Ovel's own 5x7 font, and
// writes each page from Markdown: home.md, components/*.md and the
// README.

import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync, copyFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { deflateSync } from "node:zlib";

const SITE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(SITE, "..");
const DIST = join(SITE, "dist");
const REPO = "https://github.com/og-response/Ovel";

// ---------------------------------------------------------------- wasm

function buildWasm(out) {
  const env = { ...process.env };
  const llvm = "C:\\Program Files\\LLVM\\bin";
  if (process.platform === "win32" && existsSync(llvm)) env.PATH = `${llvm};${env.PATH}`;
  try {
    execFileSync("blood", ["build", "web", "--release", "--target", "wasm32-unknown-unknown", "--emit", "cdylib", "-o", out], { cwd: ROOT, env, stdio: ["ignore", "pipe", "pipe"] });
  } catch (err) {
    const msg = `${err.stdout ?? ""}${err.stderr ?? ""}`.trim() || err.message;
    throw new Error(`blood could not build web/ to WebAssembly (it needs wasm-ld from LLVM):\n${msg}`);
  }
}

// The scenes of web/main.blood, by the names the pages use.
const SCENES = {
  settings: 0, feed: 1, groups: 2,
  button: 10, checkbox: 11, switch: 12, "radio-group": 13, slider: 14, "progress-bar": 15,
  tabs: 16, "text-input": 17, "text-area": 18, "virtual-list": 19, badge: 20, cards: 21,
};

async function loadOvel(path) {
  const { instance } = await WebAssembly.instantiate(readFileSync(path), {});
  const e = instance.exports;
  e.__wasm_call_ctors?.();
  return e;
}

// First frame of a scene, as RGBA bytes.
function firstFrame(e, kind, dark) {
  const id = e.ovel_scene(kind, dark ? 1 : 0);
  const size = e.ovel_size(id);
  const w = size >>> 16, h = size & 65535;
  const stats = e.blood_alloc(64 * 4, 16) >>> 0;
  const buf = e.blood_alloc(w * h * 4, 16) >>> 0;
  e.ovel_step(id, stats, 64);
  e.ovel_copy(id, buf, w * h * 4);
  const px = new Uint8Array(e.memory.buffer, buf, w * h * 4).slice();
  e.blood_free(buf, w * h * 4);
  e.blood_free(stats, 64 * 4);
  e.ovel_drop(id);
  return { w, h, px };
}

// ---------------------------------------------------------------- png

const CRC = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();

function crc32(bytes) {
  let x = -1;
  for (const v of bytes) x = CRC[(x ^ v) & 255] ^ (x >>> 8);
  return (x ^ -1) >>> 0;
}

function png(w, h, rgba) {
  const raw = Buffer.alloc((w * 4 + 1) * h);
  for (let y = 0; y < h; y++) Buffer.from(rgba.buffer, rgba.byteOffset + y * w * 4, w * 4).copy(raw, y * (w * 4 + 1) + 1);
  const chunk = (type, data) => {
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length);
    const body = Buffer.concat([Buffer.from(type), data]);
    const crc = Buffer.alloc(4);
    crc.writeUInt32BE(crc32(body));
    return Buffer.concat([len, body, crc]);
  };
  const head = Buffer.alloc(13);
  head.writeUInt32BE(w, 0);
  head.writeUInt32BE(h, 4);
  head[8] = 8;
  head[9] = 6;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", head), chunk("IDAT", deflateSync(raw, { level: 9 })), chunk("IEND", Buffer.alloc(0))]);
}

// ---------------------------------------------------------------- pixel type

// Text in Ovel's 5x7 font as an SVG of square dots, one per lit pixel.
function pixelSvg(e, text, { cls = "px", gap = 0.16 } = {}) {
  const chars = [...text];
  const width = chars.length * 6 - 1;
  let dots = "";
  chars.forEach((ch, i) => {
    const bits = BigInt.asUintN(64, BigInt(e.ovel_glyph(ch.codePointAt(0))));
    for (let row = 0; row < 7; row++) {
      for (let col = 0; col < 5; col++) {
        const shift = BigInt((6 - row) * 5 + (4 - col));
        if ((bits >> shift) & 1n) dots += `M${i * 6 + col + gap} ${row + gap}h${1 - 2 * gap}v${1 - 2 * gap}h${-(1 - 2 * gap)}z`;
      }
    }
  });
  return `<svg class="${cls}" viewBox="0 0 ${width} 7" aria-hidden="true" focusable="false"><path d="${dots}"/></svg>`;
}

// ---------------------------------------------------------------- markdown

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function inline(s) {
  const codes = [];
  s = s.replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(c) - 1}\u0000`);
  s = esc(s)
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, t, href) => `<a href="${href}">${t}</a>`);
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${esc(codes[+i])}</code>`);
}

function frontMatter(src) {
  const m = /^---\n([\s\S]*?)\n---\n?/.exec(src);
  if (!m) return { meta: {}, body: src };
  const meta = {};
  for (const line of m[1].split("\n")) {
    const at = line.indexOf(":");
    if (at > 0) meta[line.slice(0, at).trim()] = line.slice(at + 1).trim();
  }
  return { meta, body: src.slice(m[0].length) };
}

// Markdown to HTML: headings, paragraphs, lists, tables, fenced code, and
// a line `{{name}}` for a toy that `toys[name]` draws.
function markdown(src, toys = {}, { shift = 0 } = {}) {
  const lines = src.replace(/\r/g, "").split("\n");
  let out = "";
  let i = 0;
  const para = [];
  const flush = () => {
    if (para.length) out += `<p>${inline(para.join(" "))}</p>\n`;
    para.length = 0;
  };
  while (i < lines.length) {
    const line = lines[i];
    let m;
    if (!line.trim()) { flush(); i++; continue; }
    if ((m = /^\{\{(\w[\w-]*)\}\}$/.exec(line.trim()))) {
      flush();
      if (!toys[m[1]]) throw new Error(`no toy {{${m[1]}}}`);
      out += toys[m[1]]() + "\n";
      i++;
      continue;
    }
    if ((m = /^(#{1,6})\s+(.*)$/.exec(line))) {
      flush();
      const level = Math.min(6, m[1].length + shift);
      const id = m[2].toLowerCase().replace(/<[^>]+>|`/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
      out += `<h${level} id="${id}">${inline(m[2])}</h${level}>\n`;
      i++;
      continue;
    }
    if (line.startsWith("```")) {
      flush();
      const lang = line.slice(3).trim();
      const body = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) body.push(lines[i++]);
      i++;
      out += `<pre class="code" data-lang="${esc(lang)}"><code>${highlight(body.join("\n"), lang)}</code></pre>\n`;
      continue;
    }
    if (line.startsWith("|")) {
      flush();
      const rows = [];
      while (i < lines.length && lines[i].startsWith("|")) rows.push(lines[i++]);
      const cells = (r) => r.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      const align = cells(rows[1]).map((c) => (c.endsWith(":") ? "num" : ""));
      let t = `<div class="table"><table><thead><tr>${cells(rows[0]).map((c, k) => `<th class="${align[k]}">${inline(c)}</th>`).join("")}</tr></thead><tbody>`;
      for (const r of rows.slice(2)) t += `<tr>${cells(r).map((c, k) => `<td class="${align[k]}">${inline(c)}</td>`).join("")}</tr>`;
      out += t + "</tbody></table></div>\n";
      continue;
    }
    if (/^(\s*)[-*]\s+/.test(line) || /^\d+\.\s+/.test(line)) {
      flush();
      const ordered = /^\d+\./.test(line);
      const items = [];
      while (i < lines.length && (/^[-*]\s+/.test(lines[i]) || /^\d+\.\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
        if (/^\s{2,}\S/.test(lines[i])) items[items.length - 1] += " " + lines[i].trim();
        else items.push(lines[i].replace(/^([-*]|\d+\.)\s+/, ""));
        i++;
      }
      const tag = ordered ? "ol" : "ul";
      out += `<${tag}>${items.map((it) => `<li>${inline(it)}</li>`).join("")}</${tag}>\n`;
      continue;
    }
    para.push(line.trim());
    i++;
  }
  flush();
  return out;
}

// Enough colour for Blood and shell samples: comments, strings, numbers,
// keywords.
function highlight(code, lang) {
  if (lang !== "blood") return esc(code);
  const KW = new Set(["let", "fn", "pub", "if", "else", "for", "in", "while", "return", "match", "struct", "test", "assert", "mut", "move", "true", "false", "const"]);
  let out = "";
  const re = /(\/\/[^\n]*)|("(?:[^"\\]|\\.)*")|(\b\d[\w.]*\b)|([A-Za-z_][\w]*)|([\s\S])/g;
  let m;
  while ((m = re.exec(code))) {
    if (m[1]) out += `<span class="c">${esc(m[1])}</span>`;
    else if (m[2]) out += `<span class="s">${esc(m[2])}</span>`;
    else if (m[3]) out += `<span class="n">${esc(m[3])}</span>`;
    else if (m[4]) out += KW.has(m[4]) ? `<span class="k">${m[4]}</span>` : esc(m[4]);
    else out += esc(m[5]);
  }
  return out;
}

// ---------------------------------------------------------------- facts

// The samples between `// sample: NAME` and `// end` in web/main.blood:
// the code that builds each live component, shown beside it.
function samples() {
  const src = readFileSync(join(ROOT, "web", "main.blood"), "utf8");
  const found = {};
  const re = /^(\s*)\/\/ sample: ([\w-]+)\n([\s\S]*?)^\s*\/\/ end$/gm;
  let m;
  while ((m = re.exec(src))) {
    const indent = m[1].length;
    found[m[2]] = m[3].replace(/\n$/, "").split("\n").map((l) => l.slice(indent)).join("\n");
  }
  return found;
}

// A section of the README, from its `## heading` to the next one.
function readmeSection(readme, heading) {
  const at = readme.indexOf(`\n## ${heading}`);
  if (at < 0) throw new Error(`README has no section "${heading}"`);
  const rest = readme.slice(at + 1);
  const next = rest.indexOf("\n## ", 4);
  return next < 0 ? rest : rest.slice(0, next + 1);
}

// The median table of the pkg/ui comparison, as numbers.
function raceRows(readme) {
  const sec = readmeSection(readme, "Ovel vs real `pkg/ui` (`compare/`)");
  const rows = sec.split("\n").filter((l) => /^\| (color|text|grow|append|scroll) /.test(l));
  const num = (c) => parseFloat(c.replace(/\*|,/g, "").replace(/\(.*$/, ""));
  return rows.map((l) => {
    const c = l.split("|").slice(1, -1).map((x) => x.trim());
    return { kind: c[0], ovelAll: num(c[1]), uiAll: num(c[2]), ovelWin: num(c[3]), uiWin: num(c[4]) };
  });
}

function memory(readme) {
  const sec = readmeSection(readme, "Ovel vs real `pkg/ui` (`compare/`)");
  const line = sec.split("\n").find((l) => /^\| \*\*\d/.test(l));
  const c = line.split("|").slice(1, -1).map((x) => x.replace(/\*|,|KB/g, "").trim());
  return { ovelAll: +c[0], uiAll: +parseFloat(c[1]), ovelWin: +c[2], uiWin: +parseFloat(c[3]) };
}

// ---------------------------------------------------------------- page

const NAV = [
  ["components.html", "Components"],
  ["compare.html", "Compare"],
  ["guide.html", "Guide"],
];

function page({ file, title, about, body, live = false, logo }) {
  const nav = NAV.map(([href, name]) => `<a href="${href}"${href === file ? ' aria-current="page"' : ""}>${name}</a>`).join("");
  const full = file === "index.html" ? `Ovel — ${title}` : `${title} — Ovel`;
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(full)}</title>
<meta name="description" content="${esc(about)}">
<meta name="color-scheme" content="dark light">
<link rel="icon" href="icon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Inter:wght@300..700&family=JetBrains+Mono:wght@400;500&display=swap">
<link rel="stylesheet" href="style.css">
<script>document.documentElement.dataset.tone=localStorage.getItem("tone")||(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark")</script>
</head>
<body>
<a class="skip" href="#main">Skip to the content</a>
<header class="top">
  <a class="brand" href="index.html" aria-label="Ovel, home">${logo}</a>
  <nav aria-label="Pages">${nav}<a href="${REPO}">GitHub</a></nav>
  <button class="tone" type="button" aria-label="Switch between light and dark"><span></span></button>
</header>
<main id="main">
${body}
</main>
<footer class="foot">
  <div class="foot-in">
    <p>Every pixel inside a frame on this site was drawn by Ovel’s software rasterizer, in your browser, from <a href="${REPO}/tree/main/web">web/main.blood</a>.</p>
    <p class="foot-links"><a href="${REPO}">Source</a><a href="guide.html">Guide</a><a href="compare.html">Compare</a><a href="llms.txt">llms.txt</a></p>
  </div>
</footer>
<script src="site.js" defer></script>
${live ? '<script src="live.js" defer></script>' : ""}
</body>
</html>
`;
}

// A live scene with its still for readers without scripts.
function liveFigure(name, { label, still = true, readout = true, controls = "", max = 3 } = {}) {
  const f = FRAMES[name];
  const scene = SCENES[name];
  return `<figure class="live" data-scene="${scene}" data-name="${name}" data-w="${f.w}" data-h="${f.h}" data-max="${max}">
  <div class="live-frame">
    <div class="live-stage" style="--w:${f.w};--h:${f.h}">
      ${still ? `<img class="still" src="frames/${name}-dark.png" data-dark="frames/${name}-dark.png" data-light="frames/${name}-light.png" width="${f.w}" height="${f.h}" alt="${esc(label)}">` : ""}
      <canvas class="screen" width="${f.w}" height="${f.h}" tabindex="0" role="application" aria-label="${esc(label)}, live. Use the pointer, Tab and the arrow keys."></canvas>
      <canvas class="marks" aria-hidden="true"></canvas>
    </div>
  </div>
  ${controls}
  ${readout ? `<figcaption class="readout" aria-live="off"><span class="what" data-r="what">First frame</span><span><b data-r="written">–</b> instances written</span><span><b data-r="px">–</b> px repainted</span><span><b data-r="ms">–</b> ms</span></figcaption>` : ""}
</figure>`;
}

let FRAMES = {};

// ---------------------------------------------------------------- build

async function main() {
  // Empty the folder rather than delete it: a server may be serving it.
  mkdirSync(DIST, { recursive: true });
  for (const f of readdirSync(DIST)) rmSync(join(DIST, f), { recursive: true, force: true });
  mkdirSync(join(DIST, "frames"), { recursive: true });

  const wasm = join(DIST, "ovel.wasm");
  buildWasm(wasm);
  const e = await loadOvel(wasm);
  const wasmKb = Math.round(statSync(wasm).size / 1024);

  for (const [name, kind] of Object.entries(SCENES)) {
    for (const dark of [true, false]) {
      const { w, h, px } = firstFrame(e, kind, dark);
      FRAMES[name] = { w, h };
      writeFileSync(join(DIST, "frames", `${name}-${dark ? "dark" : "light"}.png`), png(w, h, px));
    }
  }

  const readme = readFileSync(join(ROOT, "README.md"), "utf8");
  const logo = `${pixelSvg(e, "ovel", { cls: "logo" })}<span class="sr">Ovel</span>`;
  const race = raceRows(readme);
  const mem = memory(readme);
  const code = samples();
  const tests = /\*\*(\d+)\/(\d+) passed\*\*/.exec(readme);

  const big = (text, label) => `<span class="big" role="img" aria-label="${esc(label ?? text)}">${pixelSvg(e, text, { cls: "big-svg" })}</span>`;

  const toys = {
    hero: () => liveFigure("settings", { label: "A settings panel drawn by Ovel" }),
    numbers: () => {
      const color = race.find((r) => r.kind === "color");
      const facts = [
        [`${color.ovelAll}`, "µs", `to recolor one of 1,000 rows, where pkg/ui takes ${Math.round(color.uiAll)} µs`],
        ["44", "B", "for each node in the tree, text not counted"],
        ["0", "", "allocations in a warm frame, typing and undo included"],
        [`${mem.ovelWin}`, "KB", `for the first frame of a windowed feed, where pkg/ui takes ${mem.uiWin.toLocaleString("en")} KB`],
      ];
      return `<ul class="facts">${facts.map(([n, unit, text]) => `<li>${big(n, `${n} ${unit}`)}<span class="unit">${unit}</span><p>${esc(text)}</p></li>`).join("")}</ul>`;
    },
    feed: () => liveFigure("feed", {
      label: "A feed of 1,000 rows drawn by Ovel",
      controls: `<div class="live-tools"><button type="button" class="btn" data-act="stream">Stream a reply</button><span class="hint">or scroll the feed</span></div>`,
    }),
    groups: () => liveFigure("groups", {
      label: "Two cards faded by Ovel, child by child and as a group",
      controls: `<div class="live-tools"><label class="range"><span>Opacity</span><input type="range" min="0" max="100" value="60" data-act="opacity"><output>60%</output></label></div>`,
    }),
    race: () => raceHtml(race),
    memory: () => memoryHtml(mem, wasmKb),
    quilt: () => {
      const pick = ["checkbox", "switch", "slider", "tabs", "text-input", "radio-group"];
      return `<div class="quilt">${pick.map((n) => `<a class="patch" href="components.html#${n}">${liveFigure(n, { label: `${n} drawn by Ovel`, readout: false, max: 2 })}<span class="patch-name">${n.replace(/-/g, " ")}</span></a>`).join("")}</div>`;
    },
  };

  // Home
  const home = frontMatter(readFileSync(join(SITE, "home.md"), "utf8"));
  const parts = home.body.split(/^## /m).filter((p) => p.trim());
  let sections = "";
  parts.forEach((part, k) => {
    const nl = part.indexOf("\n");
    const heading = part.slice(0, nl).trim();
    const rest = part.slice(nl + 1);
    const toyMatch = /^\{\{(\w[\w-]*)\}\}$/m.exec(rest);
    const toy = toyMatch ? toyMatch[1] : "";
    const words = markdown(rest.replace(/^\{\{(\w[\w-]*)\}\}$/m, ""), toys);
    const toyHtml = toy ? toys[toy]() : "";
    const wide = ["race", "quilt", "numbers"].includes(toy) || !toy;
    const side = k % 2 ? "flip" : "";
    sections += `<section class="part of-${toy || "words"} ${wide ? "wide" : "bolt"} ${side}">
  <div class="part-in">
    <div class="words"><h2>${inline(heading)}</h2>${words}</div>
    ${toyHtml ? `<div class="toy">${toyHtml}</div>` : ""}
  </div>
</section>\n`;
  });
  const hero = `<section class="hero">
  <div class="hero-in">
    <p class="kicker">${esc(home.meta.kicker ?? "")}</p>
    <h1>${inline(home.meta.title)}</h1>
    <p class="lede">${inline(home.meta.about)}</p>
    <p class="cta"><a class="btn" href="guide.html">Read the guide</a><a class="btn ghost" href="${REPO}">Source on GitHub</a></p>
    <div class="hero-toy">${toys.hero()}<p class="hero-note">${inline(home.meta.note ?? "")}</p></div>
  </div>
</section>`;
  writeFileSync(join(DIST, "index.html"), page({ file: "index.html", title: home.meta.title.replace(/\*/g, ""), about: home.meta.about, body: hero + sections, live: true, logo }));

  // Components
  const compDir = join(SITE, "components");
  const comps = readdirSync(compDir).filter((f) => f.endsWith(".md")).map((f) => {
    const name = f.replace(/\.md$/, "");
    const { meta, body } = frontMatter(readFileSync(join(compDir, f), "utf8"));
    if (!(name in SCENES)) throw new Error(`components/${f}: no scene ${name} in web/main.blood`);
    if (!code[name]) throw new Error(`components/${f}: no "// sample: ${name}" in web/main.blood`);
    return { name, meta, body, order: +(meta.order ?? 99) };
  }).sort((a, b) => a.order - b.order);
  const toc = comps.map((c) => `<a href="#${c.name}">${esc(c.meta.title)}</a>`).join("");
  const compBody = `<section class="page-head"><div class="part-in"><h1>Components</h1><p class="lede">Each control below is Ovel itself, built to WebAssembly. The code beside it is the code that builds it, taken from <a href="${REPO}/blob/main/web/main.blood">web/main.blood</a>.</p><nav class="toc" aria-label="Components">${toc}</nav></div></section>
${comps.map((c) => `<section class="comp" id="${c.name}"><div class="part-in">
  <div class="comp-words"><h2>${esc(c.meta.title)}</h2>${markdown(c.body)}</div>
  <div class="comp-live">${liveFigure(c.name, { label: `${c.meta.title} drawn by Ovel` })}</div>
  <pre class="code comp-code" data-lang="blood"><code>${highlight(code[c.name], "blood")}</code></pre>
</div></section>`).join("\n")}`;
  writeFileSync(join(DIST, "components.html"), page({ file: "components.html", title: "Components", about: "Every Ovel control, live in the page, with the code that builds it.", body: compBody, live: true, logo }));

  // Compare
  const cmp = readmeSection(readme, "Ovel vs real `pkg/ui` (`compare/`)") + "\n" + readmeSection(readme, "Ovel vs a model of full rebuild");
  const cmpBody = `<section class="page-head"><div class="part-in"><h1>Compare</h1><p class="lede">How Ovel measures against Blood’s own <code>pkg/ui</code> on one scene, and against a model of a framework that rebuilds every frame. The numbers come from the README, which says how to run each benchmark.</p></div></section>
<section class="prose"><div class="part-in">${raceHtml(race)}${markdown(cmp, {}, { shift: 0 })}</div></section>`;
  writeFileSync(join(DIST, "compare.html"), page({ file: "compare.html", title: "Compare", about: "Ovel next to Blood's pkg/ui and a full-rebuild model, with the conditions of each number.", body: cmpBody, logo }));

  // Guide: the README without its comparison sections.
  let guide = readme.replace(/^# Ovel\n/, "");
  for (const h of ["Ovel vs real `pkg/ui` (`compare/`)", "Ovel vs a model of full rebuild"]) guide = guide.replace(readmeSection(readme, h), "");
  const guideBody = `<section class="page-head"><div class="part-in"><h1>Guide</h1><p class="lede">What each part of Ovel does, and how to build and test it. This page is the README of the repository.</p></div></section>
<section class="prose"><div class="part-in">${markdown(guide)}</div></section>`;
  writeFileSync(join(DIST, "guide.html"), page({ file: "guide.html", title: "Guide", about: "What each part of Ovel does, and how to build and test it.", body: guideBody, logo }));

  // 404
  writeFileSync(join(DIST, "404.html"), page({ file: "404.html", title: "Not here", about: "This page does not exist.", body: `<section class="page-head lost"><div class="part-in">${big("404")}<h1>Nothing changed here</h1><p class="lede">So Ovel repainted nothing. <a href="index.html">Go to the first page</a>.</p></div></section>`, logo }));

  // For programs
  const llms = `# Ovel\n\n> ${home.meta.about.replace(/\*/g, "")}\n\n- [Guide](guide.html): what each part does, how to build and test\n- [Components](components.html): every control with the code that builds it\n- [Compare](compare.html): Ovel next to pkg/ui, with the conditions of each number\n- [Source](${REPO})\n\n${readme}`;
  writeFileSync(join(DIST, "llms.txt"), llms);

  for (const f of ["style.css", "site.js", "live.js", "icon.svg"]) copyFileSync(join(SITE, f), join(DIST, f));

  const pages = readdirSync(DIST).filter((f) => f.endsWith(".html")).length;
  console.log(`${pages} pages, ${wasmKb} KB of WebAssembly, ${tests ? `${tests[1]}/${tests[2]} tests in the README` : "no test count"} -> ${DIST}`);
}

function raceHtml(race) {
  const max = Math.max(...race.flatMap((r) => [r.uiAll, r.uiWin]));
  const min = 0.1;
  const pos = (v) => (Math.log10(Math.max(v, min)) - Math.log10(min)) / (Math.log10(max) - Math.log10(min));
  const NAMES = { color: "Change a row’s color", text: "Change a row’s text", grow: "Grow a streamed text", append: "Add a row", scroll: "Scroll 2 px" };
  const fmt = (v) => (v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString("en"));
  const bar = (who, v, cls) => `<div class="bar ${cls}" style="--to:${pos(v).toFixed(4)}"><span class="who">${who}</span><span class="val">${fmt(v)} µs</span></div>`;
  const set = (key) => race.map((r) => {
    const o = key === "win" ? r.ovelWin : r.ovelAll;
    const u = key === "win" ? r.uiWin : r.uiAll;
    return `<div class="race-row"><div class="race-kind">${NAMES[r.kind]}<span>${Math.round(u / o).toLocaleString("en")}× less time</span></div><div class="race-bars">${bar("Ovel", o, "ovel")}${bar("pkg/ui", u, "ui")}</div></div>`;
  }).join("");
  return `<div class="race" data-race>
  <div class="race-head" role="tablist" aria-label="Which feed">
    <button type="button" role="tab" aria-selected="true" data-set="win">Visible rows only</button>
    <button type="button" role="tab" aria-selected="false" data-set="all">All 1,000 rows as nodes</button>
  </div>
  <div class="race-set" data-set-body="win">${set("win")}</div>
  <div class="race-set" data-set-body="all" hidden>${set("all")}</div>
  <p class="race-note">Median µs per frame on one Windows PC, release build, 200 frames after a warm-up. The scale is logarithmic: each step to the right is ten times longer. Both sides stop at GPU-ready instance buffers; pkg/ui also builds an accessibility tree and hit regions in its frame.</p>
</div>`;
}

function memoryHtml(mem, wasmKb) {
  const max = mem.uiAll;
  const row = (who, kb, cls) => `<div class="mem-row ${cls}"><span class="who">${who}</span><div class="mem-track"><div class="mem-fill" style="--to:${Math.max(kb / max, 0.004).toFixed(4)}"></div></div><span class="val">${kb.toLocaleString("en")} KB</span></div>`;
  return `<div class="mem">
  ${row("Ovel, visible rows", mem.ovelWin, "ovel")}
  ${row("Ovel, all rows", mem.ovelAll, "ovel")}
  ${row("pkg/ui, visible rows", mem.uiWin, "ui")}
  ${row("pkg/ui, all rows", mem.uiAll, "ui")}
  <p class="mem-note">Heap bytes from making the window state to the end of the first frame, freed or not. The bars share one linear scale. The Ovel on this page, all its scenes included, is ${wasmKb} KB of WebAssembly.</p>
</div>`;
}

main().catch((err) => {
  console.error(err.message);
  process.exit(1);
});
