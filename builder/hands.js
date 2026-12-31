// What blood-web has no event for: the wheel over a part that scrolls, and
// copy and cut. The first and the last go to the island as a key it knows by
// name. The island answers while the key is sent: `data-rolled` on the stage
// changes when something scrolled, and `data-copy` holds what a copy takes.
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
    const part = e.target.closest?.(".hit.scroll, .hit.lines");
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
})();
