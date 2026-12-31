// Eye comfort: takes the hard white out of every light theme, like Night Shift on the iPhone. Surfaces get warmer and a little darker, charts and logos keep their colours. 0 to 100, set with one slider in Settings. On paper white stays white.
(() => {
  if (window.softWhite) return; const KEY = "soft-white", FIRST = 45, MAX = [.985, .92, .8], root = document.documentElement, V = "bg card card2 line line2 text muted dim accent up down warn up-bg down-bg warn-bg".split(" "), css = document.createElement("style"); css.media = "screen"; css.id = "soft-white";
  const get = () => { let v = null; try { v = localStorage.getItem(KEY); } catch (e) {} return v === null || isNaN(+v) ? get.v ?? FIRST : Math.max(0, Math.min(100, +v)); }, tint = (h, k) => "#" + [1, 3, 5].map((i, n) => Math.round(parseInt(h.slice(i, i + 2), 16) * (1 - (1 - MAX[n]) * k)).toString(16).padStart(2, "0")).join("");
  function draw() {
    if (!css.isConnected) document.head.append(css); css.textContent = ""; const k = get() / 100; if (root.dataset.tone !== "light" || !k) return; const s = getComputedStyle(root), out = ["--paper:" + tint("#ffffff", k)];
    V.forEach(n => { let c = s.getPropertyValue("--" + n).trim(); if (/^#[0-9a-f]{3}$/i.test(c)) c = "#" + [...c.slice(1)].map(x => x + x).join(""); if (/^#[0-9a-f]{6}$/i.test(c)) out.push(`--${n}:${tint(c, k)}`); }); css.textContent = `:root:root:root[data-look][data-tone=light]{${out.join(";")}}`;
  }
  const word = v => +v ? v + "%" : "Off", set = v => { get.v = +v; try { localStorage.setItem(KEY, v); } catch (e) {} if (window.oneLook) oneLook.save({e: String(v)}); draw(); };
  window.softWhite = {get, set, row: () => root.dataset.tone === "light" ? `<label class="softw"><span>Eye comfort <b>${word(get())}</b></span><input type="range" data-soft min="0" max="100" step="5" value="${get()}" aria-label="Eye comfort: less white in light themes"></label>` : ""};
  document.addEventListener("input", e => { const i = e.target; if (!i.matches || !i.matches("[data-soft]")) return; e.stopPropagation(); i.closest(".softw").querySelector("b").textContent = word(i.value); set(i.value); }, true);
  addEventListener("one-look", draw); addEventListener("storage", e => { if (e.key === KEY) draw(); }); new MutationObserver(draw).observe(root, {attributes: true, attributeFilter: ["data-look", "data-tone", "data-design", "data-pal"]}); document.addEventListener("DOMContentLoaded", draw);
})();
