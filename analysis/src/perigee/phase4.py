"""Phase 4: error analysis. Reads phase34_may2024_metrics.csv; writes summary tables + README figures.
Usage: python -m perigee.phase4"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DERIVED = ROOT / "analysis" / "data" / "derived"
PRED = ROOT / "analysis" / "data" / "cache" / "predictions"
FIG = ROOT / "docs" / "figures"
BLUE, ORANGE, AQUA, GREY, INK, MUTED, GRID = "#257de0", "#f47230", "#00b894", "#8a97ad", "#191919", "#666666", "#e4e4e4"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": .6,
                     "figure.facecolor": "white", "axes.facecolor": "white"})
SC_COL = {"actual": ORANGE, "persist": AQUA, "recur27": GREY}
SC_LAB = {"actual": "Actual indices (hindsight)", "persist": "Forecast: persistence", "recur27": "Forecast: 27-day recurrence"}
def NS(x):
    """Nanoseconds since epoch as float, regardless of the datetime resolution pandas chose (pandas 3 may use us)."""
    if isinstance(x, pd.Timestamp):
        return float(x.as_unit("ns").value)
    return pd.DatetimeIndex(x).as_unit("ns").asi8.astype(float)


NOISE_MULT = 3.0        # a storm drop only counts as measurable if it exceeds 3x the pre-storm fit RMS


def load():
    m = pd.read_csv(DERIVED / "phase34_may2024_metrics.csv", parse_dates=["compare_until", "pred_decay_time", "obs_decay_date", "post_storm_manoeuvre_at"], low_memory=False)
    return m


def summarize(m: pd.DataFrame) -> dict:
    mod = m[m.scenario.isin(["actual", "persist", "recur27", "no_storm"])]
    out = {"scenarios": {}, "counts": {}}
    base = m.drop_duplicates("NORAD_CAT_ID")
    out["counts"] = {"sampled": int(base.NORAD_CAT_ID.nunique()),
                     "not_modelled_thrusting": int(base.fit_status.eq("thrusting_jump").sum()),
                     "not_modelled_no_decay_signal": int(base.fit_status.eq("no_detectable_decay").sum()),
                     "fit_failed_gate": int((base.gate == "fail").sum()),
                     "modelled": int(mod.NORAD_CAT_ID.nunique())}
    a = mod[mod.scenario == "actual"].set_index("NORAD_CAT_ID")
    meas = (a.obs_storm_drop_km > NOISE_MULT * a.fit_rms_km) & (a.pred_storm_drop_km > 0)
    ratio = (a.obs_storm_drop_km / a.pred_storm_drop_km)[meas]
    out["empirical"] = {"n_ratio": int(ratio.size), "ratio_median": float(ratio.median()) if ratio.size else None,
                        "ratio_q10": float(ratio.quantile(.1)) if ratio.size else None, "ratio_q90": float(ratio.quantile(.9)) if ratio.size else None,
                        "ratio_q25": float(ratio.quantile(.25)) if ratio.size else None, "ratio_q75": float(ratio.quantile(.75)) if ratio.size else None}
    for sc in ("actual", "persist", "recur27", "no_storm"):
        s = mod[mod.scenario == sc]
        d = {"n": int(len(s))}
        for k in ("3d", "10d", "30d"):
            e = s[f"err_{k}_km"].dropna()
            d[f"n_{k}"] = int(e.size); d[f"med_err_{k}_km"] = float(e.median()) if e.size else None
            d[f"med_abs_err_{k}_km"] = float(e.abs().median()) if e.size else None
        dd = s.decay_err_days.dropna()
        d["n_decay"], d["med_decay_err_days"] = int(dd.size), float(dd.median()) if dd.size else None
        d["med_abs_decay_err_days"] = float(dd.abs().median()) if dd.size else None
        d["n_decay_censored"] = int(s.decay_censored.fillna(False).astype(bool).sum())
        sd = s.set_index("NORAD_CAT_ID")
        mm = (a.obs_storm_drop_km > NOISE_MULT * a.fit_rms_km)
        r = (sd.pred_storm_drop_km / a.obs_storm_drop_km)[mm.reindex(sd.index).fillna(False)].dropna()
        d["med_pred_over_obs_storm_drop"] = float(r.median()) if r.size else None
        d["q25_pred_over_obs"], d["q75_pred_over_obs"] = (float(r.quantile(.25)), float(r.quantile(.75))) if r.size else (None, None)
        d["med_abs_rel_drop_err"] = float((r - 1).abs().median()) if r.size else None
        d["n_storm_drop"] = int(r.size)
        low = s[s.band == "350-450"]
        for k in ("3d", "10d"):
            e = low[f"err_{k}_km"].dropna().abs()
            d[f"low_n_{k}"], d[f"low_med_abs_err_{k}_km"] = int(e.size), (float(e.median()) if e.size else None)
        out["scenarios"][sc] = d
    # modelled share of the 10-14 May loss that is attributable to the storm (actual vs ap-capped counterfactual)
    ns = mod[mod.scenario == "no_storm"].set_index("NORAD_CAT_ID").pred_storm_drop_km
    share = ((a.pred_storm_drop_km - ns) / a.pred_storm_drop_km)[a.obs_storm_drop_km > NOISE_MULT * a.fit_rms_km].dropna()
    out["storm_share_of_modelled_drop"] = {"median": float(share.median()), "q25": float(share.quantile(.25)), "q75": float(share.quantile(.75)), "n": int(share.size)}
    # density-model spread: same fit procedure with NRLMSISE-00 instead of MSIS 2.1 (first-pass run, same satellites)
    p2 = pd.read_csv(DERIVED / "phase2_may2024_metrics.csv", low_memory=False)
    keep = set(a.index)
    sp = {}
    for tag in ("msis21", "nrlmsise00"):
        x = p2[(p2.model == tag) & p2.NORAD_CAT_ID.isin(keep)].set_index("NORAD_CAT_ID")
        ok = x.obs_storm_drop_km > NOISE_MULT * x.fit_rms_km
        rr = (x.pred_storm_drop_km / x.obs_storm_drop_km)[ok].dropna()
        dd = x.decay_err_days.dropna()
        sp[tag] = {"n": int(rr.size), "med_pred_over_obs": float(rr.median()) if rr.size else None, "n_decay": int(dd.size),
                   "med_decay_err_days": float(dd.median()) if dd.size else None}
    out["density_model_spread"] = sp
    return out


def results_table(m: pd.DataFrame) -> pd.DataFrame:
    a = m[m.scenario.isin(["actual", "-"])].copy()
    p = m[m.scenario == "persist"].set_index("NORAD_CAT_ID")
    r = m[m.scenario == "recur27"].set_index("NORAD_CAT_ID")
    a["status"] = np.where(a.gate == "pass", "modelled", np.where(a.gate == "fail", "fit failed gate", "not modelled: " + a.fit_status.astype(str)))
    a["err_10d_persist_km"] = a.NORAD_CAT_ID.map(p.err_10d_km)
    a["err_10d_recur27_km"] = a.NORAD_CAT_ID.map(r.err_10d_km)
    a["decay_err_persist_days"] = a.NORAD_CAT_ID.map(p.decay_err_days)
    a["decay_err_recur27_days"] = a.NORAD_CAT_ID.map(r.decay_err_days)
    cols = ["NORAD_CAT_ID", "name", "band", "stratum", "status", "alt0_km", "bc_m2_kg", "bc_rel_sigma", "fit_rms_km", "err_3d_km", "err_10d_km", "err_30d_km",
            "obs_storm_drop_km", "pred_storm_drop_km", "obs_decay_date", "decay_err_days", "err_10d_persist_km", "err_10d_recur27_km",
            "decay_err_persist_days", "decay_err_recur27_days", "post_storm_manoeuvre_at"]
    return a[[c for c in cols if c in a.columns]].sort_values(["status", "band", "NORAD_CAT_ID"])


def fig_example_altitude(m: pd.DataFrame, kp: pd.DataFrame):
    a = m[m.scenario == "actual"].dropna(subset=["obs_storm_drop_km"]).sort_values("obs_storm_drop_km", ascending=False)
    ids = list(a.NORAD_CAT_ID.head(4))
    clean = pd.read_csv(ROOT / "analysis/data/cache/clean/may2024.csv", parse_dates=["epoch"])
    fig = plt.figure(figsize=(10, 6.4)); gs = fig.add_gridspec(2, 2, height_ratios=[4, 1], hspace=.12, wspace=.28)
    t0, t1 = pd.Timestamp("2024-05-07"), pd.Timestamp("2024-05-24")
    for j, nid in enumerate(ids[:2]):
        ax = fig.add_subplot(gs[0, j]); name = a[a.NORAD_CAT_ID == nid].name.iloc[0]
        o = clean[(clean.NORAD_CAT_ID == nid) & clean.use & ~clean.f_outlier & (clean.epoch >= t0) & (clean.epoch <= t1)]
        ref = np.interp(NS(pd.Timestamp("2024-05-10")), NS(o.epoch), o.alt_km)
        for sc, ls in (("no_storm", ":"), ("persist", "--"), ("actual", "-")):
            p = pd.read_csv(PRED / f"may2024_{nid}_{sc}.csv", parse_dates=["time"]); p = p[(p.time >= t0) & (p.time <= t1)]
            pr = np.interp(NS(pd.Timestamp("2024-05-10")), NS(p.time), p.alt_km)
            ax.plot(p.time, p.alt_km - pr, ls, color={"no_storm": GREY, "persist": AQUA, "actual": ORANGE}[sc], lw=1.8,
                    label={"no_storm": "model, no storm", "persist": "model, forecast (persistence)", "actual": "model, actual indices"}[sc])
        ax.plot(o.epoch, o.alt_km - ref, "o", color=BLUE, ms=3, label="observed (TLE)")
        ax.axvspan(pd.Timestamp("2024-05-10 17:00"), pd.Timestamp("2024-05-13 12:00"), color=ORANGE, alpha=.1, lw=0)
        ax.set_xlim(t0, t1); ax.tick_params(labelbottom=False); ax.set_title(f"{name} ({nid})", loc="left", fontsize=10)
        if j == 0: ax.set_ylabel("Altitude change since 10 May (km)"); ax.legend(frameon=False, fontsize=8, loc="lower left")
        ak = fig.add_subplot(gs[1, j]); k = kp[(kp.time >= t0) & (kp.time <= t1)]
        ak.bar(k.time, k.Kp, width=3 / 24, align="edge", color=np.where(k.Kp >= 5, ORANGE, "#b5b5b5"), lw=0); ak.axhline(5, color=MUTED, lw=.7, ls="--")
        ak.set_ylim(0, 9.5); ak.set_xlim(t0, t1); ak.set_ylabel("Kp"); ak.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    fig.suptitle("Observed vs modelled altitude through the May 2024 superstorm (the two satellites with the largest measured storm drop)", x=.07, ha="left", fontsize=10.5)
    fig.savefig(FIG / "fig1_altitude_with_kp.png", dpi=150, bbox_inches="tight"); plt.close(fig)


def fig_decay_dates(m: pd.DataFrame):
    d = m[m.scenario.isin(["actual", "persist", "recur27"]) & m.obs_decay_date.notna()].copy()
    horizon = pd.Timestamp("2024-12-31")
    fig, ax = plt.subplots(figsize=(6.6, 5.6))
    lo, hi = pd.Timestamp("2024-05-15"), pd.Timestamp("2025-01-20")
    ax.plot([lo, hi], [lo, hi], color=MUTED, lw=1, ls="--", zorder=1); ax.text(pd.Timestamp("2024-11-20"), pd.Timestamp("2024-11-20") + pd.Timedelta(days=9), "perfect", rotation=38, color=MUTED, fontsize=8)
    jit = {"actual": -2, "persist": 0, "recur27": 2}
    for sc in ("actual", "persist", "recur27"):
        s = d[d.scenario == sc]
        x = s.obs_decay_date + pd.Timedelta(hours=12) + pd.Timedelta(days=jit[sc])
        cens = s.pred_decay_time.isna()
        ax.scatter(x[~cens], s.pred_decay_time[~cens], s=34, color=SC_COL[sc], label=f"{SC_LAB[sc]} (n={int((~cens).sum())} decayed in model)", zorder=3, edgecolor="white", linewidth=.6)
        ax.scatter(x[cens], np.full(int(cens.sum()), horizon + pd.Timedelta(days=6)), s=40, marker="^", color=SC_COL[sc], zorder=3, edgecolor="white", linewidth=.6,
                   label=f"  ...still in orbit at horizon (n={int(cens.sum())})")
    ax.axhline(horizon, color=MUTED, lw=.6, ls=":")
    ax.xaxis.set_major_locator(mdates.MonthLocator()); ax.yaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b")); ax.yaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_xlim(pd.Timestamp("2024-05-20"), pd.Timestamp("2025-01-05")); ax.set_ylim(pd.Timestamp("2024-05-20"), pd.Timestamp("2025-01-20"))
    ax.set_xlabel("Observed decay date, 2024 (SATCAT, day resolution)"); ax.set_ylabel("Predicted decay date (130 km crossing), 2024")
    ax.legend(frameon=False, loc="upper left", fontsize=7.2)
    ax.set_title("Predicted vs observed decay date (May 2024 sample)", loc="left", fontsize=10.5)
    fig.text(.01, -.01, "Above the dashed line = model decays late; below = early. Triangles: model satellite still aloft on 31 Dec 2024 (censored). Small x-offsets separate overlapping points.", fontsize=6.8, color=MUTED)
    fig.savefig(FIG / "fig2_decay_dates.png", dpi=150, bbox_inches="tight"); plt.close(fig)


def fig_error_distribution(m: pd.DataFrame, summ: dict):
    a = m[m.scenario == "actual"]
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.6))
    r = (a.obs_storm_drop_km / a.pred_storm_drop_km)[(a.obs_storm_drop_km > NOISE_MULT * a.fit_rms_km) & (a.pred_storm_drop_km > 0)].dropna()
    ax[0].hist(r, bins=np.arange(0, 1.8, .1), color=BLUE, edgecolor="white"); ax[0].axvline(1, color=INK, ls="--", lw=1)
    ax[0].set_xlabel("observed ÷ predicted storm drop (10–14 May)"); ax[0].set_ylabel("satellites"); ax[0].set_title(f"Storm response (n={r.size}); 1 = perfect", loc="left", fontsize=9.5)
    for k, c in (("3d", BLUE), ("10d", ORANGE), ("30d", AQUA)):
        e = a[f"err_{k}_km"].dropna(); ax[1].plot(np.sort(e), np.linspace(0, 1, len(e)), color=c, label=f"+{k[:-1]} d (n={len(e)})", lw=2)
    ax[1].axvline(0, color=INK, ls="--", lw=1); ax[1].set_xscale("symlog", linthresh=.1); ax[1].set_xlabel("altitude error: model − observed (km)"); ax[1].set_ylabel("cumulative share")
    ax[1].legend(frameon=False, fontsize=8); ax[1].set_title("Altitude error after storm onset", loc="left", fontsize=9.5)
    dd = a.decay_err_days.dropna(); ax[2].hist(dd, bins=14, color=ORANGE, edgecolor="white"); ax[2].axvline(0, color=INK, ls="--", lw=1)
    ax[2].set_xlabel("decay-date error: model − observed (days)"); ax[2].set_ylabel("satellites"); ax[2].set_title(f"Decay date, months-long horizon (n={dd.size})", loc="left", fontsize=9.5)
    fig.tight_layout(); fig.savefig(FIG / "fig3_error_distribution.png", dpi=150, bbox_inches="tight"); plt.close(fig)


def fig_forecast_degradation(m: pd.DataFrame):
    mod = m[m.scenario.isin(["actual", "persist", "recur27"])]
    act = mod[mod.scenario == "actual"].set_index("NORAD_CAT_ID")
    meas = (act.obs_storm_drop_km > NOISE_MULT * act.fit_rms_km)
    fig, ax = plt.subplots(1, 3, figsize=(11.5, 3.8))
    panels = []
    for sc in ("actual", "persist", "recur27"):
        s = mod[mod.scenario == sc].set_index("NORAD_CAT_ID")
        panels.append((sc, (s.pred_storm_drop_km / act.obs_storm_drop_km)[meas.reindex(s.index).fillna(False)].dropna().values,
                       s[s.band == "350-450"].err_3d_km.dropna().abs().values, s[s.band == "350-450"].err_10d_km.dropna().abs().values))
    lab = lambda sc, n: SC_LAB[sc].replace("Forecast: ", "").replace(" (hindsight)", "\n(hindsight)").replace("27-day ", "27-day\n") + f"\nn={n}"
    for j, (idx, ttl, yl) in enumerate(((1, "Storm drop, 10–14 May: model ÷ observed\n(measurable cases; 1 = perfect)", "model ÷ observed"),
                                        (2, "Altitude error +3 d, 350–450 km band", "|error| (km)"), (3, "Altitude error +10 d, 350–450 km band", "|error| (km)"))):
        data = [p[idx] for p in panels]
        bp = ax[j].boxplot(data, tick_labels=[lab(p[0], len(p[idx])) for p in panels], patch_artist=True, widths=.55,
                           flierprops=dict(marker="o", ms=3, mfc=MUTED, mec="none"))
        for bx, p in zip(bp["boxes"], panels): bx.set_facecolor(SC_COL[p[0]]); bx.set_alpha(.8); bx.set_edgecolor(MUTED)
        for md in bp["medians"]: md.set_color(INK)
        if j == 0: ax[j].axhline(1, color=INK, ls="--", lw=1)
        ax[j].set_ylabel(yl); ax[j].set_title(ttl, loc="left", fontsize=9); ax[j].tick_params(axis="x", labelsize=7.5)
    fig.suptitle("Forecast-mode degradation (May 2024): what changes when the model can't see the storm", x=.06, ha="left", fontsize=10.5)
    fig.tight_layout(); fig.savefig(FIG / "fig4_forecast_degradation.png", dpi=150, bbox_inches="tight"); plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    m = load(); summ = summarize(m)
    (DERIVED / "phase4_summary.json").write_text(json.dumps(summ, indent=2))
    rt = results_table(m); rt.to_csv(DERIVED / "phase4_results_table.csv", index=False)
    kp = pd.read_csv(DERIVED / "space_weather_3h.csv", parse_dates=["time"]); kp = kp[kp.case == "may2024"]
    fig_example_altitude(m, kp); fig_decay_dates(m); fig_error_distribution(m, summ); fig_forecast_degradation(m)
    print(json.dumps(summ, indent=1, default=str))


if __name__ == "__main__":
    main()
