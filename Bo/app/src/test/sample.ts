import { readFileSync } from "node:fs";
import { resolve } from "node:path";

/**
 * The team's own pipeline output (copied from repo_tmp/stroke_capture/pipeline/examples/house).
 * Paths are from the app folder, where vitest runs (import.meta.url is http:// under jsdom).
 */
const sample = (name: string) => readFileSync(resolve(process.cwd(), "src/test/fixtures", name), "utf8");
export const houseB = () => sample("house_B_model_robot.csv");
export const houseA = () => sample("house_A_path_only_robot.csv");
