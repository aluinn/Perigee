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


const EARTH_VS = `
  varying vec2 vUv; varying vec3 vN; varying vec3 vW;
  void main() {
    vUv = uv;
    vN = normalize(mat3(modelMatrix) * normal);            // world-space normal (the mesh rotates with the Earth)
    vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;
const EARTH_FS = `
  uniform sampler2D uMap; uniform sampler2D uSpec; uniform vec3 uSun;
  varying vec2 vUv; varying vec3 vN; varying vec3 vW;
  void main() {
    vec3 N = normalize(vN), L = normalize(uSun), V = normalize(cameraPosition - vW);
    float d = dot(N, L);
    vec3 base = texture2D(uMap, vUv).rgb;
    float water = texture2D(uSpec, vUv).r;                       // 1 = ocean, 0 = land
    vec3 day = base * (0.30 + 0.95 * max(d, 0.0));
    vec3 night = base * 0.085 + vec3(0.006, 0.012, 0.03);
    vec3 col = mix(night, day, smoothstep(-0.10, 0.16, d));
    col += vec3(1.0, 0.52, 0.25) * 0.075 * exp(-pow(d / 0.075, 2.0)) * (0.4 + 0.6 * water);   // twilight band
    vec3 H = normalize(L + V);
    col += vec3(0.85, 0.93, 1.0) * pow(max(dot(N, H), 0.0), 120.0) * water * step(0.0, d) * 0.5;  // sun glint on the sea
    gl_FragColor = vec4(col, 1.0);
    #include <colorspace_fragment>
  }`;
const ATMO_VS = `
  varying vec3 vNv; varying vec3 vW;
  void main() {
    vNv = normalize(normalMatrix * normal);
    vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;
const ATMO_FS = `
  uniform vec3 uSun; varying vec3 vNv; varying vec3 vW;
  void main() {
    float c = dot(normalize(vNv), vec3(0.0, 0.0, 1.0));
    float glow = pow(max(0.78 - c, 0.0), 3.4) * smoothstep(0.0, 0.2, -c);
    float lit = 0.22 + 0.78 * smoothstep(-0.45, 0.55, dot(normalize(vW), normalize(uSun)));
    gl_FragColor = vec4(vec3(0.26, 0.56, 1.0) * glow * lit * 1.5, 1.0);
  }`;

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
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x080c14);      // opaque: additive atmosphere blending misbehaves on a transparent canvas
    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 200);
    camera.position.set(2.6, 1.5, 3.2);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enablePan = false; controls.minDistance = 1.8; controls.maxDistance = 7; controls.enableDamping = true;

    // Earth: real coastlines (Natural Earth 1:50m land, public domain) painted on an equirectangular canvas texture.
    // Mapping check: three.js SphereGeometry has u = (lon + 180) / 360, so a standard lon/lat texture needs no flipping,
    // and rotating the mesh about +y by GMST puts each longitude where it really is relative to the inertial frame.
    const blank = new THREE.DataTexture(new Uint8Array([14, 45, 82, 255]), 1, 1); blank.colorSpace = THREE.SRGBColorSpace; blank.needsUpdate = true;
    const blankSpec = new THREE.DataTexture(new Uint8Array([255, 255, 255, 255]), 1, 1); blankSpec.needsUpdate = true;
    const uniforms = { uMap: { value: blank as THREE.Texture }, uSpec: { value: blankSpec as THREE.Texture }, uSun: { value: new THREE.Vector3(1, 0, 0) } };
    const earth = new THREE.Mesh(new THREE.SphereGeometry(1, 128, 96), new THREE.ShaderMaterial({ uniforms, vertexShader: EARTH_VS, fragmentShader: EARTH_FS }));
    scene.add(earth);
    scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.09, 96, 64), new THREE.ShaderMaterial({
      uniforms: { uSun: uniforms.uSun }, vertexShader: ATMO_VS, fragmentShader: ATMO_FS, side: THREE.BackSide, blending: THREE.AdditiveBlending, transparent: true, depthWrite: false,
    })));
    // Fixed stars (the scene is inertial, so stars correctly stay put while the Earth turns). Decorative: random, not a catalogue.
    const starPos: number[] = [], starCol: number[] = [];
    let seed = 12345; const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
    for (let i = 0; i < 1800; i++) {
      const z = rnd() * 2 - 1, a = rnd() * 2 * Math.PI, r = Math.sqrt(1 - z * z), b = 0.35 + 0.65 * rnd() ** 2;
      starPos.push(60 * r * Math.cos(a), 60 * z, 60 * r * Math.sin(a)); starCol.push(b, b, b * (0.9 + 0.1 * rnd()));
    }
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute("position", new THREE.Float32BufferAttribute(starPos, 3)); starGeo.setAttribute("color", new THREE.Float32BufferAttribute(starCol, 3));
    scene.add(new THREE.Points(starGeo, new THREE.PointsMaterial({ size: 1.4, sizeAttenuation: false, vertexColors: true, transparent: true, opacity: 0.9, depthWrite: false })));

    let disposed = false;
    const loaded: THREE.Texture[] = [];
    const texW = el.clientWidth < 600 || renderer.capabilities.maxTextureSize < 4096 ? 2048 : 4096;
    fetch("/data/land-50m.json")
      .then((r) => r.json())
      .then((topo) => {
        if (disposed) return;
        const W = texW, H = texW / 2;
        const land = feature(topo, topo.objects.land) as unknown as { features?: { geometry: GeoJSON.MultiPolygon | GeoJSON.Polygon }[]; geometry?: GeoJSON.MultiPolygon | GeoJSON.Polygon };
        const geoms = land.features ? land.features.map((f) => f.geometry) : [land.geometry!];
        const X = (lon: number) => ((lon + 180) / 360) * W, Y = (lat: number) => ((90 - lat) / 180) * H;
        const tracePath = (g: CanvasRenderingContext2D) => {
          g.beginPath();
          for (const geom of geoms) {
            const polys = geom.type === "Polygon" ? [geom.coordinates] : geom.coordinates;
            for (const poly of polys) for (const ring of poly) ring.forEach(([lon, lat], i) => (i ? g.lineTo(X(lon), Y(lat)) : g.moveTo(X(lon), Y(lat))));
          }
        };
        // colour map
        const c = document.createElement("canvas"); c.width = W; c.height = H;
        const g = c.getContext("2d")!;
        const sea = g.createLinearGradient(0, 0, 0, H); sea.addColorStop(0, "#0f3560"); sea.addColorStop(0.5, "#0b3a6b"); sea.addColorStop(1, "#0f3560");
        g.fillStyle = sea; g.fillRect(0, 0, W, H);
        g.strokeStyle = "rgba(255,255,255,0.05)"; g.lineWidth = 1;                                   // graticule every 30 deg
        for (let lon = -180; lon <= 180; lon += 30) { g.beginPath(); g.moveTo(X(lon), 0); g.lineTo(X(lon), H); g.stroke(); }
        for (let lat = -60; lat <= 60; lat += 30) { g.beginPath(); g.moveTo(0, Y(lat)); g.lineTo(W, Y(lat)); g.stroke(); }
        tracePath(g);
        g.save(); g.shadowColor = "rgba(80,190,215,0.75)"; g.shadowBlur = W / 120; g.fillStyle = "#3f7a62"; g.fill("evenodd"); g.restore();   // shallow-water glow
        g.fillStyle = "#3f7a62"; g.fill("evenodd");
        g.save(); tracePath(g); g.clip("evenodd");                                                   // Antarctica is ice: white south of 62S
        const ice = g.createLinearGradient(0, Y(-60), 0, Y(-72)); ice.addColorStop(0, "rgba(235,244,250,0)"); ice.addColorStop(1, "rgba(235,244,250,0.95)");
        g.fillStyle = ice; g.fillRect(0, Y(-60), W, H - Y(-60)); g.restore();
        tracePath(g); g.strokeStyle = "rgba(170,225,205,0.75)"; g.lineWidth = Math.max(1, W / 2600); g.stroke();
        const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
        // land mask for the sea glint (white = ocean)
        const c2 = document.createElement("canvas"); c2.width = W / 2; c2.height = H / 2;
        const g2 = c2.getContext("2d")!; g2.fillStyle = "#fff"; g2.fillRect(0, 0, c2.width, c2.height);
        g2.scale(0.5, 0.5); tracePath(g2); g2.fillStyle = "#000"; g2.fill("evenodd");
        const spec = new THREE.CanvasTexture(c2);
        loaded.push(tex, spec); uniforms.uMap.value = tex; uniforms.uSpec.value = spec;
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
      uniforms.uSun.value.set(sx, sz, -sy).normalize();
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
      disposed = true; loaded.forEach((t) => t.dispose()); blank.dispose(); blankSpec.dispose(); cancelAnimationFrame(raf); ro.disconnect(); controls.dispose();
      scene.traverse((o) => { const m = o as THREE.Mesh; m.geometry?.dispose?.(); const mat = m.material as THREE.Material | undefined; mat?.dispose?.(); });
      renderer.dispose(); renderer.domElement.remove();
    };
  }, [height]);

  return <div ref={mount} style={{ width: "100%", height, borderRadius: 12, overflow: "hidden", background: "#080c14" }} aria-label="Interactive 3D Earth with Starlink orbits (drag to rotate)" role="img" />;
}
