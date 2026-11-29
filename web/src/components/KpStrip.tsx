import type { KpBlock } from "@/lib/types";
import { fmtDay, hoursToDate, lin, ticks } from "@/lib/scale";

/** Kp bar strip on a shared time axis. Bars with Kp >= 5 (NOAA G1+) are highlighted. */
export function KpStrip(props: {
  kp: KpBlock; t0: string; h0: number; h1: number; width: number; height?: number; left?: number; right?: number;
  cursorH?: number | null; showAxis?: boolean;
}) {
  const { kp, t0, h0, h1, width, height = 74, left = 44, right = 10, cursorH, showAxis = true } = props;
  const top = 6, bottom = showAxis ? 22 : 4;
  const X = lin(h0, h1, left, width - right), Y = lin(0, 9, height - bottom, top);
  const startH = (new Date(kp.start).getTime() - new Date(t0).getTime()) / 3600_000;
  const bw = Math.max(1, X(h0 + kp.step_h) - X(h0) - 0.5);
  const dayTicks: number[] = [];
  const first = Math.ceil(h0 / 24 / 1) * 24 - ((new Date(t0).getUTCHours()) % 24);
  const spanDays = (h1 - h0) / 24, every = spanDays > 24 ? 7 : spanDays > 10 ? 2 : 1;
  for (let h = first, i = 0; h <= h1; h += 24 * every, i++) if (h >= h0) dayTicks.push(h);
  return (
    <svg width={width} height={height} role="img" aria-label="Kp geomagnetic index strip" style={{ display: "block" }}>
      {[0, 5, 9].map((v) => (
        <g key={v}>
          <line x1={left} x2={width - right} y1={Y(v)} y2={Y(v)} stroke="var(--grid)" strokeDasharray={v === 5 ? "4 3" : undefined} />
          <text x={left - 6} y={Y(v) + 3} fill="var(--text-2)" fontSize="10" textAnchor="end">{v}</text>
        </g>
      ))}
      <text x={6} y={height / 2 - 4} fill="var(--text-2)" fontSize="10">Kp</text>
      {kp.kp.map((v, i) => {
        if (v == null) return null;
        const h = startH + i * kp.step_h;
        if (h + kp.step_h < h0 || h > h1) return null;
        return <rect key={i} x={X(h)} y={Y(v)} width={bw} height={Math.max(0, Y(0) - Y(v))} fill={v >= 5 ? "var(--storm)" : "#5b6b86"} />;
      })}
      {showAxis && dayTicks.map((h) => (
        <text key={h} x={X(h)} y={height - 6} fill="var(--text-2)" fontSize="10" textAnchor={X(h) > width - 26 ? "end" : "middle"}>{fmtDay(hoursToDate(t0, h))}</text>
      ))}
      {cursorH != null && cursorH >= h0 && cursorH <= h1 && <line x1={X(cursorH)} x2={X(cursorH)} y1={top} y2={height - bottom} stroke="var(--text)" strokeWidth="1.5" />}
    </svg>
  );
}
