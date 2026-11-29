import numpy as np
import pymsis
import pytest

from perigee import orbitdecay as od
from perigee.spaceweather import MsisInputs, load_daily


def exp_rho(rho0=3e-12, h0=400.0, H=55.0):
    return lambda t, h: rho0 * np.exp(-(h - h0) / H)


def test_constant_density_matches_closed_form():
    """With constant density (and no co-rotation correction at i=90 deg), d(sqrt a)/dt = -0.5*BC*rho*sqrt(mu)."""
    rho, bc, a0 = 5e-12, 0.012, 6778.135
    t1 = 20 * 86400.0
    ts, As, td = od.propagate(a0, bc, 90.0, lambda t, h: rho, 0.0, t1, out_step_s=86400.0)
    k = (1 - od.W_EARTH * a0 * 1000 * np.cos(np.pi / 2) / np.sqrt(od.MU / (a0 * 1000))) ** 2
    assert k == pytest.approx(1.0)
    expect = (np.sqrt(a0 * 1000) - 0.5 * bc * rho * np.sqrt(od.MU) * ts) ** 2 / 1000
    assert td is None
    assert np.max(np.abs(As - expect)) < 1e-4          # < 10 cm over 20 days


def test_iss_like_quiet_decay_rate_is_physically_reasonable():
    """Known-case sanity: ISS-like (400 km, BC ~0.008 m^2/kg) loses ~1.5-4.5 km/month in moderate solar activity."""
    ts, As, _ = od.propagate(6778.135, 0.008, 51.6, exp_rho(rho0=3e-12), 0.0, 30 * 86400.0, out_step_s=86400.0)
    drop = As[0] - As[-1]
    assert 1.5 < drop < 4.5


def test_decay_time_reported_and_monotonic():
    ts, As, td = od.propagate(6378.135 + 220, 0.02, 53.0, exp_rho(rho0=1e-10, h0=220, H=35), 0.0, 60 * 86400.0)  # ~1e-10 kg/m^3 is realistic at 220 km
    assert td is not None and td < 60 * 86400.0
    assert np.all(np.diff(As) <= 1e-9)


def test_fit_recovers_known_bc_from_synthetic_data():
    """Round trip: simulate with BC=0.012 + 80 m TLE noise, then fit; truth must lie within ~3 sigma."""
    rng = np.random.default_rng(1)
    rho = exp_rho(rho0=4e-12)
    t_obs = np.sort(rng.uniform(0, 8 * 86400, 60))
    ts, As, _ = od.propagate(6778.135, 0.012, 53.0, rho, 0.0, t_obs[-1], out_step_s=900.0)
    a_obs = np.interp(t_obs, ts, As) + rng.normal(0, 0.08, len(t_obs))
    fit = od.fit_bc(t_obs, a_obs, 53.0, rho, bc_guess=0.02)
    assert fit.success and abs(fit.bc - 0.012) < 3 * fit.bc_sigma and abs(fit.bc - 0.012) / 0.012 < 0.15


def test_msis_density_sanity():
    """MSIS 2.1 and NRLMSISE-00: realistic magnitude at 400 km, falls with height, rises with F10.7 and with storms."""
    d = np.array(["2024-05-01T12:00"], dtype="datetime64[s]")
    ap_q = np.array([[4, 4, 4, 4, 4, 4, 4.0]]); ap_s = np.array([[300, 400, 400, 300, 300, 100, 20.0]])
    def rho(h, f107, ap, ver):
        r = pymsis.calculate(d, [0.0], [0.0], [h], [f107], [150.0], ap, version=ver, geomagnetic_activity=-1)
        return float(r[0, pymsis.Variable.MASS_DENSITY])
    for ver in (2.1, 0):
        assert 5e-13 < rho(400, 150, ap_q, ver) < 2e-11
        assert rho(500, 150, ap_q, ver) < rho(400, 150, ap_q, ver) / 3
        assert rho(400, 220, ap_q, ver) > 1.3 * rho(400, 100, ap_q, ver)
        assert rho(400, 150, ap_s, ver) > 1.5 * rho(400, 150, ap_q, ver)
    assert 1 / 2.5 < rho(400, 150, ap_q, 2.1) / rho(400, 150, ap_q, 0) < 2.5   # versions agree within ~2x


def test_msis_inputs_layout_for_known_storm_time():
    """Values copied from the GFZ file for 11 May 2024 03:00 UT (and cross-checked against pymsis' own table)."""
    f107, f107a, ap = MsisInputs(load_daily())(np.array(["2024-05-11T03:00"], dtype="datetime64[s]"))
    assert list(ap[0, :5]) == [271, 236, 400, 300, 300] and f107[0] == pytest.approx(223.4)
    assert f107a[0] == pytest.approx(177.1, abs=0.1)


def test_forecast_inputs_use_nothing_after_issue():
    """Forecast scenarios must be identical to the observed inputs before the issue time,
    and must NOT contain the (unforecastable) storm after it."""
    base = MsisInputs(load_daily())
    issue = np.datetime64("2024-05-10T00:00")
    storm_t = np.array(["2024-05-11T03:00"], dtype="datetime64[s]")
    before_t = np.array(["2024-05-05T12:00"], dtype="datetime64[s]")
    for mode in ("persist", "recur27"):
        fc = base.with_forecast(issue, mode)
        assert np.allclose(fc(before_t)[2], base(before_t)[2])        # ap unchanged before issue
        assert fc(storm_t)[2][0, 1] < 60 < base(storm_t)[2][0, 1]      # actual ap 236 vs forecast quiet
    # scrambling every value after the issue time must not change a forecast
    scr = base._copy(); scr.ap3[int((issue - scr.t0) / np.timedelta64(3, "h")):] = 999.0
    scr.f107_daily[int((issue - scr.t0) / np.timedelta64(1, "D")):] = 999.0
    for mode in ("persist", "recur27"):
        a = base.with_forecast(issue, mode)(storm_t); b = scr.with_forecast(issue, mode)(storm_t)
        assert np.allclose(a[2], b[2]) and np.allclose(a[0], b[0])


def test_storm_removed_caps_ap_only_inside_window():
    base = MsisInputs(load_daily())
    q = base.with_storm_removed("2024-05-10", "2024-05-14", cap_ap=15.0)
    t_in = np.array(["2024-05-11T03:00"], dtype="datetime64[s]"); t_out = np.array(["2024-05-20T03:00"], dtype="datetime64[s]")
    assert q(t_in)[2][0, 1] <= 15 and np.allclose(q(t_out)[2][0, 1], base(t_out)[2][0, 1])
