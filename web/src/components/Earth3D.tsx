"use client";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { feature } from "topojson-client";
import type { FebSat } from "@/lib/types";
import { gmstRad, sunEci } from "@/lib/astro";

export const EXAG = 3;                          // altitude exaggeration (1 = true scale, where a 300 km orbit hugs the surface)
const R = (alt: number) => 1 + (alt / 6378) * EXAG;

function altAt(s: FebSat, h: number): number | null {
  const t = s.t, a = s.alt;
  if (!t.length || h < t[0]) return null;
  if (h > t[t.length - 1]) return s.status === "lost" ? null : a[a.length - 1];   // lost: gone after its last TLE
  let lo = 0, hi = t.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (t[m] <= h) lo = m; else hi = m; }
  const f = (h - t[lo]) / (t[hi] - t[lo] || 1);
  return a[lo] + f * (a[hi] - a[lo]);
}

/** Orbit-plane basis from inclination and RAAN (degrees). */
function basis(inc: number, raan: number) {
  const i = THREE.MathUtils.degToRad(inc), O = THREE.MathUtils.degToRad(raan);
  const p = new THREE.Vector3(Math.cos(O), 0, -Math.sin(O));                       // ascending node direction (y is "up")
  const n = new THREE.Vector3(Math.sin(i) * Math.sin(O), Math.cos(i), Math.sin(i) * Math.cos(O));   // orbit normal
  const q = new THREE.Vector3().crossVectors(n, p);
  return { p, q };
}

export function Earth3D({ sats, hour, t0, height = 420 }: { sats: FebSat[]; hour: number; t0: string; height?: number }) {
  const mount = useRef<HTMLDivElement | null>(null);
  const hourRef = useRef(hour);
  hourRef.current = hour;
  const t0Ref = useRef(new Date(t0).getTime());
  const satsRef = useRef(sats);
  satsRef.current = sats;

  useEffect(() => {
    const el = mount.current;
    if (!el) return;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
    camera.position.set(2.6, 1.5, 3.2);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enablePan = false; controls.minDistance = 1.8; controls.maxDistance = 7; controls.enableDamping = true;

    // Earth: real coastlines (Natural Earth 1:50m land, public domain) painted on an equirectangular canvas texture.
    // Mapping check: three.js SphereGeometry has u = (lon + 180) / 360, so a standard lon/lat texture needs no flipping,
    // and rotating the mesh about +y by GMST puts each longitude where it really is relative to the inertial frame.
    const earthMat = new THREE.MeshLambertMaterial({ color: 0x14365f });
    const earth = new THREE.Mesh(new THREE.SphereGeometry(1, 96, 64), earthMat);
    scene.add(earth);
    scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.014, 48, 32), new THREE.MeshBasicMaterial({ color: 0x338ced, transparent: true, opacity: 0.1, side: THREE.BackSide })));
    scene.add(new THREE.AmbientLight(0xffffff, 0.78));
    const sun = new THREE.DirectionalLight(0xffffff, 1.35);
    scene.add(sun);
    let disposed = false;
    const texW = el.clientWidth < 600 || renderer.capabilities.maxTextureSize < 4096 ? 2048 : 4096;
    fetch("/data/land-50m.json")
      .then((r) => r.json())
      .then((topo) => {
        if (disposed) return;
        const c = document.createElement("canvas"); c.width = texW; c.height = texW / 2;
        const g = c.getContext("2d")!;
        const X = (lon: number) => ((lon + 180) / 360) * c.width, Y = (lat: number) => ((90 - lat) / 180) * c.height;
        g.fillStyle = "#0e2d52"; g.fillRect(0, 0, c.width, c.height);
        g.strokeStyle = "rgba(255,255,255,0.07)"; g.lineWidth = 1;                                  // graticule every 30 deg
        for (let lon = -180; lon <= 180; lon += 30) { g.beginPath(); g.moveTo(X(lon), 0); g.lineTo(X(lon), c.height); g.stroke(); }
        for (let lat = -60; lat <= 60; lat += 30) { g.beginPath(); g.moveTo(0, Y(lat)); g.lineTo(c.width, Y(lat)); g.stroke(); }
        const land = feature(topo, topo.objects.land) as unknown as { features?: { geometry: GeoJSON.MultiPolygon | GeoJSON.Polygon }[]; geometry?: GeoJSON.MultiPolygon | GeoJSON.Polygon };
        const geoms = land.features ? land.features.map((f) => f.geometry) : [land.geometry!];
        g.beginPath();
        for (const geom of geoms) {
          const polys = geom.type === "Polygon" ? [geom.coordinates] : geom.coordinates;
          for (const poly of polys) for (const ring of poly) ring.forEach(([lon, lat], i) => (i ? g.lineTo(X(lon), Y(lat)) : g.moveTo(X(lon), Y(lat))));
        }
        g.fillStyle = "#3b6b58"; g.fill("evenodd");
        g.strokeStyle = "#7fb59c"; g.lineWidth = texW / 2048; g.stroke();
        const tex = new THREE.CanvasTexture(c);
        tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
        earthMat.map = tex; earthMat.color.set(0xffffff); earthMat.needsUpdate = true;
      })
      .catch(() => { /* keep the plain sphere if the land file cannot be loaded */ });

    // One ring + one marker per satellite; both are re-positioned every frame from the scrubber hour
    const items = satsRef.current.map((s, idx) => {
      const col = s.status === "lost" ? 0xe76624 : 0x338ced;
      const ring = new THREE.LineLoop(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: col, transparent: true, opacity: 0.55 }));
      const dot = new THREE.Mesh(new THREE.SphereGeometry(0.018, 12, 8), new THREE.MeshBasicMaterial({ color: col }));
      scene.add(ring); scene.add(dot);
      return { s, ring, dot, b: basis(s.inc, s.raan), phase: (idx * 2.399963) % (2 * Math.PI), lastR: -1 };
    });

    const resize = () => {
      const w = el.clientWidth; renderer.setSize(w, height); camera.aspect = w / height; camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize); ro.observe(el);

    let raf = 0;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const tick = () => {
      const h = hourRef.current;
      const when = new Date(t0Ref.current + h * 3600_000);
      earth.rotation.y = gmstRad(when);
      const [sx, sy, sz] = sunEci(when);          // equatorial inertial -> three.js axes: (x, z, -y)
      sun.position.set(sx * 10, sz * 10, -sy * 10);
      for (const it of items) {
        const alt = altAt(it.s, h);
        it.ring.visible = it.dot.visible = alt != null;
        if (alt == null) continue;
        const r = R(alt);
        if (Math.abs(r - it.lastR) > 1e-4) {            // rebuild ring only when the altitude has visibly changed
          const pts: THREE.Vector3[] = [];
          for (let k = 0; k < 128; k++) { const a = (k / 128) * 2 * Math.PI; pts.push(it.b.p.clone().multiplyScalar(Math.cos(a)).addScaledVector(it.b.q, Math.sin(a)).multiplyScalar(r)); }
          it.ring.geometry.setFromPoints(pts); it.lastR = r;
        }
        const ang = it.phase + (reduce ? 0 : performance.now() / 1000) * 0.9;     // marker spins for visual effect only
        it.dot.position.copy(it.b.p).multiplyScalar(Math.cos(ang) * r).addScaledVector(it.b.q, Math.sin(ang) * r);
      }
      controls.update();
      renderer.render(scene, camera);
      raf = requestAnimationFrame(tick);
    };
    tick();
    return () => {
      disposed = true; cancelAnimationFrame(raf); ro.disconnect(); controls.dispose();
      scene.traverse((o) => { const m = o as THREE.Mesh; m.geometry?.dispose?.(); const mat = m.material as (THREE.Material & { map?: THREE.Texture | null }) | undefined; mat?.map?.dispose?.(); mat?.dispose?.(); });
      renderer.dispose(); renderer.domElement.remove();
    };
  }, [height]);

  return <div ref={mount} style={{ width: "100%", height, borderRadius: 12, overflow: "hidden", background: "radial-gradient(ellipse at 50% 40%, #101a2c, #070a11)" }} aria-label="Interactive 3D Earth with Starlink orbits (drag to rotate)" role="img" />;
}
