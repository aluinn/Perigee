"use client";
import { useJson, useWidth } from "@/lib/useJson";
import type { Results } from "@/lib/types";
import { ForecastBars } from "./ForecastBars";

const pct = (v: number | null | undefined) => (v == null ? "n/a" : `${v >= 1 ? "+" : "−"}${Math.abs((v - 1) * 100).toFixed(0)}%`);

export function HeadlineStats() {
  const { data } = useJson<Results>("/data/results.json");
  if (!data) return <div className="stats" aria-busy="true" />;
  const a = data.scenarios.actual, p = data.scenarios.persist, c = data.counts;
  return (
    <div className="stats">
      <div className="card stat"><b>{c.modelled} of {c.sampled}</b><span>May 2024 satellites could be modelled by drag alone; the rest thrust, show no measurable decay, or fail the fit-quality gate</span></div>
      <div className="card stat"><b>{pct(a.med_pred_over_obs_storm_drop)}</b><span>median model error in altitude lost 10–14 May, actual indices (IQR {pct(a.q25_pred_over_obs)} to {pct(a.q75_pred_over_obs)}, n={a.n_storm_drop})</span></div>
      <div className="card stat"><b>{pct(p.med_pred_over_obs_storm_drop)}</b><span>same, forecast mode (persistence): the storm is missed, so the loss is under-predicted</span></div>
      <div className="card stat"><b>{a.med_decay_err_days != null ? `${a.med_decay_err_days.toFixed(0)} d` : "n/a"}</b><span>median decay-date error over a 2–7 month horizon (n={a.n_decay}; {a.n_decay_censored} more were predicted to survive past 31 Dec)</span></div>
    </div>
  );
}

export function ForecastSection() {
  const { data } = useJson<Results>("/data/results.json");
  const [ref, w] = useWidth();
  if (!data) return <div className="card" aria-busy="true" />;
  const s = data.scenarios;
  const rows = [["actual", "Actual indices (hindsight)"], ["persist", "Forecast: persistence"], ["recur27", "Forecast: 27-day recurrence"], ["no_storm", "Counterfactual: no storm"]] as const;
  return (
    <div ref={ref}>
      <div className="tablewrap">
        <table>
          <thead><tr><th>Scenario</th><th>Storm drop, model ÷ observed (n={s.actual.n_storm_drop})</th><th>|Error| +3 d, 350–450 km band (km, n={s.actual.low_n_3d})</th><th>|Error| +10 d, 350–450 km band (km, n={s.actual.low_n_10d})</th></tr></thead>
          <tbody>{rows.map(([k, label]) => (
            <tr key={k}><td>{label}</td><td>{s[k].med_pred_over_obs_storm_drop?.toFixed(2)}</td><td>{s[k].low_med_abs_err_3d_km?.toFixed(2)}</td><td>{s[k].low_med_abs_err_10d_km?.toFixed(2)}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <p className="small muted" style={{ marginTop: ".6rem" }}>1.00 would be a perfect storm response. The 350–450 km band is shown separately because the storm signal there is metres-to-kilometres, while higher satellites move by centimetres.</p>
      <div style={{ marginTop: ".8rem" }}><ForecastBars results={data} width={w} /></div>
    </div>
  );
}
