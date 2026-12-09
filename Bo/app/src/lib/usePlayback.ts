import { useCallback, useEffect, useRef, useState } from "react";

/** One play head for every view of a project: the hand replay and the robot share it. */
export function usePlayback(duration: number) {
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [rate, setRate] = useState(1);
  const last = useRef<number | null>(null);

  useEffect(() => {
    if (!playing) return;
    let id = 0;
    const tick = (now: number) => {
      const dt = last.current === null ? 0 : (now - last.current) / 1000;
      last.current = now;
      setTime((t) => {
        const next = t + dt * rate;
        if (next >= duration) {
          setPlaying(false);
          return duration;
        }
        return next;
      });
      id = requestAnimationFrame(tick);
    };
    id = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(id);
      last.current = null;
    };
  }, [playing, rate, duration]);

  const toggle = useCallback(() => {
    setPlaying((p) => {
      if (!p) setTime((t) => (t >= duration ? 0 : t));
      return !p;
    });
  }, [duration]);

  const seek = useCallback((t: number) => setTime(Math.min(duration, Math.max(0, t))), [duration]);

  return { time, playing, rate, setRate, toggle, seek };
}
