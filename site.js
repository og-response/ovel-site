// The tone switch, the race tabs, and bars that grow when they come into view.
(() => {
  "use strict";
  const root = document.documentElement;
  const button = document.querySelector(".tone");
  const stills = () => {
    for (const img of document.querySelectorAll("img.still")) img.src = img.dataset[root.dataset.tone] || img.src;
  };
  stills();
  if (button) {
    button.addEventListener("click", () => {
      root.dataset.tone = root.dataset.tone === "light" ? "dark" : "light";
      localStorage.setItem("tone", root.dataset.tone);
      stills();
      document.dispatchEvent(new Event("tone"));
    });
  }

  for (const race of document.querySelectorAll("[data-race]")) {
    const tabs = [...race.querySelectorAll("[data-set]")];
    const bodies = [...race.querySelectorAll("[data-set-body]")];
    const pick = (tab) => {
      for (const t of tabs) t.setAttribute("aria-selected", String(t === tab));
      for (const b of bodies) b.hidden = b.dataset.setBody !== tab.dataset.set;
    };
    tabs.forEach((tab, i) => {
      tab.addEventListener("click", () => pick(tab));
      tab.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
        const next = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
        pick(next);
        next.focus();
      });
    });
  }

  const grow = new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (!en.isIntersecting) continue;
      en.target.classList.add("shown");
      grow.unobserve(en.target);
    }
  }, { threshold: 0.25 });
  for (const el of document.querySelectorAll("[data-race]")) grow.observe(el);
})();
