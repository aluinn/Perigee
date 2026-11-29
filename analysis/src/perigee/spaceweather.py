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


class MsisInputs:
    """Builds the F10.7 / F10.7a / 7-value ap arrays MSIS needs, from the GFZ file.

    Layout verified identical to pymsis' own CelesTrak-based table (see tests/README):
      f107  = observed F10.7 of the PREVIOUS day, f107a = 81-day centred mean,
      ap[0] = daily Ap, ap[1..4] = 3-hourly ap now, -3 h, -6 h, -9 h,
      ap[5] = mean of 3-hourly ap 12-33 h before, ap[6] = mean 36-57 h before.
    A single missing F10.7 day is linearly interpolated (logged in space_weather_fixes.csv).
    """

    def __init__(self, daily: pd.DataFrame | None = None, scale_ap: float = 1.0, f107_shift: float = 0.0,
                 quiet_ap: float | None = None):
        d = (daily if daily is not None else load_daily()).copy()
        d["F107obs"] = d["F107obs"].interpolate(limit=3)
        self.t0 = np.datetime64(d.index[0])
        self.ap3 = d[[f"ap{i}" for i in range(1, 9)]].values.ravel().astype(float) * scale_ap
        self.Ap = d["Ap"].values.astype(float) * scale_ap
        if quiet_ap is not None:            # counterfactual: geomagnetically quiet sky, F10.7 unchanged
            self.ap3[:] = quiet_ap; self.Ap[:] = quiet_ap
        self.f107_daily = d["F107obs"].values.astype(float) + f107_shift
        self.f107a_daily = (d["F107obs"].rolling(81, center=True, min_periods=41).mean().values) + f107_shift

    def __call__(self, times):
        t = np.asarray(times, dtype="datetime64[s]")
        i = ((t - self.t0) / np.timedelta64(3, "h")).astype(int)
        day = ((t - self.t0) / np.timedelta64(1, "D")).astype(int)
        ap = np.empty((len(t), 7))
        ap[:, 0] = self.Ap[day]
        for j, k in enumerate((0, 1, 2, 3), start=1):
            ap[:, j] = self.ap3[i - k]
        ap[:, 5] = np.mean([self.ap3[i - k] for k in range(4, 12)], axis=0)
        ap[:, 6] = np.mean([self.ap3[i - k] for k in range(12, 20)], axis=0)
        return self.f107_daily[day - 1], self.f107a_daily[day], ap


    # ---- scenario constructors (return modified copies; the base object is untouched) ----
    def _copy(self):
        import copy
        return copy.deepcopy(self)

    def with_forecast(self, issue, mode: str, recurrence_days: int = 27) -> "MsisInputs":
        """Inputs as they could have been FORECAST at time `issue` (nothing after `issue` is used).

        mode='persist' : ap held at the mean of the last 24 h; F10.7 held at the last observed day.
        mode='recur27' : values repeat from 27 days earlier (one solar rotation), folded back until
                         the source date is before `issue`.
        F10.7a (81-day mean) after `issue` is frozen at the trailing 81-day mean (known at issue).
        Caveat: before `issue` F10.7a stays the centred mean (uses up to 40 days of 'future' F10.7);
        it varies slowly, and the BC fit is done on pre-issue data only.
        """
        out = self._copy()
        issue = np.datetime64(issue, "s")
        i0 = int((issue - self.t0) / np.timedelta64(3, "h"))
        d0 = int((issue - self.t0) / np.timedelta64(1, "D"))
        f107_obs = self.f107_daily.copy()
        trailing = float(np.mean(f107_obs[d0 - 81:d0]))
        out.f107a_daily[d0:] = trailing
        if mode == "persist":
            last_ap = float(np.mean(self.ap3[i0 - 8:i0]))
            out.ap3[i0:] = last_ap
            out.Ap[d0:] = last_ap
            out.f107_daily[d0:] = f107_obs[d0 - 1]
        elif mode == "recur27":
            n3 = recurrence_days * 8
            for i in range(i0, len(out.ap3)):
                out.ap3[i] = self.ap3[i - n3 * int(np.ceil((i - i0 + 1) / n3))]
            for d in range(d0, len(out.Ap)):
                src = d - recurrence_days * int(np.ceil((d - d0 + 1) / recurrence_days))
                out.Ap[d] = self.Ap[src]
                out.f107_daily[d] = f107_obs[src]
        else:
            raise ValueError(mode)
        return out

    def with_storm_removed(self, start, end, cap_ap: float = 15.0) -> "MsisInputs":
        """Counterfactual 'no storm': cap 3-hourly and daily ap at `cap_ap` (Kp ~ 3) between start and end."""
        out = self._copy()
        i_a = int((np.datetime64(start, "s") - self.t0) / np.timedelta64(3, "h"))
        i_b = int((np.datetime64(end, "s") - self.t0) / np.timedelta64(3, "h"))
        d_a, d_b = i_a // 8, i_b // 8
        out.ap3[i_a:i_b] = np.minimum(out.ap3[i_a:i_b], cap_ap)
        out.Ap[d_a:d_b] = np.minimum(out.Ap[d_a:d_b], cap_ap)
        return out
