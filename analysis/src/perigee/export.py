"""Phase 5: export compact, downsampled, precomputed JSON for the static web app.

Only DERIVED results are written (altitudes, predictions, errors, Kp). No raw TLEs.
Output goes to web/public/data/. Usage: python -m perigee.export
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DERIVED = ROOT / "analysis" / "data" / "derived"
CLEAN = ROOT / "analysis" / "data" / "cache" / "clean"
PRED = ROOT / "analysis" / "data" / "cache" / "predictions"
OUT = ROOT / "web" / "public" / "data"


def r(x, n=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def dump(obj, name):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    p.write_text(json.dumps(obj, separators=(",", ":")))
    print(f"  {name}: {p.stat().st_size/1024:.1f} KB")


def kp_block(case: str, start: str, end: str):
    kp = pd.read_csv(DERIVED / "space_weather_3h.csv", parse_dates=["time"])
    kp = kp[(kp.case == case) & (kp.time >= start) & (kp.time <= end)]
    return {"start": kp.time.iloc[0].strftime("%Y-%m-%dT%H:%M:%SZ"), "step_h": 3, "kp": [r(v, 2) for v in kp.Kp.values]}


def export_feb2022():
    df = pd.read_csv(CLEAN / "feb2022.csv", parse_dates=["epoch"])
    meta = pd.read_csv(DERIVED / "satlist_feb2022.csv")
    t0 = pd.Timestamp("2022-02-03 18:00")            # launch day; hours are measured from here
    truth_final = {51456: "2022-02-06", 51457: "2022-02-08", 51458: "2022-02-06", 51459: "2022-02-07", 51466: "2022-02-09", 51470: "2022-02-12"}
    sats = []
    for nid, g in df[df.use & ~df.f_outlier].groupby("NORAD_CAT_ID"):
        m = meta[meta.NORAD_CAT_ID == nid].iloc[0]
        g = g.sort_values("epoch")
        g = g[g.epoch >= "2022-02-03"]
        lost = nid in truth_final
        # thin survivors' 2-hourly TLEs to ~6-hourly; keep every TLE of the short-lived lost satellites
        if not lost:
            g = g.iloc[::3]
        sats.append({"id": int(nid), "designator": m.INTLDES, "status": "lost" if lost else "survived",
                     "decay": truth_final.get(int(nid)) or (str(m.DECAY)[:10] if pd.notna(m.DECAY) else None),
                     "inc": r(g.INCLINATION.median(), 2), "raan": r(g.RA_OF_ASC_NODE.iloc[0], 1),
                     "t": [r((e - t0).total_seconds() / 3600, 2) for e in g.epoch], "alt": [r(a, 1) for a in g.alt_km]})
    obj = {"t0": t0.strftime("%Y-%m-%dT%H:%M:%SZ"), "kp": kp_block("feb2022", "2022-02-02", "2022-02-20"),
           "note": "Altitudes are SGP4 mean altitudes from Space-Track TLEs. No TLEs exist before 5 Feb (lost) / 8 Feb (survivors).",
           "sats": sorted(sats, key=lambda s: s["id"])}
    dump(obj, "feb2022.json")


def export_may2024():
    metrics = pd.read_csv(DERIVED / "phase34_may2024_metrics.csv", low_memory=False)
    summ = json.loads((DERIVED / "phase4_summary.json").read_text())
    clean = pd.read_csv(CLEAN / "may2024.csv", parse_dates=["epoch"])
    meta = pd.read_csv(DERIVED / "satlist_may2024.csv").set_index("NORAD_CAT_ID")
    bands = pd.read_csv(PRED / "may2024_mc_bands.csv", parse_dates=["time"]) if (PRED / "may2024_mc_bands.csv").exists() else pd.DataFrame()
    t0 = pd.Timestamp("2024-05-01")
    w0, w1 = pd.Timestamp("2024-05-05"), pd.Timestamp("2024-06-11")
    grid = pd.date_range(w0, w1, freq="6h")
    gh = lambda ts: [r(((x - t0).total_seconds()) / 3600, 1) for x in ts]
    sats = []
    for nid, a in metrics[metrics.scenario == "actual"].groupby("NORAD_CAT_ID"):
        a = a.iloc[0]; m = meta.loc[nid]
        o = clean[(clean.NORAD_CAT_ID == nid) & clean.use & ~clean.f_outlier & (clean.epoch >= w0) & (clean.epoch <= w1)].sort_values("epoch")
        row = {"id": int(nid), "name": m.OBJECT_NAME, "band": m.band, "stratum": m.stratum, "bc": r(a.bc_m2_kg, 5), "alt0": r(a.alt0_km, 1),
               "decay": str(m.DECAY)[:10] if pd.notna(m.DECAY) else None, "decay_err_days": r(a.decay_err_days, 1) if "decay_err_days" in a else None,
               "t": gh(o.epoch), "obs": [r(v, 3) for v in o.alt_km], "tp": gh(grid)}
        for sc in ("actual", "persist", "recur27", "no_storm"):
            p = pd.read_csv(PRED / f"may2024_{nid}_{sc}.csv", parse_dates=["time"])
            y = np.interp(grid.as_unit("ns").asi8.astype(float), pd.DatetimeIndex(p.time).as_unit("ns").asi8.astype(float), p.alt_km, right=np.nan)
            y[grid > p.time.max()] = np.nan                # model ended (re-entry) before this time
            row[sc] = [r(v, 3) for v in y]
        b = bands[bands.NORAD_CAT_ID == nid] if len(bands) else bands
        if len(b):
            row["band_t"] = gh(b.time); row["band_lo"] = [r(v, 3) for v in b.p05]; row["band_hi"] = [r(v, 3) for v in b.p95]
        row["m"] = {k: r(a.get(k)) if k != "bc_rel_sigma" else r(a.get(k), 4) for k in
                    ("bc_rel_sigma", "fit_rms_km", "obs_storm_drop_km", "pred_storm_drop_km", "err_3d_km", "err_10d_km", "err_30d_km", "decay_err_days")}
        sats.append(row)
    emp = summ["empirical"]
    obj = {"t0": t0.strftime("%Y-%m-%dT%H:%M:%SZ"), "ref_h": 216, "storm_onset_h": 233, "kp": kp_block("may2024", "2024-05-04", "2024-06-12"),
           "emp": {"q10": r(emp["ratio_q10"], 3), "q90": r(emp["ratio_q90"], 3), "n": emp["n_ratio"], "horizon_days": 4}, "sats": sorted(sats, key=lambda s: (s["band"], s["id"]))}
    # NB: emp q's are obs/pred; the chart multiplies the predicted change since 10 May by them
    dump(obj, "may2024.json")


def export_results():
    summ = json.loads((DERIVED / "phase4_summary.json").read_text())
    feb = {k: pd.read_csv(DERIVED / f"feb2022_{k}.csv") for k in ("bc_fits", "bc_transfer", "scenario")}
    clean = lambda df: json.loads(df.to_json(orient="records", date_format="iso", double_precision=4))
    obj = {"headline": {}, "scenarios": summ["scenarios"], "empirical": summ["empirical"], "counts": summ["counts"],
           "feb": {"fits": clean(feb["bc_fits"]), "transfer": clean(feb["bc_transfer"]), "scenario": clean(feb["scenario"])}}
    dump(obj, "results.json")


if __name__ == "__main__":
    export_feb2022(); export_may2024(); export_results()
    total = sum(f.stat().st_size for f in OUT.glob("*.json"))
    print(f"TOTAL payload: {total/1024:.1f} KB ({total/1e6:.2f} MB)")
