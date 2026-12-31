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
      if (type === "cut") say(el, "cut");
    });
  }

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
