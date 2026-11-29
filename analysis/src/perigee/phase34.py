"""Phases 2-4 core run for May 2024 (MSIS 2.1):
  * fit BC on 10 Apr - 10 May (pre-storm), quality-gate the fit
  * propagate under 4 scenarios: actual indices, persistence forecast, 27-day-recurrence forecast,
    and a 'no storm' counterfactual (ap capped at 15 during 10-20 May)
  * Monte Carlo over the BC/a0 fit covariance (statistical band only)
Runs from cache. Usage: python -m perigee.phase34"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from perigee import orbitdecay as od
from perigee.phase2 import (CLEAN, DERIVED, FIT_END, FIT_START, HORIZON_END, PRED_DIR, STORM_ONSET, classify_fit_window,
                            first_upward_jump, interp_obs, secs, DECAY_FLOOR)
from perigee.spaceweather import MsisInputs

ISSUE = FIT_END                                  # forecasts are issued at 10 May 00:00 UTC, before the storm
SCENARIOS = ("actual", "persist", "recur27", "no_storm")
GATE_RMS_KM, GATE_BC_MAX, GATE_REL_SIGMA = 0.5, 0.5, 0.30    # fit-quality gate (fixed before looking at errors)
N_MC = 24


def scenario_inputs(base: MsisInputs, name: str) -> MsisInputs:
    if name == "actual":
        return base
    if name in ("persist", "recur27"):
        return base.with_forecast(ISSUE, name)
    if name == "no_storm":
        return base.with_storm_removed("2024-05-10", "2024-05-20", cap_ap=15.0)
    raise ValueError(name)


def metrics(obs, ts, As, td, t0, meta_row, t_end):
    pa = lambda when: float(np.interp((when - t0).total_seconds(), ts, As) - od.RE_KM) if (when - t0).total_seconds() <= ts[-1] else np.nan
    t_man = first_upward_jump(obs, after=FIT_END)
    cmp_end = min([x for x in (t_man, obs.epoch.max()) if x is not None])
    row = {"post_storm_manoeuvre_at": t_man, "compare_until": cmp_end}
    for name, days in (("1d", 1), ("3d", 3), ("10d", 10), ("30d", 30)):
        when = STORM_ONSET + pd.Timedelta(days=days)
        o = interp_obs(obs, when) if when <= cmp_end else np.nan
        p = pa(when)
        row[f"obs_alt_{name}"], row[f"pred_alt_{name}"] = o, p
        row[f"err_{name}_km"] = (p - o) if not np.isnan(o) else np.nan
    post = obs[(obs.epoch >= FIT_END) & (obs.epoch <= min(cmp_end, STORM_ONSET + pd.Timedelta(days=30)))]
    if len(post):
        e = np.array([pa(x) for x in post.epoch]) - post.alt_km.values
        row["rms_err_30d_km"], row["n_cmp_tles"] = float(np.sqrt(np.nanmean(e**2))), len(post)
    a, b = pd.Timestamp("2024-05-10"), pd.Timestamp("2024-05-14")
    oa, ob = interp_obs(obs, a), interp_obs(obs, b)
    row["obs_storm_drop_km"] = (oa - ob) if cmp_end >= b else np.nan
    row["pred_storm_drop_km"] = pa(a) - pa(b)
    decayed = pd.notna(meta_row.DECAY) and pd.Timestamp(meta_row.DECAY) <= HORIZON_END
    row["obs_decay_date"] = meta_row.DECAY if decayed else None
    row["pred_decay_time"] = (t0 + pd.to_timedelta(td, unit="s")) if td is not None else pd.NaT
    row["model_ran_to"] = t_end
    if decayed and td is not None:
        row["decay_err_days"] = (row["pred_decay_time"] - (pd.Timestamp(meta_row.DECAY) + pd.Timedelta(hours=12))).total_seconds() / 86400
    row["decay_censored"] = bool(decayed and td is None)       # observed decay but model still aloft at horizon
    return row


def run_sat(nid, g, m, base, out_rows, band_rows):
    obs = g[g.use & ~g.f_outlier].sort_values("epoch").reset_index(drop=True)
    win = obs[(obs.epoch >= FIT_START) & (obs.epoch < FIT_END)]
    status, slope, slope_sig = classify_fit_window(win)
    info = dict(NORAD_CAT_ID=nid, name=m.OBJECT_NAME, band=m.band, stratum=m.stratum, fit_status=status,
                n_fit_tles=len(win), slope_km_day=slope)
    if status != "drag_like":
        out_rows.append({**info, "scenario": "-", "gate": "not_modelled"}); return
    inc, raan = float(win.INCLINATION.median()), float(win.RA_OF_ASC_NODE.iloc[0])
    decayed = pd.notna(m.DECAY) and pd.Timestamp(m.DECAY) <= HORIZON_END
    t_end = min(HORIZON_END, pd.Timestamp(m.DECAY) + pd.Timedelta(days=10)) if decayed else HORIZON_END
    alt0 = float(win.alt_km.iloc[0]); t0 = win.epoch.iloc[0].floor("h")
    alts = np.arange(DECAY_FLOOR, alt0 + 14, 8.0)
    build = lambda inp: od.build_density_table(t0, t_end + pd.Timedelta(hours=3), alts, inc, raan, win.epoch.iloc[0], inp, version=2.1)
    tab = {"actual": build(base)}
    t_obs = secs(win.epoch, t0)
    fit = od.fit_bc(t_obs, win.sma_km.values, inc, tab["actual"], bc_guess=0.01)
    rel = fit.bc_sigma / fit.bc
    gate = "pass" if (fit.rms_km <= GATE_RMS_KM and fit.bc < GATE_BC_MAX and rel <= GATE_REL_SIGMA and fit.success) else "fail"
    fitinfo = dict(bc_m2_kg=fit.bc, bc_sigma=fit.bc_sigma, bc_rel_sigma=rel, fit_rms_km=fit.rms_km, inc_deg=inc,
                   alt0_km=alt0, gate=gate, bc_from_bstar=2 * win.BSTAR.mean() / 0.15696615)
    if gate == "fail":
        out_rows.append({**info, **fitinfo, "scenario": "-"}); return
    t1 = secs_ts(t_end, t0)
    for sc in SCENARIOS:
        if sc not in tab:
            tab[sc] = build(scenario_inputs(base, sc))
        ts, As, td = od.propagate(fit.a0_km, fit.bc, inc, tab[sc], t_obs[0], t1, out_step_s=3600.0)
        PRED_DIR.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"time": t0 + pd.to_timedelta(ts, unit="s"), "alt_km": As - od.RE_KM}).to_csv(PRED_DIR / f"may2024_{nid}_{sc}.csv", index=False)
        out_rows.append({**info, **fitinfo, "scenario": sc, **metrics(obs, ts, As, td, t0, m, t_end)})
    # Monte Carlo over the (BC, a0) covariance: statistical uncertainty only
    if fit.cov is not None:
        rng = np.random.default_rng(nid)
        draws = rng.multivariate_normal([fit.bc, fit.a0_km], fit.cov, size=N_MC)
        grid = pd.date_range(STORM_ONSET - pd.Timedelta(days=3), min(t_end, STORM_ONSET + pd.Timedelta(days=30)), freq="6h")
        rows, tds = [], []
        for bc, a0 in draws:
            ts, As, td = od.propagate(a0, max(bc, 1e-5), inc, tab["actual"], t_obs[0], t1, out_step_s=3600.0)
            rows.append(np.interp((grid - t0).total_seconds(), ts, As, right=np.nan) - od.RE_KM)
            tds.append(np.nan if td is None else td)
        rows = np.array(rows)
        band_rows.append(pd.DataFrame({"NORAD_CAT_ID": nid, "time": grid, "p05": np.nanpercentile(rows, 5, axis=0),
                                       "p50": np.nanpercentile(rows, 50, axis=0), "p95": np.nanpercentile(rows, 95, axis=0)}))
        out_rows[-4]["mc_decay_sigma_days"] = float(np.nanstd(tds) / 86400) if np.isfinite(tds).any() else np.nan


def secs_ts(t, t0):
    return (t - t0).total_seconds()


def main():
    df = pd.read_csv(CLEAN, parse_dates=["epoch"])
    meta = pd.read_csv(DERIVED / "satlist_may2024.csv").set_index("NORAD_CAT_ID")
    base = MsisInputs()
    out_rows, bands = [], []
    ids = sorted(df.NORAD_CAT_ID.unique())
    t_all = time.time()
    for k, nid in enumerate(ids, 1):
        t = time.time()
        try:
            run_sat(nid, df[df.NORAD_CAT_ID == nid], meta.loc[nid], base, out_rows, bands)
        except Exception as e:
            out_rows.append(dict(NORAD_CAT_ID=nid, name=meta.loc[nid].OBJECT_NAME, scenario="-", gate="error", error=repr(e)[:200]))
        last = out_rows[-1]
        print(f"{k}/{len(ids)} {nid} gate={last.get('gate')} fit={last.get('fit_status')} {time.time()-t:.0f}s (total {time.time()-t_all:.0f}s)", flush=True)
        pd.DataFrame(out_rows).to_csv(DERIVED / "phase34_may2024_metrics.csv", index=False)
    if bands:
        pd.concat(bands).to_csv(PRED_DIR / "may2024_mc_bands.csv", index=False)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
