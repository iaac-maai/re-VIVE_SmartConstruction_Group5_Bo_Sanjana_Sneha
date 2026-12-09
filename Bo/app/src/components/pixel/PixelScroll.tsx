import { useEffect } from "react";
import { CELL, cellOrder, prefersReducedMotion, scrollProgress, stillCovered } from "../../lib/pixels";

interface Cover {
  sec: HTMLElement;
  c: HTMLCanvasElement;
  rnd: Float32Array;
  w: number;
  h: number;
  last: number;
}

/**
 * Scroll in pixels. Every section of the page after the first gets a cover in its own colour;
 * as the section scrolls in, the cover clears cell by cell from the top down, and closes again
 * when scrolling back. Put it once on a page; it finds the page's sections itself.
 */
export function PixelScroll() {
  useEffect(() => {
    if (prefersReducedMotion()) return;
    const sections = [...document.querySelectorAll<HTMLElement>("#main section")].slice(1);
    const covers: Cover[] = sections.map((sec) => {
      sec.classList.add("pixel-host");
      const c = document.createElement("canvas");
      c.className = "pixel-cover";
      c.setAttribute("aria-hidden", "true");
      sec.appendChild(c);
      return { sec, c, rnd: new Float32Array(0), w: 0, h: 0, last: -1 };
    });

    const size = (o: Cover, k: number) => {
      const r = o.sec.getBoundingClientRect();
      o.w = Math.max(1, Math.ceil(r.width / CELL));
      o.h = Math.max(1, Math.ceil(r.height / CELL));
      o.c.width = o.w;
      o.c.height = o.h;
      o.rnd = cellOrder(o.w * o.h, 7 + k * 131);
      o.last = -1;
    };

    const draw = (o: Cover) => {
      const p = scrollProgress(o.sec.getBoundingClientRect().top, window.innerHeight);
      const q = Math.round(p * 60) / 60; // redraw only when it visibly changes
      if (q === o.last) return;
      o.last = q;
      const g = o.c.getContext("2d");
      if (!g) return;
      g.clearRect(0, 0, o.w, o.h);
      if (q >= 1) return;
      g.fillStyle = getComputedStyle(o.sec).backgroundColor;
      for (let y = 0; y < o.h; y++) for (let x = 0; x < o.w; x++) if (stillCovered(y, o.h, o.rnd[y * o.w + x]!, q)) g.fillRect(x, y, 1, 1);
    };

    let raf = 0;
    const frame = () => {
      raf = 0;
      covers.forEach(draw);
    };
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(frame);
    };
    const resize = () => {
      covers.forEach((o, k) => size(o, k));
      frame();
    };
    const ro = new ResizeObserver(resize);
    sections.forEach((s) => ro.observe(s));
    resize();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      ro.disconnect();
      cancelAnimationFrame(raf);
      covers.forEach((o) => {
        o.c.remove();
        o.sec.classList.remove("pixel-host");
      });
    };
  }, []);
  return null;
}
