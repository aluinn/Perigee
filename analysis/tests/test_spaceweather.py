import numpy as np
import pandas as pd

from perigee import spaceweather as sw


def test_parse_known_row(tmp_path):
    line = ("2026 11 28 34665 34665.5 2636  7  4.000  2.667  2.667  3.000  3.667  3.333  4.667  3.333"
            "   27   12   12   15   22   18   39   18    20  48    100.6     97.9 0\n")
    bad = line.replace("2026 11 28", "2026 11 29").replace("100.6", " -1.0")
    p = tmp_path / "sw.txt"
    p.write_text("# header\n" + line + bad)
    d = sw.load_daily(p)
    assert d.loc["2026-11-28", "Kp1"] == 4.0 and d.loc["2026-11-28", "ap8"] == 18
    assert d.loc["2026-11-28", "F107obs"] == 100.6
    assert np.isnan(d.loc["2026-11-29", "F107obs"])  # -1 means missing, never a real value


def test_three_hourly_layout():
    idx = pd.to_datetime(["2022-02-04"])
    row = {f"Kp{i}": float(i) for i in range(1, 9)} | {f"ap{i}": i for i in range(1, 9)}
    d = pd.DataFrame(row | {"F107obs": 100.0, "F107adj": 99.0}, index=idx)
    t = sw.to_three_hourly(d, "2022-02-04", "2022-02-04")
    assert len(t) == 8 and t.time.iloc[1] == pd.Timestamp("2022-02-04 03:00") and t.Kp.iloc[7] == 8.0


def test_storm_class():
    assert sw.storm_class(9.0) == "G5" and sw.storm_class(5.0) == "G1" and sw.storm_class(3.0) == "none"
