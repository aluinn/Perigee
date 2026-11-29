import { StormReplay } from "@/components/StormReplay";
import { PredictionChart } from "@/components/PredictionChart";
import { ResultsTable } from "@/components/ResultsTable";
import { HeadlineStats, ForecastSection } from "@/components/Headline";

const GH = "https://github.com/aluinn/Perigee";

export default function Home() {
  return (
    <main>
      <div className="wrap" style={{ paddingTop: "3rem", paddingBottom: "1.5rem" }}>
        <p className="small muted" style={{ letterSpacing: ".12em", textTransform: "uppercase", marginBottom: ".6rem" }}>Perigee · orbital decay backtest</p>
        <h1>Predicting satellite decay during geomagnetic storms</h1>
        <p className="lede">
          When the Sun throws a magnetic storm at Earth, the upper atmosphere swells and satellites in low orbit feel more drag. In Feb 2022 that
          cost SpaceX most of a Starlink batch. How well can <em>public data alone</em> predict this, and where does the model fail?
        </p>
        <HeadlineStats />
        <p className="small muted">
          Two backtests: the Feb 2022 Starlink loss and the May 2024 superstorm. Data: Space-Track TLEs, GFZ Potsdam Kp/F10.7, MSIS density.
          <a href={GH}> Code and full write-up on GitHub</a>.
        </p>
      </div>

      <section><div className="wrap">
        <h2>Feb 2022: the Starlink loss, replayed</h2>
        <p className="muted">Drag the scrubber or press play. Orange satellites re-entered; blue ones survived. The strip underneath is the Kp storm index on the same clock.</p>
        <StormReplay />
        <p className="note" style={{ marginTop: "1rem" }}>
          <strong>What the public data can and cannot say.</strong> Space-Track has no TLEs for this batch before 5 Feb, so a true pre-storm
          backtest is impossible. Only 6 of the ~38 lost satellites were ever catalogued. We fit one well-tracked satellite after the fact and
          find the modelled storm adds only hours to re-entry. A published physics-based study (Fang et al. 2022) reports a much larger density jump and
          notes that empirical models tend to underestimate this storm, which is consistent with what we see; in May 2024 MSIS errs the other way.
        </p>
      </div></section>

      <section><div className="wrap">
        <h2>May 2024: prediction vs reality</h2>
        <p className="muted">
          The ballistic coefficient (how “draggy” a satellite is) is fitted on the 30 days <em>before</em> 10 May, then the model is run through the
          G5 superstorm using the real indices. Pick a satellite; the toggle switches between absolute altitude and change since 10 May.
        </p>
        <PredictionChart />
      </div></section>

      <section><div className="wrap">
        <h2>Forecast mode: what if the storm can’t be seen coming?</h2>
        <p className="muted">
          Same fitted satellites, but the model only gets what was knowable at 00:00 UTC on 10 May: today’s activity held constant (persistence), or
          the values from 27 days earlier (one solar rotation). The storm is not in either forecast.
        </p>
        <ForecastSection />
        <p className="note" style={{ marginTop: "1rem" }}>
          <strong>Careful with this one.</strong> At +3 days the forecasts are not worse than the hindsight run, but that is{" "}
          <em>not</em> skill: with real indices the model over-reacts to the storm, while the forecasts miss it, and the two errors have opposite signs.
        </p>
      </div></section>

      <section><div className="wrap">
        <h2>Every modelled satellite</h2>
        <ResultsTable />
      </div></section>

      <section><div className="wrap">
        <h2>Where the model fails</h2>
        <ul className="muted" style={{ paddingLeft: "1.2rem", maxWidth: "75ch" }}>
          <li><strong>Most satellites can’t be modelled with drag alone.</strong> Starlinks thrust to hold altitude; many high satellites barely decay in 30 days, so their drag cannot be measured above TLE noise.</li>
          <li><strong>Storm response is systematically too strong</strong> (~28% too much altitude lost 10–14 May) and the spread is tight, so it looks like a shared bias, not noise. NRLMSISE-00 is similar (~36%), so it is not one model version.</li>
          <li><strong>Decay dates are early by weeks</strong> for the satellites that fall in the window, and some satellites are predicted to survive months past their real decay.</li>
          <li><strong>Constant ballistic coefficient</strong> ignores changing attitude and drag area (some small satellites vary theirs on purpose), and the fitted value silently absorbs any average density error.</li>
          <li><strong>TLEs are not measurements.</strong> They are smoothed fits with their own noise and gaps; the storm signal for high satellites is centimetres.</li>
        </ul>
        <p className="small muted">The GitHub README states every assumption, threshold and limitation, with citations.</p>
      </div></section>

      <footer><div className="wrap">
        <p>Perigee · <a href={GH}>github.com/aluinn/Perigee</a> · MIT-licensed code and derived results; underlying data remains subject to Space-Track, CelesTrak, NOAA and GFZ terms.</p>
        <p>Not for operational use. Built by Aluinn McDonald.</p>
      </div></footer>
    </main>
  );
}
