"""Geomagnetic (Kp, ap, Ap) and solar (F10.7) indices from GFZ Potsdam.

Source: Matzka et al. (2021), Space Weather, doi:10.1029/2020SW002641 (CC BY 4.0).
The file's most recent values are nowcast and can be revised; the storm
periods used here are well in the past (flag D = definitive Kp).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "analysis" / "data" / "cache" / "spaceweather" / "gfz_nowcast.txt"
URL = "https://kp.gfz-potsdam.de/app/files/Kp_ap_Ap_SN_F107_since_1932.txt"
MISSING_NOTE = "-1 / -1.000 / -1.0 mark missing data in the GFZ file"


def fetch(force: bool = False) -> Path:
    if force or not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(URL, timeout=120)
        r.raise_for_status()
        CACHE.write_bytes(r.content)
    return CACHE


def load_daily(path: Path | None = None) -> pd.DataFrame:
    """One row per UT day: Kp1..Kp8, ap1..ap8, Ap, SN, F107obs, F107adj, D. Missing -> NaN."""
    cols = (["Y", "M", "D_", "days", "days_m", "bsr", "dB"]
            + [f"Kp{i}" for i in range(1, 9)] + [f"ap{i}" for i in range(1, 9)]
            + ["Ap", "SN", "F107obs", "F107adj", "definitive"])
    df = pd.read_csv(path or fetch(), sep=r"\s+", comment="#", header=None, names=cols)
    df["date"] = pd.to_datetime(dict(year=df.Y, month=df.M, day=df.D_))
    num = [c for c in df.columns if c.startswith(("Kp", "ap")) or c in ("Ap", "SN", "F107obs", "F107adj")]
    df[num] = df[num].mask(df[num] < 0)  # -1 = missing in every column of this file
    return df.drop(columns=["Y", "M", "D_", "days", "days_m", "bsr", "dB"]).set_index("date")


def to_three_hourly(daily: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Long table of 3-hourly Kp and ap, stamped at the *start* of each 3 h interval (UTC)."""
    d = daily.loc[start:end]
    out = []
    for i in range(1, 9):
        out.append(pd.DataFrame({
            "time": d.index + pd.Timedelta(hours=3 * (i - 1)),
            "Kp": d[f"Kp{i}"].values, "ap": d[f"ap{i}"].values,
            "F107obs": d["F107obs"].values, "F107adj": d["F107adj"].values,
        }))
    return pd.concat(out).sort_values("time").reset_index(drop=True)


def f107_81day_centered(daily: pd.DataFrame) -> pd.Series:
    """81-day centred mean of observed F10.7 (the F10.7A input NRLMSISE-00 expects)."""
    return daily["F107obs"].rolling(81, center=True, min_periods=41).mean()


def storm_class(kp: float) -> str:
    """NOAA G-scale from Kp (Kp 5- = G1 ... Kp 9 = G5); inputs are in fractional Kp."""
    if np.isnan(kp):
        return "missing"
    for thr, g in ((8.67, "G5"), (7.67, "G4"), (6.67, "G3"), (5.67, "G2"), (4.67, "G1")):
        if kp >= thr:
            return g
    return "none"
