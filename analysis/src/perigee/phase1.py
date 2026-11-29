"""Phase 1 driver: clean all cached TLEs, log exclusions, save space weather, plot altitude.

Runs from cache only (no network once data is cached). Usage: python -m perigee.phase1
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from perigee import clean, spaceweather as sw
from perigee.download import WINDOWS
from perigee.spacetrack import SpaceTrack

ROOT = Path(__file__).resolve().parents[3]
DERIVED = ROOT / "analysis" / "data" / "derived"
CLEAN_DIR = ROOT / "analysis" / "data" / "cache" / "clean"   # per-TLE tables: git-ignored
FIG = ROOT / "docs" / "figures"

# Validated reference palette (light mode): slot 1 blue, slot 2 orange
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e4e4e4"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "figure.facecolor": "white", "axes.facecolor": "white"})

STORM = {"feb2022": ("2022-02-03", "2022-02-12", "Feb 2022 storm (G1, Kp 5.3)"),
         "may2024": ("2024-05-01", "2024-06-15", "May 2024 superstorm (G5, Kp 9)")}


def kp_strip(ax, kp: pd.DataFrame, xlim, label=True):
    k = kp[(kp.time >= xlim[0]) & (kp.time <= xlim[1])]
    col = np.where(k.Kp >= 5, ORANGE, "#b5b5b5")
    ax.bar(k.time, k.Kp, width=3 / 24, align="edge", color=col, linewidth=0)
    ax.axhline(5, color=MUTED, lw=0.7, ls="--")
    if label:
        ax.text(xlim[1], 9.3, "dashed line: Kp 5 = storm threshold (G1)", ha="right", va="top", color=MUTED, fontsize=7,
                bbox=dict(fc="white", ec="none", pad=1))
    ax.set_ylim(0, 9.5); ax.set_ylabel("Kp"); ax.set_xlim(*xlim)


def load_all(st: SpaceTrack) -> dict[str, pd.DataFrame]:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    out = {}
    for case, (csv, start, end) in WINDOWS.items():
        ids = sorted(pd.read_csv(DERIVED / csv).NORAD_CAT_ID.astype(int))
        frames = [clean.clean_sat(clean.load_sat_tles(st, n, start, end)) for n in ids]
        df = pd.concat(frames, ignore_index=True)
        df["case"] = case
        keep = ["case", "NORAD_CAT_ID", "OBJECT_NAME", "epoch", "sma_km", "alt_km", "perigee_alt_km",
                "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE", "BSTAR", "MEAN_MOTION_DOT", "f_duplicate_epoch", "f_high_ecc",
                "f_low_alt", "f_outlier", "f_raise", "f_gap", "gap_days_before", "use"]
        df[keep].to_csv(CLEAN_DIR / f"{case}.csv", index=False)
        out[case] = df
    return out


def space_weather(daily: pd.DataFrame):
    log = []
    d = daily.copy()
    for col in ("F107obs", "F107adj"):
        for case, (_, s, e) in WINDOWS.items():
            miss = d.loc[s:e, col][d.loc[s:e, col].isna()].index
            for day in miss:
                log.append({"date": day.date(), "column": col, "action": "linear interpolation (1 missing day)"})
        d[col] = d[col].interpolate(limit=3)
    tables = []
    for case, (_, s, e) in WINDOWS.items():
        t = sw.to_three_hourly(d, s, e); t["case"] = case; tables.append(t)
    return pd.concat(tables), d, pd.DataFrame(log)


def plot_overview(case, df, meta, kp):
    s, e, label = STORM[case]
    xlim = (pd.Timestamp(s), pd.Timestamp(e))
    fig = plt.figure(figsize=(9, 6.2))
    gs = fig.add_gridspec(2, 1, height_ratios=[4, 1], hspace=0.08)
    ax, ak = fig.add_subplot(gs[0]), fig.add_subplot(gs[1], sharex=None)
    if case == "feb2022":
        decayed = set(meta[meta.DECAY.notna() & (pd.to_datetime(meta.DECAY) < "2022-03-15")].NORAD_CAT_ID)
        for nid, g in df[df.use].groupby("NORAD_CAT_ID"):
            c = ORANGE if nid in decayed else BLUE
            ax.plot(g.epoch, g.alt_km, color=c, lw=1.1, marker="o", ms=2.5, alpha=0.9)
        ax.text(0.99, 0.62, f"{len(decayed)} catalogued satellites decayed by 15 Mar", color=ORANGE, transform=ax.transAxes, ha="right", fontweight="bold")
        ax.text(0.99, 0.93, f"{df.NORAD_CAT_ID.nunique()-len(decayed)} survivors", color=BLUE, transform=ax.transAxes, ha="right", fontweight="bold")
        ax.set_title("Starlink Group 4-7 (launched 3 Feb 2022): mean altitude from TLEs", loc="left", fontsize=11, color=INK)
    kp_strip(ak, kp, xlim)
    ax.set_xlim(*xlim); ax.set_ylabel("Mean altitude (km)"); ax.tick_params(labelbottom=False)
    ak.xaxis.set_major_formatter(mdates.DateFormatter("%d %b")); ak.set_xlabel("UTC date")
    fig.text(0.01, 0.005, "Data: Space-Track (TLEs), GFZ Potsdam (Kp). Altitude = SGP4 semi-major axis - 6378.135 km.", fontsize=7, color=MUTED)
    fig.savefig(FIG / f"phase1_{case}_altitude.png", dpi=150, bbox_inches="tight"); plt.close(fig)


def plot_may(df, meta, kp):
    xlim = (pd.Timestamp("2024-05-01"), pd.Timestamp("2024-06-15"))
    fig = plt.figure(figsize=(11, 6.2))
    gs = fig.add_gridspec(2, 3, height_ratios=[4, 1], hspace=0.1, wspace=0.28)
    star = set(meta[meta.OBJECT_NAME.str.upper().str.startswith("STARLINK")].NORAD_CAT_ID)
    bands = meta.groupby("band").NORAD_CAT_ID.apply(set).to_dict()
    for j, (band, ids) in enumerate(sorted(bands.items())):
        ax = fig.add_subplot(gs[0, j])
        for nid, g in df[df.use & df.NORAD_CAT_ID.isin(ids)].groupby("NORAD_CAT_ID"):
            g = g[(g.epoch >= xlim[0]) & (g.epoch <= xlim[1])]
            ax.plot(g.epoch, g.alt_km, color=BLUE if nid in star else ORANGE, lw=0.8, alpha=0.8)
        ax.set_xlim(*xlim); ax.set_title(f"Band {band} km", loc="left", fontsize=10); ax.tick_params(labelbottom=False)
        if j == 0:
            ax.set_ylabel("Mean altitude (km)")
            ax.text(0.02, 0.05, "Starlink", color=BLUE, transform=ax.transAxes, fontweight="bold")
            ax.text(0.02, 0.12, "Other payloads", color=ORANGE, transform=ax.transAxes, fontweight="bold")
        ak = fig.add_subplot(gs[1, j]); kp_strip(ak, kp, xlim, label=(j == 2))
        ak.xaxis.set_major_formatter(mdates.DateFormatter("%d %b")); ak.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
        ak.text(0.01, 0.95, "", transform=ak.transAxes)
    fig.suptitle("May 2024 sample (60 payloads): mean altitude, 1 May to 15 Jun, with Kp", x=0.07, ha="left", fontsize=11)
    fig.savefig(FIG / "phase1_may2024_altitude.png", dpi=150, bbox_inches="tight"); plt.close(fig)


def plot_grid(case, df, meta, kp, ncols, name):
    ids = sorted(df.NORAD_CAT_ID.unique())
    nrows = int(np.ceil(len(ids) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(2.3 * ncols, 1.9 * nrows), squeeze=False)
    star = set(df[df.OBJECT_NAME.str.upper().str.startswith("STARLINK")].NORAD_CAT_ID)
    for ax, nid in zip(axes.ravel(), ids):
        g = df[(df.NORAD_CAT_ID == nid)]
        u, bad = g[g.use & ~g.f_outlier], g[g.use & g.f_outlier]
        ax.plot(u.epoch, u.alt_km, color=BLUE if nid in star else ORANGE, lw=0.9)
        ax.plot(bad.epoch, bad.alt_km, "x", color=INK, ms=3)
        ax.set_title(f"{nid} {g.OBJECT_NAME.iloc[0][:14]}", fontsize=7, loc="left")
        ax.tick_params(labelsize=6); ax.xaxis.set_major_locator(mdates.AutoDateLocator(maxticks=3))
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(ax.xaxis.get_major_locator()))
    for ax in axes.ravel()[len(ids):]:
        ax.axis("off")
    fig.suptitle(f"{name}: mean altitude (km) per satellite. x = flagged outlier TLE (kept in data, shown, not used in fits)", x=0.01, ha="left", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / f"phase1_{case}_per_satellite.png", dpi=110, bbox_inches="tight"); plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    st = SpaceTrack()
    data = load_all(st)
    daily = sw.load_daily()
    kp_all, daily_filled, swlog = space_weather(daily)
    kp_all.to_csv(DERIVED / "space_weather_3h.csv", index=False)
    swlog.to_csv(DERIVED / "space_weather_fixes.csv", index=False)

    summ = pd.concat([clean.exclusion_summary(d).assign(case=c) for c, d in data.items()])
    summ.to_csv(DERIVED / "clean_exclusion_summary.csv", index=False)

    feb_meta = pd.read_csv(DERIVED / "satlist_feb2022.csv")
    may_meta = pd.read_csv(DERIVED / "satlist_may2024.csv")
    kp = {c: kp_all[kp_all.case == c] for c in data}
    plot_overview("feb2022", data["feb2022"], feb_meta, kp["feb2022"])
    plot_may(data["may2024"], may_meta, kp["may2024"])
    plot_grid("feb2022", data["feb2022"], feb_meta, kp["feb2022"], 6, "Feb 2022 batch")
    plot_grid("may2024", data["may2024"], may_meta, kp["may2024"], 8, "May 2024 sample")
    print(summ.groupby("case")[["n_tles", "n_duplicate_epoch", "n_high_ecc", "n_outlier", "n_raise_candidate", "n_gaps_gt_2d", "n_below_150km", "n_used"]].sum().to_string())
    print("outlier test not applied (<9 TLEs):", summ[~summ.outlier_test_applied].NORAD_CAT_ID.tolist())


if __name__ == "__main__":
    main()
