"use client";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import type { FebSat } from "@/lib/types";

const EXAG = 8;                                 // altitude exaggeration so a 300 km orbit is visible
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

export function Earth3D({ sats, hour, height = 420 }: { sats: FebSat[]; hour: number; height?: number }) {
  const mount = useRef<HTMLDivElement | null>(null);
  const hourRef = useRef(hour);
  hourRef.current = hour;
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

    // Earth: dark sphere + lat/lon graticule + faint atmosphere shell (no external textures)
    scene.add(new THREE.Mesh(new THREE.SphereGeometry(1, 64, 48), new THREE.MeshBasicMaterial({ color: 0x0f2a4a })));
    scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.012, 48, 32), new THREE.MeshBasicMaterial({ color: 0x338ced, transparent: true, opacity: 0.12, side: THREE.BackSide })));
    const grat = new THREE.Group();
    const gm = new THREE.LineBasicMaterial({ color: 0x2c4a73, transparent: true, opacity: 0.8 });
    for (let lat = -60; lat <= 60; lat += 30) {
      const pts: THREE.Vector3[] = [];
      for (let k = 0; k <= 96; k++) { const a = (k / 96) * 2 * Math.PI; const r = Math.cos(THREE.MathUtils.degToRad(lat)); pts.push(new THREE.Vector3(r * Math.cos(a), Math.sin(THREE.MathUtils.degToRad(lat)), r * Math.sin(a)).multiplyScalar(1.001)); }
      grat.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), gm));
    }
    for (let lon = 0; lon < 360; lon += 30) {
      const pts: THREE.Vector3[] = [];
      for (let k = 0; k <= 64; k++) { const a = (k / 64) * Math.PI - Math.PI / 2; const l = THREE.MathUtils.degToRad(lon); pts.push(new THREE.Vector3(Math.cos(a) * Math.cos(l), Math.sin(a), Math.cos(a) * Math.sin(l)).multiplyScalar(1.001)); }
      grat.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), gm));
    }
    scene.add(grat);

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
      cancelAnimationFrame(raf); ro.disconnect(); controls.dispose();
      scene.traverse((o) => { const m = o as THREE.Mesh; m.geometry?.dispose?.(); const mat = m.material as THREE.Material | undefined; mat?.dispose?.(); });
      renderer.dispose(); renderer.domElement.remove();
    };
  }, [height]);

  return <div ref={mount} style={{ width: "100%", height, borderRadius: 12, overflow: "hidden", background: "radial-gradient(ellipse at 50% 40%, #101a2c, #070a11)" }} aria-label="Interactive 3D Earth with Starlink orbits (drag to rotate)" role="img" />;
}
