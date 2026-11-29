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


if __name__ == "__main__":
    export_feb2022()
