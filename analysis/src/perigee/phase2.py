"""Phase 2: baseline model, May 2024 case.  Fit BC on 30 pre-storm days, predict through the storm
using the ACTUAL (observed) space-weather indices, compare with observed altitude and decay date.
Runs from cache. Usage: python -m perigee.phase2 [--versions 2.1 0]"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from perigee import orbitdecay as od
from perigee.spaceweather import MsisInputs

ROOT = Path(__file__).resolve().parents[3]
DERIVED = ROOT / "analysis" / "data" / "derived"
CLEAN = ROOT / "analysis" / "data" / "cache" / "clean" / "may2024.csv"
PRED_DIR = ROOT / "analysis" / "data" / "cache" / "predictions"

FIT_START, FIT_END = pd.Timestamp("2024-04-10"), pd.Timestamp("2024-05-10")
STORM_ONSET = pd.Timestamp("2024-05-10 17:00")       # sudden commencement ~16:36 UTC; Kp>=5 from ~15 UTC
HORIZON_END = pd.Timestamp("2024-12-31")             # end of downloaded TLE window
MANEUVER_KM = 0.5                                    # consecutive-TLE upward jump in a: treated as a manoeuvre
MIN_FIT_TLES = 15
BC_REL_SIGMA_MAX = 0.30                              # above this the BC is called "weakly constrained"
VERSIONS = {2.1: "msis21", 0: "nrlmsise00"}
RHO0_BSTAR = 0.15696615                               # kg/m^2/Earth-radius, B* reference density (cross-check only)


def secs(ts: pd.Series | pd.Timestamp, t0: pd.Timestamp):
    return (ts - t0).dt.total_seconds().values if hasattr(ts, "dt") else (ts - t0).total_seconds()


def first_upward_jump(df: pd.DataFrame, after: pd.Timestamp | None = None) -> pd.Timestamp | None:
    d = df.sort_values("epoch")
    if after is not None:
        d = d[d.epoch >= after]
    j = d.sma_km.diff() >= MANEUVER_KM
    return d.epoch[j].iloc[0] if j.any() else None


def classify_fit_window(w: pd.DataFrame) -> tuple[str, float, float]:
    """Returns (status, slope km/day, slope sigma). thrusting = upward jump OR no significant decline."""
    if len(w) < MIN_FIT_TLES:
        return "too_few_tles", np.nan, np.nan
    t = secs(w.epoch, w.epoch.iloc[0]) / 86400
    A = np.vstack([t, np.ones_like(t)]).T
    coef, res, *_ = np.linalg.lstsq(A, w.sma_km.values, rcond=None)
    resid = w.sma_km.values - A @ coef
    s2 = resid @ resid / max(len(t) - 2, 1)
    sig = np.sqrt(s2 / np.sum((t - t.mean()) ** 2))
    if first_upward_jump(w) is not None:
        return "thrusting_jump", coef[0], sig
    if coef[0] > -3 * sig:
        return "no_detectable_decay", coef[0], sig
    return "drag_like", coef[0], sig


def interp_obs(obs: pd.DataFrame, when: pd.Timestamp, max_gap_h=12.0):
    """Observed mean altitude at `when` by linear interpolation between neighbouring TLEs (NaN if neighbours > max_gap)."""
    e = obs.epoch
    before, after = obs[e <= when], obs[e >= when]
    if before.empty or after.empty:
        return np.nan
    b, a = before.iloc[-1], after.iloc[0]
    if (when - b.epoch).total_seconds() > max_gap_h * 3600 or (a.epoch - when).total_seconds() > max_gap_h * 3600:
        return np.nan
    if a.epoch == b.epoch:
        return b.alt_km
    f = (when - b.epoch) / (a.epoch - b.epoch)
    return float(b.alt_km + f * (a.alt_km - b.alt_km))


def run_sat(nid, g, meta_row, inputs, version, tag, rows_out, fit_rows):
    obs = g[g.use & ~g.f_outlier].sort_values("epoch").reset_index(drop=True)
    win = obs[(obs.epoch >= FIT_START) & (obs.epoch < FIT_END)]
    status, slope, slope_sig = classify_fit_window(win)
    base = dict(NORAD_CAT_ID=nid, name=meta_row.OBJECT_NAME, band=meta_row.band, stratum=meta_row.stratum,
                model=tag, fit_status=status, n_fit_tles=len(win), slope_km_day=slope, slope_sigma=slope_sig)
    if status != "drag_like":
        rows_out.append({**base, "predicted": False}); return
    inc = float(win.INCLINATION.median()); raan = float(win.RA_OF_ASC_NODE.iloc[0])
    decayed = pd.notna(meta_row.DECAY) and pd.Timestamp(meta_row.DECAY) <= HORIZON_END
    t_end = min(HORIZON_END, pd.Timestamp(meta_row.DECAY) + pd.Timedelta(days=10)) if decayed else HORIZON_END
    alt0 = float(win.alt_km.iloc[0])
    alts = np.arange(DECAY_FLOOR, alt0 + 6 + 8, 8.0)
    t0 = win.epoch.iloc[0].floor("h")
    t_tab = time.time()
    table = od.build_density_table(t0, t_end + pd.Timedelta(hours=3), alts, inc, raan, win.epoch.iloc[0], inputs, version=version)
    t_obs = secs(win.epoch, t0)
    fit = od.fit_bc(t_obs, win.sma_km.values, inc, table, bc_guess=0.01)
    ts, As, td = od.propagate(fit.a0_km, fit.bc, inc, table, t_obs[0], secs_ts(t_end, t0), out_step_s=3600.0)
    pred = pd.DataFrame({"time": t0 + pd.to_timedelta(ts, unit="s"), "alt_km": As - od.RE_KM})
    PRED_DIR.mkdir(parents=True, exist_ok=True)
    pred.to_csv(PRED_DIR / f"may2024_{nid}_{tag}.csv", index=False)

    pa = lambda when: float(np.interp((when - t0).total_seconds(), ts, As) - od.RE_KM) if (when - t0).total_seconds() <= ts[-1] else np.nan
    post = obs[obs.epoch >= FIT_END]
    t_man = first_upward_jump(obs, after=FIT_END)
    cmp_end = min([x for x in (t_man, obs.epoch.max()) if x is not None])
    row = {**base, "predicted": True, "bc_m2_kg": fit.bc, "bc_sigma": fit.bc_sigma, "bc_rel_sigma": fit.bc_sigma / fit.bc,
           "fit_rms_km": fit.rms_km, "inc_deg": inc, "alt0_km": alt0,
           "bc_from_bstar": 2 * win.BSTAR.mean() / RHO0_BSTAR,
           "constraint": "ok" if fit.bc_sigma / fit.bc <= BC_REL_SIGMA_MAX and fit.success else "weak",
           "post_storm_manoeuvre_at": t_man, "compare_until": cmp_end}
    for name, days in (("1d", 1), ("3d", 3), ("10d", 10), ("30d", 30)):
        when = STORM_ONSET + pd.Timedelta(days=days)
        o = interp_obs(obs, when) if when <= cmp_end else np.nan
        p = pa(when)
        row[f"obs_alt_{name}"], row[f"pred_alt_{name}"], row[f"err_{name}_km"] = o, p, (p - o) if not np.isnan(o) else np.nan
    w2 = post[(post.epoch <= min(cmp_end, STORM_ONSET + pd.Timedelta(days=30)))]
    if len(w2):
        e = np.array([pa(x) for x in w2.epoch]) - w2.alt_km.values
        row["rms_err_30d_km"] = float(np.sqrt(np.nanmean(e**2))); row["n_cmp_tles"] = len(w2)
    # storm-period drop: 10 May 00:00 -> 14 May 00:00
    a, b = pd.Timestamp("2024-05-10"), pd.Timestamp("2024-05-14")
    oa, ob = interp_obs(obs, a), interp_obs(obs, b)
    row["obs_storm_drop_km"] = oa - ob if cmp_end >= b else np.nan
    row["pred_storm_drop_km"] = pa(a) - pa(b)
    # decay
    row["obs_decay_date"] = meta_row.DECAY if decayed else None
    row["pred_decay_time"] = (t0 + pd.to_timedelta(td, unit="s")) if td is not None else pd.NaT
    row["model_ran_to"] = t_end
    if decayed and td is not None:
        row["decay_err_days"] = (row["pred_decay_time"] - (pd.Timestamp(meta_row.DECAY) + pd.Timedelta(hours=12))).total_seconds() / 86400
    row["seconds_table"] = round(time.time() - t_tab, 1)
    rows_out.append(row)
    fit_rows.append(row)


DECAY_FLOOR = 130.0


def secs_ts(t, t0):
    return (t - t0).total_seconds()


def main(versions=(2.1, 0)):
    df = pd.read_csv(CLEAN, parse_dates=["epoch"])
    meta = pd.read_csv(DERIVED / "satlist_may2024.csv").set_index("NORAD_CAT_ID")
    inputs = MsisInputs()
    rows, fits = [], []
    ids = sorted(df.NORAD_CAT_ID.unique())
    for v in versions:
        tag = VERSIONS[v]
        for k, nid in enumerate(ids, 1):
            m = meta.loc[nid]
            try:
                run_sat(nid, df[df.NORAD_CAT_ID == nid], m, inputs, v, tag, rows, fits)
            except Exception as e:  # never silent: record the failure
                rows.append(dict(NORAD_CAT_ID=nid, name=m.OBJECT_NAME, band=m.band, stratum=m.stratum, model=tag,
                                 fit_status="error", predicted=False, error=repr(e)[:200]))
            print(f"[{tag}] {k}/{len(ids)} {nid} -> {rows[-1].get('fit_status')} {rows[-1].get('constraint','')}", flush=True)
        pd.DataFrame(rows).to_csv(DERIVED / "phase2_may2024_metrics.csv", index=False)   # incremental save
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
