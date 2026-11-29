import type { Results } from "@/lib/types";

/** Median absolute altitude error at +10 d by scenario: how much worse does the model get without hindsight? */
export function ForecastBars({ results, width }: { results: Results; width: number }) {
  const rows = [
    { k: "actual", label: "Actual indices (hindsight)", c: "var(--orange)" },
    { k: "persist", label: "Forecast: persistence", c: "var(--aqua)" },
    { k: "recur27", label: "Forecast: 27-day recurrence", c: "#8a97ad" },
  ];
  const vals = rows.map((r) => results.scenarios[r.k]?.med_abs_err_10d_km ?? null);
  const max = Math.max(...vals.map((v) => v ?? 0), 0.01);
  const w = Math.min(width, 640), left = Math.min(190, w * 0.38), bar = 22, gap = 14, h = rows.length * (bar + gap) + 8;
  return (
    <svg width={w} height={h} role="img" aria-label="Median absolute altitude error 10 days after storm onset, by scenario">
      {rows.map((r, i) => {
        const v = vals[i]; const y = i * (bar + gap) + 4; const len = v == null ? 0 : ((w - left - 70) * v) / max;
        return (<g key={r.k}>
          <text x={left - 8} y={y + bar / 2 + 4} fill="var(--text-2)" fontSize="11" textAnchor="end">{r.label}</text>
          <rect x={left} y={y} width={Math.max(2, len)} height={bar} rx="4" fill={r.c} />
          <text x={left + len + 6} y={y + bar / 2 + 4} fill="var(--text)" fontSize="11">{v == null ? "n/a" : `${v.toFixed(2)} km`}</text>
        </g>);
      })}
    </svg>
  );
}
