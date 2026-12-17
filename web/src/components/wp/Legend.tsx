import { LetterMark, Tick } from "./Marks";

/** The key to every mark on the page. Shown on every page that uses marks. */
export function Legend() {
  return (
    <section className="legend" aria-labelledby="legend-h">
      <h2 className="wp-h" id="legend-h">
        Tickmarks
      </h2>
      <ul>
        <li>
          <Tick kind="pass" />
          <span>Agreed to the hidden answer key: the check passed on every run.</span>
        </li>
        <li>
          <Tick kind="fail" />
          <span>Exception: the check failed. Any exception means the run is not reconciled.</span>
        </li>
        <li>
          <Tick kind="partial" />
          <span>Passed on some runs, failed on others.</span>
        </li>
        <li>
          <Tick kind="error" />
          <span>Errored run. Counted as failed, never dropped.</span>
        </li>
        <li>
          <LetterMark letter="F" />
          <span>Footed: the rows above add up to this total.</span>
        </li>
        <li>
          <LetterMark letter="R" />
          <span>Recomputed by the verifier from its own hidden copy of the extract.</span>
        </li>
      </ul>
    </section>
  );
}
