import { useEffect, useRef } from "react";
import { pixelSize, prefersReducedMotion, scrollProgress } from "../../lib/pixels";

/**
 * A line graphic that arrives in pixels: coarse blocks first, finer as it scrolls in, then the
 * real lines. Each block is ink or paper, never grey, so it reads as pixels and not as blur.
 * src: an SVG (file or data URL) drawn in `ink` on a transparent background.
 */
export function PixelImage({ src, ink, alt, ratio }: { src: string; ink: string; alt: string; ratio: number }) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const img = useRef<HTMLImageElement>(null);

  useEffect(() => {
    const w = wrap.current;
    const c = canvas.current;
    const sharp = img.current;
    if (!w || !c || !sharp || prefersReducedMotion()) return;
    const source = new Image();
    source.src = src;
    const [ir, ig, ib] = hex(ink);
    let last = -1;
    const draw = () => {
      const r = w.getBoundingClientRect();
      const size = pixelSize(scrollProgress(r.top, window.innerHeight, 0.7));
      if (size === last || !source.complete || !source.naturalWidth) return;
      last = size;
      sharp.style.visibility = size ? "hidden" : "visible";
      c.style.display = size ? "block" : "none";
      if (!size) return;
      const cw = Math.max(1, Math.round(r.width / size));
      const ch = Math.max(1, Math.round(r.height / size));
      c.width = cw;
      c.height = ch;
      const g = c.getContext("2d", { willReadFrequently: true });
      if (!g) return;
      g.clearRect(0, 0, cw, ch);
      g.drawImage(source, 0, 0, cw, ch);
      const d = g.getImageData(0, 0, cw, ch);
      const px = d.data;
      for (let i = 0; i < px.length; i += 4) {
        const on = px[i + 3]! > 18; // any ink in the block: a full ink pixel
        px[i] = ir;
        px[i + 1] = ig;
        px[i + 2] = ib;
        px[i + 3] = on ? 255 : 0;
      }
      g.putImageData(d, 0, 0);
    };
    let raf = 0;
    const onScroll = () => {
      if (!raf)
        raf = requestAnimationFrame(() => {
          raf = 0;
          draw();
        });
    };
    const reset = () => {
      last = -1;
      draw();
    };
    source.onload = reset;
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", reset);
    reset();
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", reset);
      cancelAnimationFrame(raf);
      sharp.style.visibility = "";
    };
  }, [src, ink]);

  return (
    <div ref={wrap} className="pixel-image" style={{ aspectRatio: ratio }}>
      <img ref={img} src={src} alt={alt} />
      <canvas ref={canvas} aria-hidden="true" />
    </div>
  );
}

function hex(c: string): [number, number, number] {
  const m = c.replace("#", "");
  const v = m.length === 3 ? m.split("").map((x) => x + x).join("") : m;
  return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16)];
}
