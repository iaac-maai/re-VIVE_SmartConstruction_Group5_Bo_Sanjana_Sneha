/**
 * Pixel motion: the site's one transition. Square cells, stepped timing, never a soft fade.
 * Pure helpers here; the canvas components are in components/pixel.
 */

/** Size of one pixel of the effect, CSS px. */
export const CELL = 24;

/** Pixel sizes a graphic steps through on its way to sharp lines; 0 = the real drawing. */
export const PIXEL_STEPS = [48, 32, 20, 12, 7, 4, 0] as const;

/** A fixed random number per cell (seeded), so scrolling back and forth shows the same pattern. */
export function cellOrder(n: number, seed: number): Float32Array {
  const out = new Float32Array(n);
  let s = Math.max(1, Math.floor(seed)) % 2147483647;
  for (let i = 0; i < n; i++) {
    s = (s * 16807) % 2147483647;
    out[i] = s / 2147483647;
  }
  return out;
}

/** How far a section has scrolled in: 0 with its top at the bottom of the screen, 1 when it is `span` of the screen up. */
export function scrollProgress(top: number, viewport: number, span = 0.55): number {
  return Math.min(1, Math.max(0, (viewport - top) / (viewport * span)));
}

/** Is cell (x, y) of a w × h cover still covered at progress p? Clears from the top down with a ragged front. */
export function stillCovered(y: number, h: number, rnd: number, p: number): boolean {
  if (p <= 0) return true;
  if (p >= 1) return false;
  return (y / Math.max(1, h)) * 0.75 + rnd * 0.25 > p;
}

/** Pixel size for a graphic at progress p (0..1). */
export function pixelSize(p: number): number {
  const k = Math.min(PIXEL_STEPS.length - 1, Math.max(0, Math.floor(p * PIXEL_STEPS.length)));
  return PIXEL_STEPS[k]!;
}

/** Page change: how many cells are shown at step s of a fill (rising) then clear (falling). */
export function wipeShare(step: number, steps: number): number {
  if (step <= steps) return Math.max(0, step / steps);
  return Math.max(0, 1 - (step - steps) / steps);
}

export interface LinkClick {
  button: number;
  modified: boolean;
  target: string | null;
  download: boolean;
  optOut: boolean;
  href: string;
  origin: string;
  currentPath: string;
}

/** Should a click on this link play the page-change pixels? Only plain clicks to another page of this site. */
export function playsPixels(c: LinkClick): URL | null {
  if (c.button !== 0 || c.modified || c.download || c.optOut) return null;
  if (c.target && c.target !== "_self") return null;
  let url: URL;
  try {
    url = new URL(c.href, c.origin);
  } catch {
    return null;
  }
  if (url.origin !== c.origin) return null;
  if (url.pathname === c.currentPath) return null; // same page (or only a #hash): no transition
  return url;
}

export const prefersReducedMotion = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true;
