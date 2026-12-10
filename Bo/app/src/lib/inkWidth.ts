/** Marker line width without a photo: a marker spreads when pressed harder (press depth in mm). */
export const inkWidthMm = (pressMm: number) => 0.7 + 0.45 * Math.min(4, Math.max(0, pressMm));

/**
 * Width of the ink at a CSV row, mm: measured in the photo when the project has it
 * (widths[line - 2]: one entry per data row, header = line 1), else from the pressure.
 */
export const rowWidthMm = (row: { line: number; z: number }, widths?: readonly (number | null)[]) =>
  widths?.[row.line - 2] ?? inkWidthMm(-row.z);
