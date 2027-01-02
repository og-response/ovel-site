// First what blood-web has no event for: the wheel over a part that scrolls, and
// copy and cut. The first and the last go to the island as a key it knows by
// name. The island answers while the key is sent: `data-rolled` on the stage
// changes when something scrolled, and `data-copy` holds what a copy takes.
// Then the scenes and pictures that show themselves in use, while in view.
(() => {
  const say = (el, key) => el.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
  // One turn of the wheel belongs to the page or to a part from its start to
  // its end, so a page that scrolls past an editor does not stop in it.
  const PAUSE = 160;
  let last = -PAUSE, owner = null;
  addEventListener("wheel", (e) => {
    const fresh = e.timeStamp - last > PAUSE;
    last = e.timeStamp;
    if (e.ctrlKey || e.defaultPrevented) return;
    const part = e.target.closest?.(".hit.scroll, .hit.lines:not(.slide)");
    if (!part || (!fresh && owner !== part)) {
      if (fresh) owner = null;
      return;
    }
    const line = e.deltaMode === 1 ? 20 : e.deltaMode === 2 ? part.clientHeight : 1;
    const stage = part.closest(".stage"), was = stage.dataset.rolled;
    say(part, `wheel ${Math.round(e.deltaX * line)} ${Math.round(e.deltaY * line)}`);
    const moved = stage.dataset.rolled !== was;
    // At its end the part leaves a new turn to the page, but not the rest of
    // the turn that brought it there.
    if (fresh) owner = moved ? part : null;
    if (moved || owner === part) e.preventDefault();
  }, { passive: false });
  for (const type of ["copy", "cut"]) {
    addEventListener(type, (e) => {
      const el = document.activeElement, text = el?.dataset?.copy;
      if (!text) return;
      e.clipboardData.setData("text/plain", text);
      e.preventDefault();
      // A part may keep more of it than the text, as the formula of a cell.
      if (el.matches(".whole")) say(el, type === "cut" ? "press 2 x" : "press 2 c");
      else if (type === "cut") say(el, "cut");
    });
  }

  // A scene that takes the pointer and the keys as a window does: one element
  // over the canvas. A part that took a key keeps the browser from it.
  const whole = (e) => e.target.closest?.(".hit.whole");
  const mods = (e) => (e.shiftKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.altKey ? 4 : 0) | (e.metaKey ? 8 : 0);
  const share = (px, all) => Math.round(px / all * 1e4);
  const place = (el, e) => {
    const r = el.getBoundingClientRect();
    return `${share(e.clientX - r.left, r.width)} ${share(e.clientY - r.top, r.height)}`;
  };
  const tell = (el, line) => {
    const stage = el.closest(".stage"), was = stage.dataset.rolled;
    say(el, line);
    return stage.dataset.rolled !== was;
  };
  let held = null;
  addEventListener("pointerdown", (e) => {
    const el = whole(e);
    if (!el || e.button !== 0 || held) return;
    e.preventDefault();
    held = el;
    el.setPointerCapture(e.pointerId);
    tell(el, `down ${place(el, e)} ${mods(e)} ${Math.round(e.timeStamp)}`);
    el.focus({ preventScroll: true });
  });
  addEventListener("mousedown", (e) => { if (whole(e)) e.preventDefault(); });
  addEventListener("pointermove", (e) => {
    const el = held || whole(e);
    if (el) tell(el, `at ${place(el, e)}`);
  });
  addEventListener("pointerup", (e) => {
    if (!held) return;
    tell(held, `up ${place(held, e)}`);
    held = null;
  });
  addEventListener("pointercancel", () => { if (held) tell(held, "lost"); held = null; });
  addEventListener("pointerout", (e) => {
    const el = whole(e);
    if (el && !held && !el.contains(e.relatedTarget)) tell(el, "lost");
  });
  addEventListener("wheel", (e) => {
    const el = whole(e);
    if (!el || e.ctrlKey) return;
    const r = el.getBoundingClientRect(), line = e.deltaMode === 1 ? 20 : e.deltaMode === 2 ? r.height : 1;
    const fresh = e.timeStamp - turned > PAUSE;
    turned = e.timeStamp;
    const took = tell(el, `wheel ${place(el, e)} ${share(e.deltaX * line, r.width)} ${share(e.deltaY * line, r.height)} ${mods(e)}`);
    if (fresh) turns = took;
    if (took || turns) e.preventDefault();
  }, { passive: false });
  let turned = -PAUSE, turns = false;
  addEventListener("keydown", (e) => {
    const el = e.isTrusted && !e.isComposing && whole(e);
    if (!el) return;
    const m = mods(e), key = m & 14 ? e.key.toLowerCase().replace(/^.{2,}$/, e.key) : e.key;
    // The clipboard has events of its own.
    if ((m & 10) && "cvx".includes(key)) return;
    if (tell(el, `press ${m} ${key}`)) { e.preventDefault(); e.stopPropagation(); }
  }, true);
  addEventListener("beforeinput", (e) => {
    const el = whole(e);
    if (!el || e.isComposing) return;
    e.preventDefault();
    if (e.inputType === "deleteContentBackward") tell(el, "press 0 Backspace");
    else if (e.inputType === "insertLineBreak") tell(el, "press 0 Enter");
    // Letter by letter, as from keys: a word may come in one piece.
    else for (const c of e.data || "") tell(el, `text ${c}`);
  });
  addEventListener("compositionend", (e) => {
    const el = whole(e);
    if (!el) return;
    if (e.data) tell(el, `text ${e.data}`);
    el.value = "";
  });
  addEventListener("paste", (e) => {
    const el = whole(e), text = e.clipboardData.getData("text/plain");
    if (!el || !text) return;
    e.preventDefault();
    tell(el, `paste ${text}`);
  });

  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const near = (list, seen) => {
    const io = new IntersectionObserver((all) => all.forEach((e) => seen(e.target, e.isIntersecting)), { threshold: 0.4 });
    list.forEach((el) => io.observe(el));
  };

  // A live scene. `mode` is "auto" while it shows itself, "guest" while the
  // visitor's mouse is over it, "mine" once they used it, and "off" when they
  // stopped it. The scene says with `data-hand` whether its script plays.
  const live = (box) => {
    const button = box.querySelector(".again");
    let mode = still.matches ? "off" : "auto", seen = false, timer = 0;
    const sync = () => {
      clearTimeout(timer);
      const stage = box.querySelector(".stage"), hand = stage?.dataset.hand;
      if (hand === "none") return;
      const want = mode === "auto" && seen && !document.hidden;
      if (want !== (hand === "on") && stage) say(stage, want ? "play" : "rest");
      // The scene answers once its module has loaded.
      if (want && box.querySelector(".stage")?.dataset.hand !== "on") timer = setTimeout(sync, 300);
      else button.hidden = false;
      button.textContent = mode === "auto" || mode === "guest" ? "Stop the show" : "Show how it works";
    };
    const go = (to) => { if (mode !== to) { mode = to; sync(); } };
    const on = (type, f) => box.addEventListener(type, (e) => { if (e.target.closest(".stage")) f(e); }, true);
    const mouse = (e) => e.pointerType === "mouse";
    on("pointermove", (e) => { if (mouse(e) && mode === "auto") go("guest"); });
    box.querySelector(".live")?.addEventListener("pointerleave", (e) => { if (mouse(e) && mode === "guest") go("auto"); });
    // A finger that scrolls the page over a scene does not take it: that
    // touch ends in pointercancel, a tap in pointerup.
    on("pointerdown", (e) => { if (mouse(e) || getComputedStyle(e.target).touchAction === "none") go("mine"); });
    on("pointerup", () => go("mine"));
    on("focusin", () => go("mine"));
    button.addEventListener("click", () => go(mode === "auto" || mode === "guest" ? "off" : "auto"));
    document.addEventListener("visibilitychange", sync);
    near([box], (_, now) => { seen = now; sync(); });
  };

  // The pictures of a list: the film takes the place of the still in view.
  const films = () => {
    const list = [...document.querySelectorAll("img[data-film]")], button = document.querySelector(".films");
    if (!list.length) return;
    let play = !still.matches && !navigator.connection?.saveData;
    const inView = new Set();
    const show = async (img) => {
      img.dataset.still ??= img.getAttribute("src");
      const run = () => play && inView.has(img);
      if (!run()) {
        if (img.getAttribute("src") !== img.dataset.still) img.src = img.dataset.still;
        return;
      }
      // One that only flies by is not fetched.
      await new Promise((done) => setTimeout(done, 250));
      if (!run()) return;
      const film = new Image();
      film.src = img.dataset.film;
      await film.decode().catch(() => {});
      if (run() && film.naturalWidth) img.src = img.dataset.film;
    };
    const name = () => { button.textContent = play ? "Stop the pictures" : "Play the pictures"; };
    button.addEventListener("click", () => { play = !play; name(); list.forEach(show); });
    button.hidden = false;
    name();
    near(list, (img, now) => { inView[now ? "add" : "delete"](img); show(img); });
  };

  const start = () => { document.querySelectorAll(".show").forEach(live); films(); };
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", start); else start();
})();
