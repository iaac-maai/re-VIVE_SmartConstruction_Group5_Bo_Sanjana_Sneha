import { useEffect } from "react";
import { CELL, prefersReducedMotion } from "../../lib/pixels";

const LIFE = [0, 0.18, 0.4, 0.7, 1]; // a cell's ink by life, stepped down every tick
const TICK_MS = 70;
const SCRAMBLE_STEPS = 12;
const SCRAMBLE_MS = 45;

/**
 * Pixel motion on every page, found by class so pages need nothing extra:
 *  - a pixel cursor everywhere: cells in the accent colour of whatever is under the pointer light
 *    up behind it and fade in steps (not over canvases and form fields, which need a clear view);
 *  - giant heroes (.giant-hero) also get a field of cells that blink on their own;
 *  - numbers in rules (.rules dt) scramble, digit by digit, the first time they scroll into view.
 * Watches #main, so lazy pages and page changes are picked up. Reduced motion: nothing.
 */
export function PixelLife() {
  useEffect(() => {
    if (prefersReducedMotion()) return;
    const main = document.getElementById("main");
    if (!main) return;
    const seen = new WeakSet<Element>();
    const fields = new Map<HTMLElement, () => void>();

    const numbers = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          numbers.unobserve(e.target);
          scramble(e.target);
        }
      },
      { threshold: 0.6 },
    );

    const scan = () => {
      // pages that left: drop their fields
      for (const [hero, stop] of fields)
        if (!hero.isConnected) {
          stop();
          fields.delete(hero);
        }
      main.parentElement?.querySelectorAll<HTMLElement>("#main .giant-hero").forEach((hero) => {
        if (fields.has(hero)) return;
        fields.set(hero, field(hero));
      });
      document.querySelectorAll("#main .rules dt").forEach((dt) => {
        if (seen.has(dt) || !/\d/.test(dt.textContent ?? "")) return;
        seen.add(dt);
        numbers.observe(dt);
      });
    };

    let pending = 0;
    const mo = new MutationObserver(() => {
      if (!pending)
        pending = requestAnimationFrame(() => {
          pending = 0;
          scan();
        });
    });
    mo.observe(main.parentElement ?? main, { childList: true, subtree: true });
    scan();
    const stopCursor = cursorTrail();
    return () => {
      stopCursor();
      mo.disconnect();
      numbers.disconnect();
      cancelAnimationFrame(pending);
      fields.forEach((stop) => stop());
    };
  }, []);
  return null;
}

/** A field of cells behind a hero's type that blink on their own. Returns its cleanup. */
function field(hero: HTMLElement): () => void {
  hero.classList.add("pixel-field-host");
  const c = document.createElement("canvas");
  c.className = "pixel-field";
  c.setAttribute("aria-hidden", "true");
  hero.prepend(c);
  const life = new Map<number, number>();
  let w = 1;
  let h = 1;
  let timer = 0;
  let visible = false;
  let idle = 0;

  const fit = () => {
    const r = hero.getBoundingClientRect();
    w = Math.max(1, Math.ceil(r.width / CELL));
    h = Math.max(1, Math.ceil(r.height / CELL));
    c.width = w;
    c.height = h;
    life.clear();
  };
  const colour = () => getComputedStyle(hero).getPropertyValue("--accent").trim() || "#dfff3c";

  const tick = () => {
    timer = 0;
    // a few cells blink on their own, so the field breathes when no one is pointing
    if (visible && ++idle % 3 === 0) life.set(Math.floor(Math.random() * w * h), 2);
    const g = c.getContext("2d");
    if (!g) return;
    g.clearRect(0, 0, w, h);
    g.fillStyle = colour();
    for (const [k, v] of life) {
      g.globalAlpha = LIFE[v]!;
      g.fillRect(k % w, Math.floor(k / w), 1, 1);
      if (v <= 1) life.delete(k);
      else life.set(k, v - 1);
    }
    g.globalAlpha = 1;
    if (visible || life.size) timer = window.setTimeout(tick, TICK_MS);
  };
  const wake = () => {
    if (!timer) timer = window.setTimeout(tick, TICK_MS);
  };

  const io = new IntersectionObserver(([e]) => {
    visible = !!e?.isIntersecting;
    if (visible) wake();
  });
  const ro = new ResizeObserver(fit);
  ro.observe(hero);
  io.observe(hero);
  fit();
  return () => {
    ro.disconnect();
    io.disconnect();
    window.clearTimeout(timer);
    c.remove();
    hero.classList.remove("pixel-field-host");
  };
}

/** The pixel cursor: one fixed canvas over the page, cells lit under the pointer. Returns its cleanup. */
function cursorTrail(): () => void {
  if (!window.matchMedia?.("(pointer: fine)").matches) return () => {}; // touch screens have no cursor
  const c = document.createElement("canvas");
  c.className = "pixel-cursor";
  c.setAttribute("aria-hidden", "true");
  document.body.appendChild(c);
  const life = new Map<number, { v: number; colour: string }>();
  let w = 1;
  let h = 1;
  let timer = 0;

  const fit = () => {
    w = Math.ceil(window.innerWidth / CELL);
    h = Math.ceil(window.innerHeight / CELL);
    c.width = w;
    c.height = h;
    life.clear();
  };
  const tick = () => {
    timer = 0;
    const g = c.getContext("2d");
    if (!g) return;
    g.clearRect(0, 0, w, h);
    for (const [k, cell] of life) {
      g.globalAlpha = LIFE[cell.v]! * 0.9;
      g.fillStyle = cell.colour;
      g.fillRect(k % w, Math.floor(k / w), 1, 1);
      if (cell.v <= 1) life.delete(k);
      else cell.v--;
    }
    g.globalAlpha = 1;
    if (life.size) timer = window.setTimeout(tick, TICK_MS);
  };
  const light = (x: number, y: number, v: number, colour: string) => {
    if (x < 0 || y < 0 || x >= w || y >= h) return;
    const k = y * w + x;
    const old = life.get(k);
    if (!old || old.v < v) life.set(k, { v, colour });
  };
  const onMove = (e: PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    const el = e.target instanceof Element ? e.target : null;
    if (!el || el.closest("canvas, input, textarea, select, video, [data-no-pixel-cursor]")) return;
    const colour = getComputedStyle(el).getPropertyValue("--accent").trim() || "#192a9c";
    const x = Math.floor(e.clientX / CELL);
    const y = Math.floor(e.clientY / CELL);
    light(x, y, 4, colour);
    // a ragged trail: one random neighbour too
    light(x + Math.round(Math.random() * 2 - 1), y + Math.round(Math.random() * 2 - 1), 3, colour);
    if (!timer) timer = window.setTimeout(tick, TICK_MS);
  };
  const onScroll = () => life.clear(); // cells belong to the page under them, not to the screen

  fit();
  window.addEventListener("resize", fit);
  window.addEventListener("scroll", onScroll, { passive: true });
  document.addEventListener("pointermove", onMove, { passive: true });
  return () => {
    window.removeEventListener("resize", fit);
    window.removeEventListener("scroll", onScroll);
    document.removeEventListener("pointermove", onMove);
    window.clearTimeout(timer);
    c.remove();
  };
}

/** Digits run through random values and settle left to right; other characters stay put. */
function scramble(el: Element) {
  const nodes: Text[] = [];
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) nodes.push(n as Text);
  const finals = nodes.map((n) => n.nodeValue ?? "");
  const lasts = [...finals];
  let step = 0;
  const tick = () => {
    step++;
    nodes.forEach((n, j) => {
      // React may have changed the text meanwhile: then leave that node alone
      if (n.nodeValue !== lasts[j]) return;
      const f = finals[j]!;
      const next = step >= SCRAMBLE_STEPS ? f : [...f].map((ch, i) => (/\d/.test(ch) && step < 3 + (i / f.length) * (SCRAMBLE_STEPS - 3) ? String(Math.floor(Math.random() * 10)) : ch)).join("");
      n.nodeValue = next;
      lasts[j] = next;
    });
    if (step < SCRAMBLE_STEPS) window.setTimeout(tick, SCRAMBLE_MS);
  };
  tick();
}
