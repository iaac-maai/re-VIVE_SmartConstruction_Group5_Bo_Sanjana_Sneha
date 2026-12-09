import { useEffect, useRef, useState } from "react";
import { prefersReducedMotion } from "../lib/pixels";

/**
 * The photo and what the server traced from it, on one sheet: drag across to swap between them.
 * The first time it scrolls into view the cut steps across on its own, so it reads as a control.
 */
export function TraceSlider({ photo, traced, alt }: { photo: string; traced: string; alt: string }) {
  const fig = useRef<HTMLElement>(null);
  const [cut, setCut] = useState(() => (prefersReducedMotion() ? 50 : 100));

  useEffect(() => {
    const el = fig.current;
    if (!el) return;
    if (prefersReducedMotion()) return;
    let t = 0;
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e?.isIntersecting) return;
        io.disconnect();
        let v = 100;
        const tick = () => {
          v -= 6; // stepped, like the rest of the site's pixel motion
          setCut(Math.max(50, v));
          if (v > 50) t = window.setTimeout(tick, 55);
        };
        t = window.setTimeout(tick, 300);
      },
      { threshold: 0.55 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      window.clearTimeout(t);
    };
  }, []);

  return (
    <figure ref={fig} className="trace-slider" style={{ "--cut": `${cut}%` } as React.CSSProperties}>
      <img src={photo} alt={alt} />
      <div className="trace-paper" aria-hidden="true">
        <div className="trace-ink" style={{ WebkitMaskImage: `url("${traced}")`, maskImage: `url("${traced}")` }} />
      </div>
      <span className="trace-handle" aria-hidden="true">
        <b>↔</b>
      </span>
      <input type="range" min={0} max={100} value={cut} onChange={(e) => setCut(Number(e.target.value))} aria-label="Slide between the photo and the traced lines" />
      <span className="trace-tag trace-tag-l" aria-hidden="true">photo</span>
      <span className="trace-tag trace-tag-r" aria-hidden="true">traced</span>
    </figure>
  );
}
