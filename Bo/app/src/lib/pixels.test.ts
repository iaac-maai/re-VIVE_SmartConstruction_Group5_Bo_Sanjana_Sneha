import { cellOrder, pixelSize, playsPixels, scrollProgress, stillCovered, wipeShare, type LinkClick } from "./pixels";

const click = (over: Partial<LinkClick> = {}): LinkClick => ({
  button: 0,
  modified: false,
  target: null,
  download: false,
  optOut: false,
  href: "/guide",
  origin: "http://localhost:5173",
  currentPath: "/about",
  ...over,
});

describe("pixel motion", () => {
  it("gives every cell the same random value for the same seed", () => {
    const a = cellOrder(500, 7);
    expect(cellOrder(500, 7)).toEqual(a);
    expect(cellOrder(500, 8)).not.toEqual(a);
    expect(Math.min(...a)).toBeGreaterThan(0);
    expect(Math.max(...a)).toBeLessThan(1);
  });

  it("tracks a section from the bottom of the screen to about half way up", () => {
    expect(scrollProgress(900, 800)).toBe(0);
    expect(scrollProgress(800, 800)).toBe(0);
    expect(scrollProgress(580, 800)).toBeCloseTo(0.5);
    expect(scrollProgress(0, 800)).toBe(1);
  });

  it("clears a cover from the top down, fully at both ends", () => {
    expect(stillCovered(0, 10, 0.99, 0)).toBe(true);
    expect(stillCovered(9, 10, 0.99, 1)).toBe(false);
    // half way: the top rows are open, the bottom rows still covered
    expect(stillCovered(0, 10, 0.5, 0.5)).toBe(false);
    expect(stillCovered(9, 10, 0.5, 0.5)).toBe(true);
  });

  it("steps a graphic from coarse pixels to the real lines", () => {
    expect(pixelSize(0)).toBe(48);
    expect(pixelSize(0.5)).toBeGreaterThan(0);
    expect(pixelSize(1)).toBe(0);
    const sizes = [0, 0.2, 0.4, 0.6, 0.8, 1].map(pixelSize);
    expect([...sizes].sort((a, b) => b - a)).toEqual(sizes); // never gets coarser on the way in
  });

  it("fills the screen, then clears it", () => {
    expect(wipeShare(0, 8)).toBe(0);
    expect(wipeShare(8, 8)).toBe(1);
    expect(wipeShare(12, 8)).toBe(0.5);
    expect(wipeShare(16, 8)).toBe(0);
  });

  it("plays only for plain clicks to another page of this site", () => {
    expect(playsPixels(click())?.pathname).toBe("/guide");
    expect(playsPixels(click({ href: "/guide#hand" }))?.hash).toBe("#hand");
    expect(playsPixels(click({ href: "/about#team" }))).toBeNull(); // same page
    expect(playsPixels(click({ href: "https://iaac.net/" }))).toBeNull();
    expect(playsPixels(click({ modified: true }))).toBeNull();
    expect(playsPixels(click({ button: 1 }))).toBeNull();
    expect(playsPixels(click({ target: "_blank" }))).toBeNull();
    expect(playsPixels(click({ download: true }))).toBeNull();
    expect(playsPixels(click({ optOut: true }))).toBeNull();
  });
});
