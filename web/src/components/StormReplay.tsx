"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import type { FebData } from "@/lib/types";
import { useJson, useWidth } from "@/lib/useJson";
import { fmtDateTime, hoursToDate } from "@/lib/scale";
import { Earth3D, EXAG } from "./Earth3D";
import { FebChart } from "./FebChart";

const H_END = 13 * 24;      // replay from 3 Feb 18:00 to 16 Feb 18:00 UTC

export function StormReplay() {
  const { data, error } = useJson<FebData>("/data/feb2022.json");
  const [hour, setHour] = useState(124);         // 8 Feb 22:00 UTC: survivors have just appeared, lost satellites still in orbit
  const [playing, setPlaying] = useState(false);
  const [ref, width] = useWidth();
  const last = useRef<number | null>(null);

  useEffect(() => {
    if (!playing) { last.current = null; return; }
    let raf = 0;
    const step = (now: number) => {
      if (last.current != null) setHour((h) => { const n = h + ((now - last.current!) / 1000) * 3; return n >= H_END ? 0 : n; });  // 3 data-hours / s (Earth turns 45 deg per second)
      last.current = now; raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [playing]);

  const info = useMemo(() => {
    if (!data) return null;
    const idx = Math.floor((new Date(hoursToDate(data.t0, hour)).getTime() - new Date(data.kp.start).getTime()) / (3 * 3600_000));
    const kp = data.kp.kp[idx] ?? null;
    let tracked = 0, lostGone = 0;
    for (const s of data.sats) {
      if (s.t.length && hour >= s.t[0]) { tracked++; if (s.status === "lost" && hour > s.t[s.t.length - 1]) lostGone++; }
    }
    return { kp, tracked, lostGone };
  }, [data, hour]);

  if (error) return <p className="note">Could not load data: {error}</p>;
  if (!data || !info) return <div className="card" style={{ height: 480 }} aria-busy="true">Loading replay…</div>;
  const tNow = hoursToDate(data.t0, hour);

  return (
    <div ref={ref}>
      <Earth3D sats={data.sats} hour={hour} t0={data.t0} height={width < 560 ? 320 : 430} />
      <div className="row small" style={{ margin: ".6rem 0 .2rem", justifyContent: "space-between" }}>
        <strong>{fmtDateTime(tNow)}</strong>
        <span style={{ color: info.kp != null && info.kp >= 5 ? "var(--orange)" : "var(--text-2)" }}>
          Kp {info.kp != null ? info.kp.toFixed(1) : "n/a"}{info.kp != null && info.kp >= 5 ? " (storm: G1)" : ""}
        </span>
        <span className="muted">{info.tracked === 0 ? "no TLEs published yet" : `${info.tracked} tracked, ${info.lostGone} re-entered`}</span>
      </div>
      <div className="row" style={{ margin: ".3rem 0" }}>
        <button className="primary" onClick={() => setPlaying((p) => !p)} aria-label={playing ? "Pause replay" : "Play replay"} style={{ minWidth: 84, minHeight: 38 }}>{playing ? "Pause" : "Play"}</button>
        <input type="range" min={0} max={H_END} step={0.5} value={hour} onChange={(e) => { setHour(+e.target.value); setPlaying(false); }} aria-label="Time scrubber" />
      </div>
      <FebChart data={data} width={width} cursorH={hour} h1={H_END} />
      <div className="legend" style={{ marginTop: ".5rem" }}>
        <span><i style={{ background: "var(--orange)" }} />re-entered by 12 Feb (6 catalogued)</span>
        <span><i style={{ background: "var(--blue)" }} />survived (11)</span>
        <span><i style={{ background: "var(--storm)", height: 8, width: 8, borderRadius: 1 }} />Kp ≥ 5</span>
      </div>
      <p className="small muted" style={{ marginTop: ".6rem" }}>
        Land is Natural Earth; the Earth’s rotation and the day/night line are computed from the clock above. Orbit heights are exaggerated {EXAG}× so they are visible; markers spin for effect only. <strong>No public TLEs exist before 5 Feb 16:10 UTC</strong> (lost
        satellites) or 8 Feb 18:00 UTC (survivors), so earlier frames are empty because the data is, not because of a bug. About 32 of the ~38 lost
        satellites were never catalogued and are not shown.
      </p>
    </div>
  );
}
