import { closest, forward, inverse, type Joints } from "./kinematics";
import { maxDiff } from "./math";
import { UR_MODELS } from "./models";

// deterministic pseudo-random joints (no Math.random: a failing case must be repeatable)
function* joints(seed: number): Generator<Joints> {
  let s = seed;
  const r = () => ((s = (s * 1103515245 + 12345) % 2 ** 31) / 2 ** 31) * 2 * Math.PI - Math.PI;
  for (;;) yield [r(), r(), r(), r(), r(), r()];
}

describe.each(Object.values(UR_MODELS))("$id kinematics", (model) => {
  it("every IK solution reproduces the pose (FK ∘ IK = identity)", () => {
    const gen = joints(7);
    for (let n = 0; n < 200; n++) {
      const q = gen.next().value as Joints;
      const T = forward(model, q);
      const sols = inverse(model, T);
      expect(sols.length).toBeGreaterThan(0);
      for (const s of sols) {
        if (s.wristMargin < 1e-3) continue; // θ6 is free at the singularity
        expect(maxDiff(forward(model, s.q), T)).toBeLessThan(1e-6);
      }
    }
  });

  it("finds the original configuration among the solutions", () => {
    const gen = joints(99);
    for (let n = 0; n < 100; n++) {
      const q = gen.next().value as Joints;
      const sols = inverse(model, forward(model, q));
      const pick = closest(sols, q);
      expect(pick).not.toBeNull();
      pick!.q.forEach((v, k) => expect(Math.abs(v - q[k]!)).toBeLessThan(1e-5));
    }
  });

  it("gives up on a pose beyond reach", () => {
    const far = [1, 0, 0, 3 * model.reach, 0, 1, 0, 0, 0, 0, 1, 0.2, 0, 0, 0, 1];
    expect(inverse(model, far)).toEqual([]);
  });
});
