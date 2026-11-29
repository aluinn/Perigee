export type KpBlock = { start: string; step_h: number; kp: (number | null)[] };

export type FebSat = {
  id: number; designator: string; status: "lost" | "survived"; decay: string | null;
  inc: number; raan: number; t: number[]; alt: number[];
};
export type FebData = { t0: string; kp: KpBlock; note: string; sats: FebSat[] };

export type MaySat = {
  id: number; name: string; band: string; stratum: string;
  bc: number; alt0: number; decay: string | null; decay_err_days: number | null;
  t: number[]; obs: number[];                       // hours since t0, observed mean altitude (km)
  tp: number[];                                     // prediction grid (hours since t0)
  actual: (number | null)[]; persist: (number | null)[]; recur27: (number | null)[]; no_storm: (number | null)[];
  band_t?: number[]; band_lo?: number[]; band_hi?: number[];   // statistical (BC-fit) 5-95% band
  m: Record<string, number | null>;                 // per-sat metrics
};
export type MayData = {
  t0: string; storm_onset_h: number; ref_h: number; kp: KpBlock; sats: MaySat[];
  emp: { q10: number; q90: number; n: number; horizon_days: number };   // empirical obs/pred ratio of post-storm altitude change
};
export type Results = {
  headline: Record<string, number | string | null>;
  scenarios: Record<string, Record<string, number | null>>;
  empirical: Record<string, number | null>;
  feb: { fits: Record<string, unknown>[]; transfer: Record<string, unknown>[]; scenario: Record<string, unknown>[] };
  counts: Record<string, number>;
};
