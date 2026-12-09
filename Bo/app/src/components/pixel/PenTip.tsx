/**
 * A square pen tip that runs along a recorded line, over and over, inside the line's own SVG:
 * the line reads as something drawn, not a picture. Hidden for reduced motion (CSS).
 */
export function PenTip({ d, size = 6, dur = 7, begin = 0 }: { d: string; size?: number; dur?: number; begin?: number }) {
  return (
    <rect className="pen-tip" x={-size / 2} y={-size / 2} width={size} height={size}>
      <animateMotion path={d} dur={`${dur}s`} begin={`${begin}s`} repeatCount="indefinite" calcMode="linear" />
    </rect>
  );
}
