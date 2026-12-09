import { useEffect, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router";
import { CELL, cellOrder, playsPixels, prefersReducedMotion, wipeShare } from "../../lib/pixels";

const STEPS = 8; // per half: fill, then clear
const STEP_MS = 32; // stepped on purpose: a screen redrawing, not a fade
const COBALT = "#192A9C";
const NEON = "#DFFF3C";

/**
 * Page change in pixels. A plain click on a link to another page fills the screen with cobalt
 * cells (a few neon), the page changes underneath, and the cells clear again. Navigation that
 * does not come from a link click (after a form, say) only plays the clearing half.
 * Links with data-no-pixel, new tabs, other sites and reduced motion are left alone.
 */
export function PixelTransition() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const navigate = useNavigate();
  const location = useLocation();
  const phase = useRef<"idle" | "filling" | "covered" | "clearing">("idle");
  const timer = useRef(0);
  const field = useRef<{ w: number; h: number; rnd: Float32Array } | null>(null);

  const paint = (share: number) => {
    const c = canvas.current;
    const f = field.current;
    if (!c || !f) return;
    const g = c.getContext("2d");
    if (!g) return;
    g.clearRect(0, 0, f.w, f.h);
    for (let i = 0; i < f.rnd.length; i++) {
      const r = f.rnd[i]!;
      if (r >= share) continue;
      g.fillStyle = r > 0.97 * share ? NEON : COBALT;
      g.fillRect(i % f.w, Math.floor(i / f.w), 1, 1);
    }
  };

  const newField = () => {
    const c = canvas.current;
    if (!c) return;
    const w = Math.ceil(window.innerWidth / CELL);
    const h = Math.ceil(window.innerHeight / CELL);
    c.width = w;
    c.height = h;
    field.current = { w, h, rnd: cellOrder(w * h, (Date.now() % 9973) + 1) };
  };

  const run = (from: number, to: number, done?: () => void) => {
    window.clearTimeout(timer.current);
    let s = from;
    const tick = () => {
      paint(wipeShare(s, STEPS));
      if (s === to) {
        done?.();
        return;
      }
      s++;
      timer.current = window.setTimeout(tick, STEP_MS);
    };
    tick();
  };

  const clear = () => {
    phase.current = "clearing";
    run(STEPS, STEPS * 2, () => {
      phase.current = "idle";
      if (canvas.current) canvas.current.style.visibility = "hidden";
    });
  };

  // intercept plain link clicks before the router does, so the old page is covered first
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (e.defaultPrevented || prefersReducedMotion() || phase.current !== "idle") return;
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!a) return;
      const url = playsPixels({
        button: e.button,
        modified: e.metaKey || e.ctrlKey || e.shiftKey || e.altKey,
        target: a.getAttribute("target"),
        download: a.hasAttribute("download"),
        optOut: a.closest("[data-no-pixel]") !== null,
        href: a.href,
        origin: window.location.origin,
        currentPath: window.location.pathname,
      });
      if (!url) return;
      e.preventDefault();
      e.stopPropagation();
      newField();
      if (canvas.current) canvas.current.style.visibility = "visible";
      phase.current = "filling";
      run(0, STEPS, () => {
        phase.current = "covered";
        void navigate(url.pathname + url.search + url.hash);
      });
    };
    document.addEventListener("click", onClick, true);
    return () => {
      document.removeEventListener("click", onClick, true);
      window.clearTimeout(timer.current);
    };
    // listen once: run/paint only touch refs, and navigate is stable for the life of the router
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [navigate]);

  // the new page is on screen: clear the cells; for navigation without a click, cover at once first
  const first = useRef(true);
  useLayoutEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    if (prefersReducedMotion()) return;
    if (phase.current === "covered") {
      clear();
      return;
    }
    if (phase.current === "idle") {
      newField();
      if (canvas.current) canvas.current.style.visibility = "visible";
      paint(1);
      clear();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs once per page change, by design
  }, [location.pathname]);

  return <canvas ref={canvas} className="pixel-swap" aria-hidden="true" />;
}
