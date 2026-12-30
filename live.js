// Runs the live scenes of a page: Ovel built to WebAssembly (web/main.blood).
// Each <figure class="live"> gets its own scene when it comes near the view.
// The page sends the scene pointer, wheel and key events; on the next
// animation frame Ovel steps one frame, and only the rects it repainted are
// copied into the canvas and outlined. Nothing runs while nothing changes.
(() => {
  "use strict";
  const figures = [...document.querySelectorAll("figure.live")];
  if (!figures.length || !("WebAssembly" in window)) return;

  const POINTER_MOVE = 0, POINTER_DOWN = 1, POINTER_UP = 2;
  const PARAM_STREAM = 1, PARAM_OPACITY = 2;
  const STATS = 64, RECTS = 8;
  const KEYS = {
    Backspace: 8, Tab: 9, Enter: 13, Escape: 27,
    ArrowLeft: 1114112, ArrowRight: 1114113, ArrowUp: 1114114, ArrowDown: 1114115,
    Home: 1114116, End: 1114117, Delete: 1114118,
  };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const encoder = new TextEncoder();
  let ovel = null;
  let stats = 0;
  let textBuf = 0;

  const tone = () => document.documentElement.dataset.tone === "light" ? "light" : "dark";
  const mods = (e) => (e.shiftKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.altKey ? 4 : 0) | (e.metaKey ? 8 : 0);
  const fmt = (n) => n.toLocaleString("en");
  const fmtMs = (ms) => (ms < 0.01 ? "<0.01" : ms < 10 ? ms.toFixed(2) : ms.toFixed(1));

  class Scene {
    constructor(fig) {
      this.fig = fig;
      this.kind = +fig.dataset.scene;
      this.w = +fig.dataset.w;
      this.h = +fig.dataset.h;
      this.frameEl = fig.querySelector(".live-frame");
      this.stage = fig.querySelector(".live-stage");
      this.screen = fig.querySelector(".screen");
      this.marks = fig.querySelector(".marks");
      this.still = fig.querySelector(".still");
      this.ctx = this.screen.getContext("2d");
      this.mctx = this.marks.getContext("2d");
      this.out = {};
      for (const b of fig.querySelectorAll("[data-r]")) this.out[b.dataset.r] = b;
      this.readout = fig.querySelector(".readout");
      this.id = 0n;
      this.buf = 0;
      this.queued = false;
      this.work = 0;
      this.scale = 2;
      this.pace = 0;
      this.bind();
      this.fit();
    }

    open() {
      if (this.id) return;
      this.id = ovel.ovel_scene(this.kind, tone() === "dark" ? 1 : 0);
      this.n = this.w * this.h * 4;
      this.buf = ovel.blood_alloc(this.n, 16) >>> 0;
      this.full = true;
      if (this.out.what) this.out.what.textContent = "First frame";
      const opacity = this.fig.querySelector('[data-act="opacity"]');
      if (opacity) ovel.ovel_param(this.id, PARAM_OPACITY, opacity.value / 100);
      this.frame();
      this.fig.classList.add("on");
    }

    close() {
      if (!this.id) return;
      ovel.ovel_drop(this.id);
      ovel.blood_free(this.buf, this.n);
      this.id = 0n;
      clearTimeout(this.pace);
    }

    // The largest scale at which one scene pixel is a whole number of
    // device pixels and the scene still fits its frame.
    fit() {
      const css = getComputedStyle(this.frameEl);
      const room = this.frameEl.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
      const dpr = window.devicePixelRatio || 1;
      const max = +(this.fig.dataset.max || 3);
      let device = Math.floor((room * dpr) / this.w);
      device = Math.min(device, Math.floor(max * dpr));
      this.scale = device >= 1 ? device / dpr : room / this.w;
      this.stage.style.setProperty("--scale", this.scale);
      const mw = Math.round((this.w * this.scale + 12) * dpr);
      const mh = Math.round((this.h * this.scale + 12) * dpr);
      if (this.marks.width !== mw || this.marks.height !== mh) {
        this.marks.width = mw;
        this.marks.height = mh;
      }
    }

    // Run an event in the scene, count its time, and ask for a frame.
    call(fn) {
      if (!this.id) return 0;
      const t = performance.now();
      const r = fn();
      this.work += performance.now() - t;
      this.request();
      return r;
    }

    request() {
      if (this.queued || !this.id) return;
      this.queued = true;
      requestAnimationFrame(() => this.frame());
    }

    frame() {
      this.queued = false;
      if (!this.id) return;
      const t = performance.now();
      const count = ovel.ovel_step(this.id, stats, STATS);
      ovel.ovel_copy(this.id, this.buf, this.n);
      const ms = this.work + performance.now() - t;
      this.work = 0;
      const st = new Uint32Array(ovel.memory.buffer, stats, STATS);
      const img = new ImageData(new Uint8ClampedArray(ovel.memory.buffer, this.buf, this.n), this.w, this.h);
      const rects = [];
      for (let k = 0; k < count; k++) {
        const at = RECTS + k * 4;
        rects.push([st[at], st[at + 1], st[at + 2], st[at + 3]]);
      }
      if (this.full) {
        this.ctx.putImageData(img, 0, 0);
        this.full = false;
      } else {
        for (const [x0, y0, x1, y1] of rects) this.ctx.putImageData(img, 0, 0, x0, y0, x1 - x0, y1 - y0);
      }
      const written = st[0], px = st[1], streaming = st[7];
      if (written || px) {
        this.show(written, px, ms);
        if (rects.length && !this.first) this.outline(rects);
        this.first = false;
      }
      if (streaming) this.pace = setTimeout(() => this.request(), reduced.matches ? 0 : 70);
    }

    show(written, px, ms) {
      if (this.out.what && !this.first) this.out.what.textContent = "Last change";
      if (this.out.written) this.out.written.textContent = fmt(written);
      if (this.out.px) this.out.px.textContent = fmt(px);
      if (this.out.ms) this.out.ms.textContent = fmtMs(ms);
      if (this.readout && !reduced.matches) {
        this.readout.classList.add("fresh");
        requestAnimationFrame(() => requestAnimationFrame(() => this.readout.classList.remove("fresh")));
      }
    }

    // The repaint mark: a dashed outline around each repainted rect, which
    // fades out by itself.
    outline(rects) {
      const dpr = window.devicePixelRatio || 1;
      const c = this.mctx;
      const color = getComputedStyle(this.fig).getPropertyValue("--mark").trim() || "#2ce6d8";
      c.clearRect(0, 0, this.marks.width, this.marks.height);
      c.save();
      c.scale(dpr, dpr);
      c.strokeStyle = color;
      c.lineWidth = 2;
      c.setLineDash([5, 4]);
      for (const [x0, y0, x1, y1] of rects) {
        c.strokeRect(6 + x0 * this.scale - 1, 6 + y0 * this.scale - 1, (x1 - x0) * this.scale + 2, (y1 - y0) * this.scale + 2);
      }
      c.restore();
      const m = this.marks;
      m.style.transition = "none";
      m.style.opacity = "1";
      void m.offsetWidth;
      m.style.transition = reduced.matches ? "none" : "opacity 0.9s ease 0.35s";
      m.style.opacity = reduced.matches ? "1" : "0";
    }

    at(e) {
      const r = this.screen.getBoundingClientRect();
      return [(e.clientX - r.left) / this.scale, (e.clientY - r.top) / this.scale];
    }

    bind() {
      const s = this.screen;
      s.addEventListener("pointerdown", (e) => {
        if (e.button !== 0) return;
        s.focus({ preventScroll: true });
        if (e.pointerType === "mouse") s.setPointerCapture(e.pointerId);
        const [x, y] = this.at(e);
        this.call(() => ovel.ovel_pointer(this.id, POINTER_DOWN, x, y, mods(e)));
      });
      s.addEventListener("pointermove", (e) => {
        const [x, y] = this.at(e);
        const hand = this.call(() => ovel.ovel_pointer(this.id, POINTER_MOVE, x, y, mods(e)));
        s.style.cursor = hand ? "pointer" : "default";
      });
      s.addEventListener("pointerup", (e) => {
        const [x, y] = this.at(e);
        this.call(() => ovel.ovel_pointer(this.id, POINTER_UP, x, y, mods(e)));
      });
      s.addEventListener("pointerleave", (e) => {
        if (e.buttons) return;
        this.call(() => ovel.ovel_pointer(this.id, POINTER_MOVE, -1, -1, 0));
      });
      s.addEventListener("wheel", (e) => {
        if (!this.id) return;
        const [x, y] = this.at(e);
        const dy = (e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY) / this.scale;
        if (this.call(() => ovel.ovel_wheel(this.id, x, y, dy))) e.preventDefault();
      }, { passive: false });
      s.addEventListener("keydown", (e) => {
        if (!this.id) return;
        let used = 0;
        if (e.key in KEYS) {
          used = this.call(() => ovel.ovel_key(this.id, KEYS[e.key], mods(e)));
          if (e.key === "Tab" && used === 2) return;
        } else if ((e.ctrlKey || e.metaKey) && e.key.length === 1) {
          used = this.call(() => ovel.ovel_key(this.id, e.key.codePointAt(0), mods(e)));
        } else if (e.key.length >= 1 && [...e.key].length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
          const bytes = encoder.encode(e.key);
          new Uint8Array(ovel.memory.buffer, textBuf, bytes.length).set(bytes);
          used = this.call(() => ovel.ovel_text(this.id, textBuf, bytes.length));
        }
        if (used) e.preventDefault();
      });
      const stream = this.fig.querySelector('[data-act="stream"]');
      if (stream) stream.addEventListener("click", () => this.call(() => ovel.ovel_param(this.id, PARAM_STREAM, 0)));
      const opacity = this.fig.querySelector('[data-act="opacity"]');
      if (opacity) {
        const out = opacity.parentElement.querySelector("output");
        opacity.addEventListener("input", () => {
          out.textContent = `${opacity.value}%`;
          this.call(() => ovel.ovel_param(this.id, PARAM_OPACITY, opacity.value / 100));
        });
      }
    }
  }

  const scenes = figures.map((f) => new Scene(f));

  function start() {
    stats = ovel.blood_alloc(STATS * 4, 16) >>> 0;
    textBuf = ovel.blood_alloc(16, 16) >>> 0;
    const near = new IntersectionObserver((entries) => {
      for (const en of entries) {
        if (!en.isIntersecting) continue;
        const sc = scenes.find((s) => s.fig === en.target);
        sc.open();
        near.unobserve(en.target);
      }
    }, { rootMargin: "300px 0px" });
    for (const sc of scenes) near.observe(sc.fig);
    document.addEventListener("tone", () => {
      for (const sc of scenes) {
        if (!sc.id) continue;
        sc.close();
        sc.first = true;
        sc.open();
      }
    });
    let pending = 0;
    window.addEventListener("resize", () => {
      cancelAnimationFrame(pending);
      pending = requestAnimationFrame(() => scenes.forEach((s) => s.fit()));
    });
  }

  for (const sc of scenes) sc.first = true;
  const load = WebAssembly.instantiateStreaming
    ? WebAssembly.instantiateStreaming(fetch("ovel.wasm"), {}).catch(() => fetch("ovel.wasm").then((r) => r.arrayBuffer()).then((b) => WebAssembly.instantiate(b, {})))
    : fetch("ovel.wasm").then((r) => r.arrayBuffer()).then((b) => WebAssembly.instantiate(b, {}));
  load.then(({ instance }) => {
    ovel = instance.exports;
    if (ovel.__wasm_call_ctors) ovel.__wasm_call_ctors();
    start();
  }).catch(() => {
    // The stills stay: the page still says what each scene shows.
  });
})();
