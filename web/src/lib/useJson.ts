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

import { useCallback, useRef } from "react";
/** Width of an element, kept up to date by ResizeObserver (so SVG text stays legible on phones). */
export function useWidth(): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement | null>(null);
  const [w, setW] = useState(640);
  const measure = useCallback(() => { if (ref.current) setW(Math.max(280, ref.current.clientWidth)); }, []);
  useEffect(() => {
    measure();
    const ro = new ResizeObserver(measure);
    if (ref.current) ro.observe(ref.current);
    return () => ro.disconnect();
  }, [measure]);
  return [ref, w];
}
