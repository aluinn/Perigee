import type { FebData } from "@/lib/types";
import { fmtDay, hoursToDate, lin, path, ticks } from "@/lib/scale";
import { KpStrip } from "./KpStrip";

/** Altitude vs time for the Feb 2022 batch, with a Kp strip underneath on the same time axis. */
export function FebChart({ data, width, cursorH, h1 }: { data: FebData; width: number; cursorH: number | null; h1: number }) {
  const h0 = 0, height = Math.max(220, Math.min(320, width * 0.5));
  const left = 44, right = 10, top = 8, bottom = 6;
  const X = lin(h0, h1, left, width - right), Y = lin(100, 450, height - bottom, top);
  const days = [] as number[]; for (let h = 6; h <= h1; h += 24) days.push(h);   // t0 = 18:00 UTC; +6 h = midnight
  return (
    <div>
      <svg width={width} height={height} role="img" aria-label="Altitude of each Starlink satellite versus time" style={{ display: "block" }}>
        {ticks(100, 450, 5).map((v) => (
          <g key={v}>
            <line x1={left} x2={width - right} y1={Y(v)} y2={Y(v)} stroke="var(--grid)" />
            <text x={left - 6} y={Y(v) + 3} fill="var(--text-2)" fontSize="10" textAnchor="end">{v}</text>
          </g>
        ))}
        <text x={6} y={12} fill="var(--text-2)" fontSize="10">km</text>
        {days.map((h) => <line key={h} x1={X(h)} x2={X(h)} y1={top} y2={height - bottom} stroke="var(--grid)" strokeOpacity=".5" />)}
        {data.sats.map((s) => (
          <path key={s.id} d={path(s.t, s.alt, X, Y)} fill="none" stroke={s.status === "lost" ? "var(--orange)" : "var(--blue)"}
            strokeWidth={s.status === "lost" ? 1.8 : 1.2} strokeOpacity={s.status === "lost" ? 0.95 : 0.7} strokeLinejoin="round" />
        ))}
        {cursorH != null && <line x1={X(cursorH)} x2={X(cursorH)} y1={top} y2={height - bottom} stroke="var(--text)" strokeWidth="1.5" />}
      </svg>
      <KpStrip kp={data.kp} t0={data.t0} h0={h0} h1={h1} width={width} cursorH={cursorH} />
    </div>
  );
}
