/**
 * The robot file written by the team's pipeline (stroke_capture/pipeline/export_robot.py):
 *
 *   stroke, i, kind, x, y, z, nx, ny, nz, speed_mm_s, t_s
 *
 * x, y        target on the board, mm (board frame)
 * z           tip height, mm: draw rows are pressed into the board (-max_press .. -min_press),
 *             travel rows hover above it (+hover)
 * nx, ny, nz  tool direction, unit vector from the pen top DOWN to the tip
 * kind        "draw" | "travel"
 * speed_mm_s  target speed for that segment
 * t_s         time within the stroke for draw rows, empty for travel rows
 *
 * This parser is strict on purpose: a robot program built from a half-read file is worse than
 * no program, so every problem is reported with its line number.
 */

export type RowKind = "draw" | "travel";

export interface RobotRow {
  /** Line number in the file (header = 1), kept so every later warning can point back to it. */
  line: number;
  stroke: number;
  /** Point index within the stroke; -1 for travel rows. */
  i: number;
  kind: RowKind;
  x: number;
  y: number;
  z: number;
  nx: number;
  ny: number;
  nz: number;
  speed: number;
  /** Seconds within the stroke; null for travel rows. */
  t: number | null;
}

export interface ParseIssue {
  line: number;
  message: string;
}

export interface ParseResult {
  rows: RobotRow[];
  errors: ParseIssue[];
  warnings: ParseIssue[];
}

export const HEADER = ["stroke", "i", "kind", "x", "y", "z", "nx", "ny", "nz", "speed_mm_s", "t_s"] as const;

/** Unit length tolerance for the tool direction (the pipeline rounds to 4 decimals). */
const UNIT_TOL = 0.01;

export function parseRobotCsv(text: string): ParseResult {
  const errors: ParseIssue[] = [];
  const warnings: ParseIssue[] = [];
  const rows: RobotRow[] = [];

  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/);
  const header = (lines[0] ?? "").split(",").map((h) => h.trim());
  if (header.length !== HEADER.length || header.some((h, k) => h !== HEADER[k])) {
    errors.push({ line: 1, message: `Header must be "${HEADER.join(",")}", found "${header.join(",")}".` });
    return { rows, errors, warnings };
  }

  for (let n = 1; n < lines.length; n++) {
    const raw = lines[n] ?? "";
    if (raw.trim() === "") continue;
    const line = n + 1;
    const cells = raw.split(",").map((c) => c.trim());
    if (cells.length !== HEADER.length) {
      errors.push({ line, message: `Expected ${HEADER.length} columns, found ${cells.length}.` });
      continue;
    }
    const [stroke, i, kind, x, y, z, nx, ny, nz, speed, t] = cells as [
      string, string, string, string, string, string, string, string, string, string, string,
    ];
    if (kind !== "draw" && kind !== "travel") {
      errors.push({ line, message: `kind must be "draw" or "travel", found "${kind}".` });
      continue;
    }
    const nums = { stroke, i, x, y, z, nx, ny, nz, speed_mm_s: speed };
    const parsed: Record<string, number> = {};
    let bad = false;
    for (const [name, value] of Object.entries(nums)) {
      const v = Number(value);
      if (value === "" || !Number.isFinite(v)) {
        errors.push({ line, message: `${name} is not a number ("${value}").` });
        bad = true;
      }
      parsed[name] = v;
    }
    if (bad) continue;

    let time: number | null = null;
    if (kind === "draw") {
      const tv = Number(t);
      if (t === "" || !Number.isFinite(tv)) {
        errors.push({ line, message: `draw rows need t_s, found "${t}".` });
        continue;
      }
      time = tv;
    } else if (t !== "") {
      warnings.push({ line, message: "travel row has a t_s value; it is ignored." });
    }

    const row: RobotRow = {
      line,
      stroke: parsed.stroke!,
      i: parsed.i!,
      kind,
      x: parsed.x!,
      y: parsed.y!,
      z: parsed.z!,
      nx: parsed.nx!,
      ny: parsed.ny!,
      nz: parsed.nz!,
      speed: parsed.speed_mm_s!,
      t: time,
    };

    const len = Math.hypot(row.nx, row.ny, row.nz);
    if (Math.abs(len - 1) > UNIT_TOL) {
      errors.push({ line, message: `tool direction is not a unit vector (length ${len.toFixed(3)}).` });
      continue;
    }
    if (row.nz >= 0) {
      errors.push({ line, message: "tool direction must point down into the board (nz < 0)." });
      continue;
    }
    if (row.speed <= 0) {
      errors.push({ line, message: `speed must be positive, found ${row.speed}.` });
      continue;
    }
    if (kind === "draw" && row.z > 0) {
      warnings.push({ line, message: `draw row is above the board (z = ${row.z} mm); the pen would not touch.` });
    }
    rows.push(row);
  }

  if (rows.length === 0 && errors.length === 0) {
    errors.push({ line: 1, message: "The file has a header but no rows." });
  }
  return { rows, errors, warnings };
}

/** Write rows back in the pipeline's exact format (same columns, 4 decimals, empty t_s on travel). */
export function writeRobotCsv(rows: readonly RobotRow[]): string {
  const r4 = (v: number) => String(Math.round(v * 1e4) / 1e4);
  const body = rows.map((r) =>
    [r.stroke, r.i, r.kind, r4(r.x), r4(r.y), r4(r.z), r4(r.nx), r4(r.ny), r4(r.nz), r4(r.speed), r.t === null ? "" : r4(r.t)].join(","),
  );
  return [HEADER.join(","), ...body].join("\n") + "\n";
}
