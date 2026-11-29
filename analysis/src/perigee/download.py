"""Download (and cache) TLE history + decay messages for the case-study satellites."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from perigee.spacetrack import SpaceTrack

DERIVED = Path(__file__).resolve().parents[2] / "data" / "derived"
FIELDS = ("NORAD_CAT_ID,OBJECT_NAME,OBJECT_ID,EPOCH,MEAN_MOTION,ECCENTRICITY,INCLINATION,"
          "RA_OF_ASC_NODE,ARG_OF_PERICENTER,MEAN_ANOMALY,BSTAR,MEAN_MOTION_DOT,MEAN_MOTION_DDOT,"
          "SEMIMAJOR_AXIS,PERIOD,APOAPSIS,PERIAPSIS,REV_AT_EPOCH,EPHEMERIS_TYPE,CLASSIFICATION_TYPE,"
          "ELEMENT_SET_NO,CREATION_DATE,TLE_LINE0,TLE_LINE1,TLE_LINE2")

WINDOWS = {
    "feb2022": ("satlist_feb2022.csv", "2022-01-30", "2022-03-15"),
    "may2024": ("satlist_may2024.csv", "2024-04-01", "2024-12-31"),
}


def main() -> None:
    st = SpaceTrack()
    summary = []
    for case, (csv, start, end) in WINDOWS.items():
        ids = sorted(pd.read_csv(DERIVED / csv)["NORAD_CAT_ID"].astype(int))
        print(f"[{case}] {len(ids)} satellites, {start} -> {end}", flush=True)
        for i, nid in enumerate(ids, 1):
            rows = st.query(
                f"class/gp_history/NORAD_CAT_ID/{nid}/EPOCH/{start}--{end}/"
                f"orderby/EPOCH asc/predicates/{FIELDS}/format/json"
            )
            summary.append({"case": case, "NORAD_CAT_ID": nid, "n_tles": len(rows)})
            print(f"  {i}/{len(ids)} {nid}: {len(rows)} TLEs", flush=True)
        idl = ",".join(map(str, ids))
        dec = st.query(f"class/decay/NORAD_CAT_ID/{idl}/format/json")
        print(f"[{case}] decay messages: {len(dec)}", flush=True)
        summary.append({"case": case, "NORAD_CAT_ID": -1, "n_tles": len(dec)})
    pd.DataFrame(summary).to_csv(DERIVED / "download_summary.csv", index=False)
    print("DONE", flush=True)


if __name__ == "__main__":
    sys.exit(main())
