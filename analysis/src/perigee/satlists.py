"""Build the satellite lists for the two case studies from the SATCAT."""
from __future__ import annotations

import pandas as pd

from perigee.spacetrack import SpaceTrack


def feb2022_batch(st: SpaceTrack) -> pd.DataFrame:
    """Every catalogued object launched on 2022-02-03 (no name filter, so we
    see exactly what the SATCAT holds, including rocket bodies/debris)."""
    rows = st.query(
        "class/satcat/LAUNCH/2022-02-03/orderby/NORAD_CAT_ID asc/format/json"
    )
    return pd.DataFrame(rows)


MU_KM3_S2 = 398600.4418  # Earth's gravitational parameter (WGS-72 value is 398600.8; difference is negligible here)
R_EARTH_KM = 6378.137

# --- May 2024 sample: the written selection rule (also saved with the CSV) ---
MAY2024_RULE = {
    "snapshot_window_utc": "2024-05-08 to 2024-05-09 (the two days before the storm)",
    "pool": "SATCAT OBJECT_TYPE=PAYLOAD with a TLE in the window, mean motion 14.8-16.0 rev/day",
    "exclusions": "eccentricity > 0.01 (altitude ill-defined); launched in 2024 (too new, still orbit-raising)",
    "altitude": "mean altitude = a - 6378.137 km, a from mean motion (Kepler's 3rd law), latest TLE in window",
    "bands_km": [[350, 450], [450, 550], [550, 650]],
    "strata": "Starlink vs non-Starlink (Starlinks manoeuvre constantly; other payloads mostly do not)",
    "draw": "up to 10 per band per stratum, random.Random(20240510) over NORAD ID sorted ascending",
}


def may2024_sample(st: SpaceTrack, n_per_cell: int = 10, seed: int = 20240510) -> tuple[pd.DataFrame, pd.DataFrame]:
    import random

    import numpy as np

    rows = st.query(
        "class/gp_history/EPOCH/2024-05-08--2024-05-09/MEAN_MOTION/14.8--16.0/"
        "OBJECT_TYPE/PAYLOAD/orderby/NORAD_CAT_ID asc/predicates/NORAD_CAT_ID,"
        "OBJECT_NAME,OBJECT_ID,EPOCH,MEAN_MOTION,INCLINATION,ECCENTRICITY,BSTAR,"
        "OBJECT_TYPE/format/json"
    )
    gp = pd.DataFrame(rows).drop_duplicates()
    for c in ("MEAN_MOTION", "INCLINATION", "ECCENTRICITY", "BSTAR"):
        gp[c] = gp[c].astype(float)
    gp["NORAD_CAT_ID"] = gp["NORAD_CAT_ID"].astype(int)
    gp = gp.sort_values("EPOCH").groupby("NORAD_CAT_ID", as_index=False).last()
    n_rad = gp["MEAN_MOTION"] * 2 * np.pi / 86400.0
    gp["alt_km"] = (MU_KM3_S2 / n_rad**2) ** (1 / 3) - R_EARTH_KM
    gp["is_starlink"] = gp["OBJECT_NAME"].str.upper().str.startswith("STARLINK")
    gp["launch_year"] = gp["OBJECT_ID"].str[:4].astype(int)

    log = []
    def drop(mask, reason):
        for _, r in gp[mask].iterrows():
            log.append({"NORAD_CAT_ID": r.NORAD_CAT_ID, "OBJECT_NAME": r.OBJECT_NAME, "reason": reason})
        return gp[~mask]

    gp = drop(gp["ECCENTRICITY"] > 0.01, "eccentricity > 0.01")
    gp = drop(gp["launch_year"] >= 2024, "launched in 2024")
    gp = drop((gp["alt_km"] < 350) | (gp["alt_km"] >= 650), "outside 350-650 km bands")

    rng = random.Random(seed)
    picks = []
    for lo, hi in MAY2024_RULE["bands_km"]:
        for sl in (True, False):
            cell = gp[(gp.alt_km >= lo) & (gp.alt_km < hi) & (gp.is_starlink == sl)]
            ids = sorted(cell["NORAD_CAT_ID"])
            chosen = rng.sample(ids, min(n_per_cell, len(ids)))
            sel = cell[cell["NORAD_CAT_ID"].isin(chosen)].assign(
                band=f"{lo}-{hi}", stratum="starlink" if sl else "other", pool_size=len(ids))
            picks.append(sel)
    sample = pd.concat(picks).sort_values(["band", "stratum", "NORAD_CAT_ID"])

    # Attach SATCAT facts (decay date etc.) for the chosen IDs
    idlist = ",".join(str(i) for i in sample["NORAD_CAT_ID"])
    sat = pd.DataFrame(st.query(f"class/satcat/NORAD_CAT_ID/{idlist}/format/json"))
    sat["NORAD_CAT_ID"] = sat["NORAD_CAT_ID"].astype(int)
    sample = sample.merge(sat[["NORAD_CAT_ID", "LAUNCH", "DECAY"]], on="NORAD_CAT_ID", how="left")
    return sample, pd.DataFrame(log)


def main() -> None:
    """Rebuild the committed satellite lists (cached Space-Track queries; needs credentials only on first run)."""
    import json
    from pathlib import Path

    d = Path(__file__).resolve().parents[2] / "data" / "derived"
    st = SpaceTrack()
    feb = feb2022_batch(st)
    feb = feb[feb.OBJECT_TYPE == "PAYLOAD"][["NORAD_CAT_ID", "INTLDES", "SATNAME", "LAUNCH", "DECAY"]].rename(columns={"SATNAME": "name"})
    may, log = may2024_sample(st)
    feb.to_csv(d / "satlist_feb2022.csv", index=False)
    may.drop(columns=["BSTAR"]).to_csv(d / "satlist_may2024.csv", index=False)
    log.to_csv(d / "satlist_may2024_exclusions.csv", index=False)
    json.dump(MAY2024_RULE, open(d / "satlist_may2024_rule.json", "w"), indent=2)
    print(f"Feb 2022: {len(feb)} payloads | May 2024 sample: {len(may)} | logged exclusions: {len(log)}")


if __name__ == "__main__":
    main()
