"use client";
import { useJson } from "@/lib/useJson";
import type { MayData } from "@/lib/types";

const f = (v: number | null | undefined, d = 2) => (v == null ? "n/a" : v.toFixed(d));

export function ResultsTable() {
  const { data } = useJson<MayData>("/data/may2024.json");
  if (!data) return <div className="card" aria-busy="true">Loading table…</div>;
  return (
    <div className="tablewrap" role="region" aria-label="Per-satellite results" tabIndex={0}>
      <table>
        <thead>
          <tr><th>Satellite</th><th>Band (km)</th><th>BC (m²/kg)</th><th>Storm drop obs (km)</th><th>Storm drop model (km)</th><th>Err +3 d (km)</th><th>Err +10 d (km)</th><th>Err +30 d (km)</th><th>Decay err (days)</th></tr>
        </thead>
        <tbody>
          {data.sats.map((s) => (
            <tr key={s.id}>
              <td>{s.name} <span className="muted">({s.id})</span></td><td>{s.band}</td><td>{s.bc.toFixed(4)}</td>
              <td>{f(s.m.obs_storm_drop_km)}</td><td>{f(s.m.pred_storm_drop_km)}</td>
              <td>{f(s.m.err_3d_km)}</td><td>{f(s.m.err_10d_km)}</td><td>{f(s.m.err_30d_km)}</td><td>{f(s.m.decay_err_days, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="small muted">Errors are model minus observed (negative = model too low / decays early). n/a = no observation within ±12 h, a post-storm manoeuvre, or no decay in the data window.</p>
    </div>
  );
}
