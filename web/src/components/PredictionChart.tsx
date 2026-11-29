"use client";
import { useMemo, useState } from "react";
import type { MayData, MaySat } from "@/lib/types";
import { useJson, useWidth } from "@/lib/useJson";
import { fmtDay, hoursToDate, lin, path, ticks } from "@/lib/scale";
import { KpStrip } from "./KpStrip";

const H0 = 5 * 24, H1 = 40 * 24;                // plot 6 May .. 10 Jun (t0 = 1 May 00:00)

function at(t: number[], y: (number | null)[], h: number): number | null {
  if (!t.length || h < t[0] || h > t[t.length - 1]) return null;
  let lo = 0, hi = t.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (t[m] <= h) lo = m; else hi = m; }
  const a = y[lo], b = y[hi]; if (a == null || b == null) return null;
  const f = (h - t[lo]) / (t[hi] - t[lo] || 1); return a + f * (b - a);
}

export function PredictionChart() {
  const { data, error } = useJson<MayData>("/data/may2024.json");
  const [id, setId] = useState<number | null>(null);
  const [rel, setRel] = useState(true);
  const [ref, width] = useWidth();
  const sat: MaySat | null = useMemo(() => (data ? (data.sats.find((s) => s.id === id) ?? data.sats[0]) : null), [data, id]);

  if (error) return <p className="note">Could not load data: {error}</p>;
  if (!data || !sat) return <div className="card" style={{ height: 420 }} aria-busy="true">Loading…</div>;

  const hRef = data.ref_h;                       // 10 May 00:00: the baseline for "change since"
  const base = (t: number[], y: (number | null)[]) => (rel ? at(t, y, hRef) ?? 0 : 0);
  const series = {
    obs: sat.obs.map((v) => v as number | null), actual: sat.actual, persist: sat.persist, recur27: sat.recur27, no_storm: sat.no_storm,
  };
  const b = { obs: base(sat.t, series.obs), actual: base(sat.tp, series.actual), persist: base(sat.tp, series.persist), recur: base(sat.tp, series.recur27), ns: base(sat.tp, series.no_storm) };
  const sh = (y: (number | null)[], off: number) => y.map((v) => (v == null ? null : v - off));
  const obsY = sh(series.obs, b.obs), actY = sh(series.actual, b.actual), perY = sh(series.persist, b.persist), recY = sh(series.recur27, b.recur), nsY = sh(series.no_storm, b.ns);

  // empirical band on the *change* since the baseline (post-storm only)
  const emp = rel && data.emp ? { lo: [] as (number | null)[], hi: [] as (number | null)[] } : null;
  if (emp) sat.tp.forEach((h, i) => { const v = actY[i]; if (v == null || h < data.storm_onset_h) { emp.lo.push(v); emp.hi.push(v); } else { const a = v * data.emp.q10, c = v * data.emp.q90; emp.lo.push(Math.min(a, c)); emp.hi.push(Math.max(a, c)); } });
  const stat = sat.band_t && sat.band_lo && sat.band_hi ? { t: sat.band_t, lo: sat.band_lo.map((v) => v - b.actual), hi: sat.band_hi.map((v) => v - b.actual) } : null;

  const all: number[] = [];
  const add = (t: number[], y: (number | null)[]) => t.forEach((h, i) => { const v = y[i]; if (v != null && h >= H0 && h <= H1) all.push(v); });
  add(sat.t, obsY); add(sat.tp, actY); add(sat.tp, perY); add(sat.tp, nsY);
  if (emp) { add(sat.tp, emp.lo); add(sat.tp, emp.hi); }
  let lo = Math.min(...all), hi = Math.max(...all); const pad = (hi - lo) * 0.08 || 0.1; lo -= pad; hi += pad;

  const height = Math.max(260, Math.min(380, width * 0.55)), left = 52, right = 10, top = 8, bottom = 6;
  const X = lin(H0, H1, left, width - right), Y = lin(lo, hi, height - bottom, top);
  const bandPath = (t: number[], l: (number | null)[], h: (number | null)[]) => {
    const pts: [number, number][] = [], back: [number, number][] = [];
    t.forEach((x, i) => { if (l[i] != null && h[i] != null && x >= H0 && x <= H1) { pts.push([X(x), Y(l[i]!)]); back.push([X(x), Y(h[i]!)]); } });
    return pts.length ? "M" + pts.map((p) => p.join(",")).join("L") + "L" + back.reverse().map((p) => p.join(",")).join("L") + "Z" : "";
  };
  const days: number[] = []; for (let h = H0; h <= H1; h += 24 * 7) days.push(h);
  const m = sat.m;
  const f = (v: number | null | undefined, d = 2) => (v == null ? "n/a" : v.toFixed(d));

  return (
    <div ref={ref}>
      <div className="controls">
        <div className="field">
          <label className="small muted" htmlFor="satsel">Satellite</label>
          <div className="selectwrap">
            <select id="satsel" className="select" value={sat.id} onChange={(e) => setId(+e.target.value)}>
              {Array.from(new Set(data.sats.map((x) => x.band))).map((band) => (
                <optgroup key={band} label={`${band} km`}>
                  {data.sats.filter((x) => x.band === band).map((x) => <option key={x.id} value={x.id}>{x.name} · {x.id}</option>)}
                </optgroup>
              ))}
            </select>
          </div>
        </div>
        <div className="field">
          <span className="small muted" id="viewlabel">View</span>
          <div className="segmented" role="group" aria-labelledby="viewlabel">
            <button type="button" aria-pressed={rel} onClick={() => setRel(true)}>Change since 10 May</button>
            <button type="button" aria-pressed={!rel} onClick={() => setRel(false)}>Absolute altitude</button>
          </div>
        </div>
      </div>
      <svg width={width} height={height} role="img" aria-label={`Observed and predicted altitude of ${sat.name}`} style={{ display: "block" }}>
        {ticks(lo, hi, 5).map((v) => (
          <g key={v}><line x1={left} x2={width - right} y1={Y(v)} y2={Y(v)} stroke="var(--grid)" />
            <text x={left - 6} y={Y(v) + 3} fill="var(--text-2)" fontSize="10" textAnchor="end">{+v.toFixed(2)}</text></g>
        ))}
        <text x={6} y={12} fill="var(--text-2)" fontSize="10">{rel ? "Δ km" : "km"}</text>
        {days.map((h) => <line key={h} x1={X(h)} x2={X(h)} y1={top} y2={height - bottom} stroke="var(--grid)" strokeOpacity=".5" />)}
        <rect x={X(data.storm_onset_h)} y={top} width={Math.max(0, X(data.storm_onset_h + 72) - X(data.storm_onset_h))} height={height - top - bottom} fill="var(--storm)" opacity=".12" />
        {emp && <path d={bandPath(sat.tp, emp.lo, emp.hi)} fill="var(--orange)" opacity=".16" />}
        {stat && <path d={bandPath(stat.t, stat.lo, stat.hi)} fill="var(--orange)" opacity=".45" />}
        <path d={path(sat.tp, nsY, X, Y)} fill="none" stroke="#8a97ad" strokeWidth="1.5" strokeDasharray="2 3" />
        <path d={path(sat.tp, perY, X, Y)} fill="none" stroke="var(--aqua)" strokeWidth="1.6" strokeDasharray="6 4" />
        <path d={path(sat.tp, actY, X, Y)} fill="none" stroke="var(--orange)" strokeWidth="2" />
        {sat.t.map((h, i) => h >= H0 && h <= H1 && obsY[i] != null ? <circle key={i} cx={X(h)} cy={Y(obsY[i]!)} r="2.3" fill="var(--blue)" stroke="var(--bg)" strokeWidth="1" /> : null)}
      </svg>
      <KpStrip kp={data.kp} t0={data.t0} h0={H0} h1={H1} width={width} left={left} />
      <div className="legend" style={{ marginTop: ".5rem" }}>
        <span><i style={{ background: "var(--blue)", height: 8, width: 8, borderRadius: 4 }} />observed (TLE)</span>
        <span><i style={{ background: "var(--orange)" }} />model, actual indices</span>
        <span><i style={{ background: "var(--aqua)" }} />model, forecast (persistence)</span>
        <span><i style={{ background: "#8a97ad" }} />model, no storm</span>
        <span><i style={{ background: "var(--orange)", opacity: .45, height: 8 }} />fit band</span>
        <span><i style={{ background: "var(--orange)", opacity: .2, height: 8 }} />empirical 80% band</span>
      </div>
      <p className="small muted" style={{ marginTop: ".6rem" }}>
        Fitted ballistic coefficient {f(sat.bc, 4)} m²/kg (±{f(m.bc_rel_sigma != null ? m.bc_rel_sigma! * 100 : null, 1)}%).
        Altitude change over 10–14 May: observed {f(m.obs_storm_drop_km)} km, model {f(m.pred_storm_drop_km)} km.
        The narrow band is the statistical fit uncertainty; it is far smaller than the real error, which is why the wider empirical band
        (80% interval of observed ÷ predicted altitude change over 10–14 May, across {data.emp?.n} satellites) is also shown.
      </p>
    </div>
  );
}
