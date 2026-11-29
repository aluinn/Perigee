/** Low-precision astronomy for orienting the globe. Accuracy ~0.01 deg (Earth rotation) / ~0.01 deg (Sun), far better than needed. */

const jd = (d: Date) => d.getTime() / 86400000 + 2440587.5;

/** Greenwich Mean Sidereal Time in radians (same formula as the Python side, analysis/src/perigee/orbitdecay.py). */
export function gmstRad(d: Date): number {
  const deg = (280.46061837 + 360.98564736629 * (jd(d) - 2451545.0)) % 360;
  return (((deg + 360) % 360) * Math.PI) / 180;
}

/** Unit vector toward the Sun in the equatorial inertial frame (x = vernal equinox, z = north), Astronomical Almanac low-precision formula. */
export function sunEci(d: Date): [number, number, number] {
  const n = jd(d) - 2451545.0;
  const L = (280.46 + 0.9856474 * n) % 360;
  const g = (((357.528 + 0.9856003 * n) % 360) * Math.PI) / 180;
  const lam = ((L + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * Math.PI) / 180;
  const eps = ((23.439 - 0.0000004 * n) * Math.PI) / 180;
  return [Math.cos(lam), Math.cos(eps) * Math.sin(lam), Math.sin(eps) * Math.sin(lam)];
}

/** Sub-solar point (degrees), for sanity checks. */
export function subsolar(d: Date): { lat: number; lon: number } {
  const [x, y, z] = sunEci(d);
  const lat = (Math.asin(z) * 180) / Math.PI;
  let lon = ((Math.atan2(y, x) - gmstRad(d)) * 180) / Math.PI;
  lon = ((((lon + 180) % 360) + 360) % 360) - 180;
  return { lat, lon };
}
