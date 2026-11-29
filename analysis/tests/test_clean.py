import numpy as np
import pandas as pd
import pytest

from perigee import clean

# Classic SGP4 verification TLE (Vallado/Spacetrack Report #3 style ISS example, 2008-09-20).
L1 = "1 25544U 98067A   08264.51782528 -.00002182  00000-0 -11606-4 0  2927"
L2 = "2 25544  51.6416 247.4627 0006703 130.5360 325.0288 15.72125391563537"


def test_tle_to_altitude_iss_2008():
    a, alt, perigee = clean.tle_to_altitudes(L1, L2)
    assert 345 < alt < 360            # the ISS flew at ~350 km in Sept 2008
    assert perigee < alt and alt - perigee < 5  # e = 0.00067 -> a*e ~ 4.5 km


def test_altitude_matches_independent_kepler_calc():
    """Brouwer sma (what SGP4 uses) must agree with Kepler's 3rd law on the
    TLE mean motion to within ~10 km (the Kozai->Brouwer correction is a few km)."""
    mu, n = 398600.8, 15.72125391 * 2 * np.pi / 86400
    a_kepler = (mu / n**2) ** (1 / 3)
    a, _, _ = clean.tle_to_altitudes(L1, L2)
    assert abs(a - a_kepler) < 10


def _frame(alts, with_dup=False):
    base = pd.Timestamp("2024-05-01")
    n = len(alts)
    df = pd.DataFrame({
        "epoch": [base + pd.Timedelta(hours=6 * i) for i in range(n)],
        "CREATION_DATE": ["x"] * n, "ECCENTRICITY": [0.0005] * n,
        "TLE_LINE1": [L1] * n, "TLE_LINE2": [L2] * n, "NORAD_CAT_ID": [1] * n})
    if with_dup:
        df = pd.concat([df, df.iloc[[3]]])
    return df


def test_clean_flags_duplicates_and_keeps_every_row():
    df = _frame([400] * 12, with_dup=True)
    out = clean.clean_sat(df)
    assert len(out) == 13                      # nothing dropped
    assert out.f_duplicate_epoch.sum() == 1 and out.use.sum() == 12


def test_outlier_flagged_when_enough_tles(monkeypatch):
    alts = np.full(15, 400.0)
    alts[7] = 420.0                              # one bad TLE, 20 km high
    it = iter(alts)
    monkeypatch.setattr(clean, "tle_to_altitudes",
                        lambda a, b: (6778.0 + (v := next(it)) - 400, v, v))
    out = clean.clean_sat(_frame(alts))
    assert out.f_outlier.tolist().count(True) == 1
    assert bool(out.f_outlier.iloc[7]) and out.outlier_test_applied.all()


def test_outlier_detection_logic_directly():
    d = pd.Series([400.0] * 7 + [420.0] + [400.0] * 7)
    med = d.rolling(9, center=True, min_periods=5).median()
    assert ((d - med).abs() > clean.OUTLIER_KM).tolist().count(True) == 1


def test_short_history_reports_outlier_test_not_applied():
    out = clean.clean_sat(_frame([400] * 4))
    assert not out.outlier_test_applied.any()
