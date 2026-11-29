# Perigee: project rules for Claude

Owner: Aluinn McDonald (History & Philosophy of Science undergrad, no coding background).
Repo: https://github.com/aluinn/Perigee. Goal: a rigorous portfolio project for space-startup internships.
Research question: How well can we predict LEO orbital decay during geomagnetic storms using only public data, and where does the model fail?
Case studies: (1) Feb 2022 Starlink Group 4-7 loss, (2) May 2024 superstorm.

## Working with the owner
- Explain in plain English. Never assume tool knowledge; say what to install or click.
- Work in phases (0-7). STOP for review after each. End each phase with a short plain-English summary of what the numbers mean.
- Never commit or push without telling the owner what is in the commit. Confirm the remote is https://github.com/aluinn/Perigee before pushing.

## Rigor rules
- Every claim is validated against real data with honest error bars.
- NEVER guess NORAD IDs from memory. Look them up via Space-Track / CelesTrak SATCAT by launch date and designator, and show the list for sanity-checking.
- Never silently drop data: log and report every exclusion.
- State every assumption and limitation in the README. Cite all data sources and papers. Flag uncertainty instead of guessing.
- Unit tests for core calculations (TLE to altitude, density lookup, propagation sanity vs a known case).
- Reproducible: `make reproduce` re-runs the pipeline from cached data.

## Data and secrets
- Space-Track credentials come from `.env` (see `.env.example`). Never commit `.env`.
- Respect Space-Track rate limits. Cache every download locally; never re-download.
- Do NOT commit raw Space-Track TLEs. Commit only derived results (predictions, errors, downsampled curves).
- Sources: Space-Track (gp_history, decay), CelesTrak SATCAT, GFZ Potsdam / NOAA SWPC (Kp/Ap, F10.7).
- Libraries: `sgp4`, `pymsis`. Verify they are current; if an alternative is chosen, explain why.

## Layout
- `analysis/`: Python pipeline, local only. `web/`: Next.js, the only thing deployed (Vercel root = `/web`).
- `docs/figures/`: generated charts and screenshots used in the README (relative paths).
- Web app is fully static: only precomputed JSON in `web/public/data`, no Python, no Space-Track calls, no runtime secrets. Keep payload under ~10 MB and report the size after export.
- Run `npm run build` in `web/` before any deploy.

## Licensing
MIT covers code and derived results only; underlying data stays under the providers' terms (Space-Track, CelesTrak, NOAA, GFZ).

## Note on Next.js
`web/` uses a newer Next.js than older docs describe. Check `web/node_modules/next/dist/docs/` before relying on memory.
