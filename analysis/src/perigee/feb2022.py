"""Feb 2022 Starlink Group 4-7: what can (and cannot) be recovered from public data.

No pre-storm TLEs exist for this batch (first TLE 5 Feb 16:10 UTC for lost satellites), so a
genuine pre-storm BC fit is impossible. We therefore do three clearly-labelled things:
  1. POST-HOC effective BC per lost satellite from its own (few) TLEs  [a fit, not a prediction]
  2. BC TRANSFER: BC from the best-sampled satellite (51470) applied to the others from their
     first TLE; compare predicted vs recorded re-entry time (TIP / decay message)
  3. SCENARIO: storm vs no-storm for a satellite released at an ASSUMED 210 km (published figure,
     not verified from data in this project), over a range of BC values
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from perigee import orbitdecay as od
from perigee.spacetrack import SpaceTrack
from perigee.spaceweather import MsisInputs

ROOT = od.CACHE.parents[3]
DERIVED = ROOT / "analysis" / "data" / "derived"
CLEAN = ROOT / "analysis" / "data" / "cache" / "clean" / "feb2022.csv"
LOST = [51456, 51457, 51458, 51459, 51466, 51470]
RELEASE = pd.Timestamp("2022-02-03 18:13")        # Falcon 9 launch ~18:13 UTC (public record; used for scenario only)
ASSUMED_RELEASE_ALT_KM = 210.0                    # SpaceX statement of the insertion altitude; NOT verified here
MONO_TOL_KM = 0.5
MIN_FIT_TLES = 6
GATE_RMS_KM = 2.0                                 # reject fits whose residuals are far above TLE noise


def monotone_filter(g: pd.DataFrame):
    """Backward monotone filter for a DECAYING object: working from the last TLE to the first, a TLE is kept
    only if its sma is >= the next kept (later) TLE's sma minus MONO_TOL_KM. Drops TLEs that sit lower than
    what came after them (unphysical for pure decay). Every dropped TLE is logged, never silent."""
    rows = list(g.sort_values("epoch").itertuples())
    kept, log = [], []
    for r in reversed(rows):
        if kept and r.sma_km < kept[-1].sma_km - MONO_TOL_KM:
            log.append({"NORAD_CAT_ID": r.NORAD_CAT_ID, "epoch": r.epoch, "alt_km": r.alt_km,
                        "reason": f"sma lower than a later TLE by > {MONO_TOL_KM} km (unphysical for decay)"})
        else:
            kept.append(r)
    return pd.DataFrame(list(reversed(kept))), pd.DataFrame(log)


def decay_truth(st: SpaceTrack) -> pd.DataFrame:
    d = pd.DataFrame(st.query("class/decay/NORAD_CAT_ID/" + ",".join(map(str, LOST)) + "/format/json"))
    d["NORAD_CAT_ID"] = d.NORAD_CAT_ID.astype(int)
    rows = []
    for n in LOST:
        x = d[d.NORAD_CAT_ID == n]
        tip = x[x.SOURCE == "TIP_msg"].sort_values("MSG_EPOCH")
        fin = x[x.SOURCE == "decay_msg"]
        rows.append({"NORAD_CAT_ID": n, "tip_last_decay_pred": pd.Timestamp(tip.DECAY_EPOCH.iloc[-1]) if len(tip) else pd.NaT,
                     "final_decay_date": pd.Timestamp(fin.DECAY_EPOCH.iloc[0][:10]) if len(fin) else pd.NaT})
    return pd.DataFrame(rows).set_index("NORAD_CAT_ID")


def table_for(inputs, t0, t1, g, alts):
    return od.build_density_table(t0, t1, alts, float(g.INCLINATION.median()), float(g.RA_OF_ASC_NODE.iloc[0]),
                                  g.epoch.iloc[0], inputs, version=2.1)


def main():
    df = pd.read_csv(CLEAN, parse_dates=["epoch"])
    truth = decay_truth(SpaceTrack())
    base = MsisInputs()
    alts = np.arange(120.0, 330.0, 4.0)
    fits, excl, trans = [], [], []
    tabs, kept = {}, {}
    for n in LOST:
        g, log = monotone_filter(df[(df.NORAD_CAT_ID == n) & df.use])
        excl.append(log); kept[n] = g
        t0 = g.epoch.iloc[0].floor("h"); t1 = g.epoch.max().ceil("D") + pd.Timedelta(days=2)
        tabs[n] = table_for(base, t0, t1, g, alts)
        g = g[g.alt_km > 140]                      # below ~140 km SGP4 mean elements are unreliable
        if len(g) < MIN_FIT_TLES:
            fits.append({"NORAD_CAT_ID": n, "n_tles_used": len(g), "note": f"<{MIN_FIT_TLES} usable TLEs: no fit"}); continue
        t_obs = (g.epoch - t0).dt.total_seconds().values
        f = od.fit_bc(t_obs, g.sma_km.values, float(g.INCLINATION.median()), tabs[n], bc_guess=0.02)
        ok = f.rms_km <= GATE_RMS_KM
        fits.append({"NORAD_CAT_ID": n, "n_tles_used": len(g), "bc_m2_kg": f.bc if ok else np.nan, "bc_sigma": f.bc_sigma if ok else np.nan, "fit_rms_km": f.rms_km,
                     "first_tle": g.epoch.iloc[0], "first_alt_km": g.alt_km.iloc[0], "last_tle": g.epoch.iloc[-1],
                     "dof": len(g) - 2, "note": "post-hoc fit (not a prediction)" if ok else f"REJECTED: fit RMS {f.rms_km:.0f} km > {GATE_RMS_KM} km gate (TLEs inconsistent with drag-only decay)"})
    fits = pd.DataFrame(fits).set_index("NORAD_CAT_ID")
    pd.concat(excl).to_csv(DERIVED / "feb2022_excluded_tles.csv", index=False)

    # 2. BC transfer from 51470 (25 TLEs, the best-sampled)
    ref = fits.loc[51470]
    for n in LOST:
        g = kept[n]; g = g[g.alt_km > 140]
        t0 = g.epoch.iloc[0].floor("h")
        ts, As, td = od.propagate(g.sma_km.iloc[0], ref.bc_m2_kg, float(g.INCLINATION.median()), tabs[n], 0.0,
                                  (truth.loc[n].final_decay_date + pd.Timedelta(days=4) - t0).total_seconds())
        pred = t0 + pd.to_timedelta(td, unit="s") if td is not None else pd.NaT
        trans.append({"NORAD_CAT_ID": n, "start_tle": g.epoch.iloc[0], "start_alt_km": g.alt_km.iloc[0], "bc_used": ref.bc_m2_kg,
                      "pred_decay_time": pred, "tip_last_pred": truth.loc[n].tip_last_decay_pred, "final_decay_date": truth.loc[n].final_decay_date,
                      "err_vs_tip_h": (pred - truth.loc[n].tip_last_decay_pred).total_seconds() / 3600 if pd.notna(pred) and pd.notna(truth.loc[n].tip_last_decay_pred) else np.nan,
                      "is_reference_sat": n == 51470})
    trans = pd.DataFrame(trans)

    # 3. storm vs no-storm scenario from the assumed release altitude
    scen = []
    g0 = kept[51470]
    t0 = RELEASE.floor("h"); t1 = pd.Timestamp("2022-02-20")
    inc = float(g0.INCLINATION.median()); raan = float(g0.RA_OF_ASC_NODE.iloc[0])
    quiet = base.with_storm_removed("2022-02-03", "2022-02-12", cap_ap=15.0)
    tab = {k: od.build_density_table(t0, t1, alts, inc, raan, g0.epoch.iloc[0], inp, version=2.1) for k, inp in (("actual", base), ("no_storm", quiet))}
    bcs = sorted(set(float(x) for x in fits.bc_m2_kg.dropna()))
    for bc in bcs:
        for k in ("actual", "no_storm"):
            ts, As, td = od.propagate(ASSUMED_RELEASE_ALT_KM + od.RE_KM, bc, inc, tab[k], 0.0, (t1 - t0).total_seconds(), out_step_s=3600)
            pa = lambda days: float(np.interp(days * 86400, ts, As) - od.RE_KM) if days * 86400 <= ts[-1] else np.nan
            scen.append({"bc_m2_kg": bc, "indices": k, "alt_after_1d": pa(1), "alt_after_2d": pa(2), "alt_after_3d": pa(3),
                         "alt_after_5d": pa(5), "decay_time": (t0 + pd.to_timedelta(td, unit="s")) if td is not None else pd.NaT})
    scen = pd.DataFrame(scen)
    fits.reset_index().to_csv(DERIVED / "feb2022_bc_fits.csv", index=False)
    trans.to_csv(DERIVED / "feb2022_bc_transfer.csv", index=False)
    scen.to_csv(DERIVED / "feb2022_scenario.csv", index=False)
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(fits.to_string()); print(); print(trans.to_string()); print(); print(scen.to_string())


if __name__ == "__main__":
    main()
