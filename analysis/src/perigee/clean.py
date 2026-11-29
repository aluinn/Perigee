"""TLE -> altitude conversion, anomaly flagging, and an exclusion log.

Principle: NOTHING is silently dropped. Every TLE keeps a row; problems are
recorded in boolean flag columns, and `use` says whether the row is used
downstream. `exclusion_summary` reports counts per reason.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sgp4.api import WGS72, Satrec

from perigee.spacetrack import SpaceTrack

R_EARTH_KM = 6378.135  # WGS-72 equatorial radius, the value SGP4 itself uses

# --- thresholds (documented in the README) ---
ECC_MAX = 0.01            # above this "altitude" depends strongly on where you are in the orbit
OUTLIER_KM = 5.0          # |alt - rolling median of 9 TLEs| above this is flagged
OUTLIER_MIN_TLES = 9      # too few TLEs for a rolling median -> test not applied (reported)
RAISE_KM = 0.3            # sma jump up >= this between consecutive TLEs = possible manoeuvre
GAP_DAYS = 2.0            # gap between consecutive TLEs that is reported
REENTRY_ALT_KM = 150.0    # below this SGP4 mean elements are not trustworthy


def tle_to_altitudes(line1: str, line2: str) -> tuple[float, float, float]:
    """Return (semi-major axis km, mean altitude km, perigee altitude km) from a TLE.

    Uses SGP4's own un-Kozai'd (Brouwer) semi-major axis, so it is consistent with
    the propagator. Mean altitude = a - R_earth; perigee altitude = a(1-e) - R_earth.
    """
    s = Satrec.twoline2rv(line1, line2, WGS72)
    a_km = s.a * R_EARTH_KM
    return a_km, a_km - R_EARTH_KM, a_km * (1 - s.ecco) - R_EARTH_KM


def load_sat_tles(st: SpaceTrack, nid: int, start: str, end: str) -> pd.DataFrame:
    from perigee.download import FIELDS

    rows = st.query(f"class/gp_history/NORAD_CAT_ID/{nid}/EPOCH/{start}--{end}/"
                    f"orderby/EPOCH asc/predicates/{FIELDS}/format/json")
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["epoch"] = pd.to_datetime(df["EPOCH"])
    for c in ("MEAN_MOTION", "ECCENTRICITY", "INCLINATION", "BSTAR"):
        df[c] = df[c].astype(float)
    df["NORAD_CAT_ID"] = int(nid)
    return df


def clean_sat(df: pd.DataFrame) -> pd.DataFrame:
    """Add altitude columns and anomaly flags to one satellite's TLE history."""
    df = df.sort_values(["epoch", "CREATION_DATE"]).reset_index(drop=True).copy()
    alts = [tle_to_altitudes(a, b) for a, b in zip(df.TLE_LINE1, df.TLE_LINE2)]
    df[["sma_km", "alt_km", "perigee_alt_km"]] = np.array(alts)

    df["f_duplicate_epoch"] = df.duplicated("epoch", keep="last")  # keep the newest-created TLE
    df["f_high_ecc"] = df.ECCENTRICITY > ECC_MAX
    df["f_low_alt"] = df.alt_km < REENTRY_ALT_KM

    ok = ~df.f_duplicate_epoch
    d = df[ok]
    df["f_outlier"] = False
    df["outlier_test_applied"] = len(d) >= OUTLIER_MIN_TLES
    if len(d) >= OUTLIER_MIN_TLES:
        med = d.alt_km.rolling(9, center=True, min_periods=5).median()
        df.loc[d.index, "f_outlier"] = (d.alt_km - med).abs() > OUTLIER_KM

    df["f_raise"] = False
    df.loc[d.index, "f_raise"] = d.sma_km.diff() >= RAISE_KM
    gap = d.epoch.diff().dt.total_seconds() / 86400
    df["gap_days_before"] = np.nan
    df.loc[d.index, "gap_days_before"] = gap
    df["f_gap"] = df.gap_days_before > GAP_DAYS

    # Rows used downstream: not a duplicate epoch. Other flags are KEPT IN and only
    # marked; later phases decide (e.g. fit windows skip f_outlier / f_raise rows).
    df["use"] = ~df.f_duplicate_epoch
    return df


def exclusion_summary(clean: pd.DataFrame) -> pd.DataFrame:
    g = clean.groupby("NORAD_CAT_ID")
    return pd.DataFrame({
        "n_tles": g.size(),
        "n_duplicate_epoch": g.f_duplicate_epoch.sum(),
        "n_high_ecc": g.f_high_ecc.sum(),
        "n_outlier": g.f_outlier.sum(),
        "n_raise_candidate": g.f_raise.sum(),
        "n_gaps_gt_2d": g.f_gap.sum(),
        "n_below_150km": g.f_low_alt.sum(),
        "outlier_test_applied": g.outlier_test_applied.first(),
        "n_used": g.use.sum(),
    }).reset_index()
