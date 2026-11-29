"""Orbit-averaged drag decay model driven by MSIS density.

Model (documented in the README):
  da/dt = - BC * rho_bar(t, h) * sqrt(mu * a) * (1 - w_E a cos(i) / v)^2
with BC = Cd*A/m [m^2/kg] ("effective", absorbs Cd, area, attitude AND any
mean MSIS bias), rho_bar the density averaged around the orbit (K points,
incl. Earth rotation, J2 nodal regression, and WGS-84 oblateness), a the
SGP4 (Brouwer) mean semi-major axis. Near-circular orbits only (e < 0.01).
No third-body, SRP, or manoeuvre terms: drag is the only force.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pymsis
from scipy.optimize import least_squares

MU = 3.986004418e14            # m^3/s^2
RE_KM = 6378.135               # km (WGS-72, SGP4)
J2 = 1.08262668e-3
W_EARTH = 7.2921159e-5         # rad/s
F_FLAT = 1 / 298.257223563
DECAY_ALT_KM = 130.0           # model "re-entry" threshold on mean altitude
CACHE = Path(__file__).resolve().parents[3] / "analysis" / "data" / "cache" / "density"

RhoFn = Callable[[float, float], float]   # rho(t_seconds_since_T0, altitude_km) -> kg/m^3


def gmst_deg(t: np.ndarray) -> np.ndarray:
    jd = 2451545.0 + (t.astype("datetime64[ms]").astype("int64") / 86400000.0 - 10957.5)
    return (280.46061837 + 360.98564736629 * (jd - 2451545.0)) % 360.0


@dataclass
class DensityTable:
    """log(orbit-averaged rho) on a (time, altitude) grid with bilinear interpolation."""
    t0: np.datetime64
    step_s: float
    alts_km: np.ndarray
    log_rho: np.ndarray          # shape (nt, nalt)

    def __call__(self, t_s: float, h_km: float) -> float:
        x = t_s / self.step_s
        i = int(np.clip(np.floor(x), 0, self.log_rho.shape[0] - 2)); fx = x - i
        h = self.alts_km
        j = int(np.clip(np.searchsorted(h, h_km) - 1, 0, len(h) - 2)); fy = (h_km - h[j]) / (h[j + 1] - h[j])
        L = self.log_rho
        v = ((1 - fx) * ((1 - fy) * L[i, j] + fy * L[i, j + 1]) + fx * ((1 - fy) * L[i + 1, j] + fy * L[i + 1, j + 1]))
        return float(np.exp(v))


def build_density_table(t_start, t_end, alts_km, inc_deg, raan_deg, raan_at, inputs, *, version=2.1,
                        step_h=3, k_points=8, geomagnetic_activity=-1) -> DensityTable:
    """Orbit-averaged MSIS density. For every (time node, altitude) sample K points around one orbit."""
    t_start, t_end = np.datetime64(t_start, "s"), np.datetime64(t_end, "s")
    nodes = np.arange(t_start, t_end + np.timedelta64(step_h, "h"), np.timedelta64(step_h, "h"))
    alts = np.asarray(alts_km, float)
    nt, na, K = len(nodes), len(alts), k_points
    a_m = (alts + RE_KM) * 1000.0
    period = 2 * np.pi * np.sqrt(a_m**3 / MU)                       # (na,)
    u = 2 * np.pi * np.arange(K) / K                                # argument of latitude
    inc = np.radians(inc_deg)
    n_mot = np.sqrt(MU / a_m**3)
    raan_rate = -1.5 * J2 * (RE_KM * 1000 / a_m) ** 2 * n_mot * np.cos(inc)   # rad/s, (na,)
    dt_since = (nodes - np.datetime64(raan_at, "s")).astype("timedelta64[s]").astype(float)  # (nt,)

    lat = np.degrees(np.arcsin(np.sin(inc) * np.sin(u)))            # (K,)
    off_s = period[None, :, None] * (np.arange(K) / K)[None, None, :]            # (1,na,K)
    tt = dt_since[:, None, None] + off_s                                          # (nt,na,K) s since raan_at
    when = nodes[:, None, None] + np.round(off_s).astype("timedelta64[s]")
    raan = np.radians(raan_deg) + raan_rate[None, :, None] * tt
    lam_inertial = raan + np.arctan2(np.cos(inc) * np.sin(u), np.cos(u))[None, None, :]
    lon = (np.degrees(lam_inertial) - gmst_deg(when)) % 360.0
    lon = np.where(lon > 180, lon - 360, lon)
    latg = np.broadcast_to(lat[None, None, :], lon.shape)
    # geodetic altitude: constant-radius orbit over an oblate Earth
    alt_geod = alts[None, :, None] + RE_KM * F_FLAT * np.sin(np.radians(latg)) ** 2
    alt_geod = np.broadcast_to(alt_geod, lon.shape)

    flat = lambda x: np.ascontiguousarray(x).ravel()
    f107, f107a, ap = inputs(flat(when))
    out = pymsis.calculate(flat(when), flat(lon), flat(latg), flat(alt_geod), f107, f107a, ap,
                           version=version, geomagnetic_activity=geomagnetic_activity)
    rho = out[:, pymsis.Variable.MASS_DENSITY].reshape(nt, na, K).mean(axis=2)
    return DensityTable(t_start, step_h * 3600.0, alts, np.log(rho))


def dadt_m_s(a_km: float, rho: float, bc: float, inc_rad: float) -> float:
    a = a_km * 1000.0
    v = np.sqrt(MU / a)
    k = (1 - W_EARTH * a * np.cos(inc_rad) / v) ** 2
    return -bc * rho * np.sqrt(MU * a) * k


def propagate(a0_km: float, bc: float, inc_deg: float, rho: RhoFn, t0_s: float, t1_s: float,
              out_step_s: float = 3600.0, t_floor_s: float = 0.0):
    """RK4 integration of mean semi-major axis. Returns (times_s, a_km, decay_time_s or None).

    Stops when mean altitude < DECAY_ALT_KM (decay time linearly interpolated)."""
    inc = np.radians(inc_deg)
    f = lambda t, a: dadt_m_s(a, rho(t, a - RE_KM), bc, inc) / 1000.0     # km/s
    t, a = t0_s, a0_km
    ts, As = [t], [a]
    next_out = t0_s + out_step_s
    while t < t1_s:
        h = a - RE_KM
        dt = 3600.0 if h > 230 else 300.0 if h > 170 else 60.0
        dt = min(dt, t1_s - t)
        k1 = f(t, a); k2 = f(t + dt / 2, a + dt / 2 * k1); k3 = f(t + dt / 2, a + dt / 2 * k2); k4 = f(t + dt, a + dt * k3)
        a_new = a + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        if a_new - RE_KM < DECAY_ALT_KM:
            frac = (a - RE_KM - DECAY_ALT_KM) / max(a - a_new, 1e-12)
            td = t + frac * dt
            ts.append(td); As.append(DECAY_ALT_KM + RE_KM)
            return np.array(ts), np.array(As), td
        t, a = t + dt, a_new
        if t >= next_out - 1e-6 or t >= t1_s:
            ts.append(t); As.append(a); next_out += out_step_s
    return np.array(ts), np.array(As), None


@dataclass
class FitResult:
    bc: float
    bc_sigma: float
    a0_km: float
    a0_sigma_km: float
    rms_km: float
    n: int
    success: bool
    cov: np.ndarray | None = None


def fit_bc(t_obs_s: np.ndarray, a_obs_km: np.ndarray, inc_deg: float, rho: RhoFn,
           bc_guess: float = 0.01) -> FitResult:
    """Least-squares fit of (BC, a0) to observed mean semi-major axis. Uncertainties from the
    Jacobian: cov = s^2 (J^T J)^-1, s^2 = RSS/(n-2)  (assumes independent, equal-variance TLE noise)."""
    t0, t1 = t_obs_s[0], t_obs_s[-1]

    def model(p):
        bc, a0 = p
        ts, As, _ = propagate(a0, bc, inc_deg, rho, t0, t1, out_step_s=900.0)
        return np.interp(t_obs_s, ts, As)

    res = least_squares(lambda p: model(p) - a_obs_km, x0=[bc_guess, a_obs_km[0]],
                        bounds=([1e-5, a_obs_km[0] - 5], [1.0, a_obs_km[0] + 5]),
                        x_scale=[bc_guess, 0.1], diff_step=[1e-3, 1e-6])
    n = len(t_obs_s)
    dof = max(n - 2, 1)
    s2 = float(np.sum(res.fun**2) / dof)
    try:
        cov = s2 * np.linalg.inv(res.jac.T @ res.jac)
        sig = np.sqrt(np.diag(cov))
    except np.linalg.LinAlgError:
        sig = np.array([np.inf, np.inf])
    return FitResult(float(res.x[0]), float(sig[0]), float(res.x[1]), float(sig[1]),
                     float(np.sqrt(np.mean(res.fun**2))), n, bool(res.success),
                     cov if np.all(np.isfinite(sig)) else None)
