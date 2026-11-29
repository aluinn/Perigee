"use client";
import { useEffect, useState } from "react";

export function useJson<T>(path: string): { data: T | null; error: string | null } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    fetch(path)
      .then((r) => { if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json(); })
      .then((d) => live && setData(d))
      .catch((e) => live && setError(String(e)));
    return () => { live = false; };
  }, [path]);
  return { data, error };
}

/** Width of an element, kept current by ResizeObserver. Uses a callback ref so it also works when the
 *  element only mounts later (e.g. after data has loaded), so SVG text stays legible on phones. */
export function useWidth(): [(el: HTMLDivElement | null) => void, number] {
  const [el, setEl] = useState<HTMLDivElement | null>(null);
  const [w, setW] = useState(320);
  useEffect(() => {
    if (!el) return;
    const measure = () => setW(Math.max(280, el.clientWidth));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [el]);
  return [setEl, w];
}
