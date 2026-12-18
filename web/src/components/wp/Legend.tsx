import { Gates, LetterMark, Tick } from "./Marks";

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
          <span>Agreed to the hidden answer key: passed on every run counted.</span>
        </li>
        <li>
          <Tick kind="fail" />
          <span>Exception: failed on every run counted. Any exception means the run is not reconciled.</span>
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
          <Tick kind="none" />
          <span>Not run: no runs to count.</span>
        </li>
        <li>
          <Gates checks={[1, 1, 0]} />
          <span>One block per check, in verifier order: tall and filled passed, short and outlined failed.</span>
        </li>
        <li>
          <LetterMark letter="F" />
          <span>Footed: the rows above add up to this total.</span>
        </li>
        <li>
          <LetterMark letter="R" />
          <span>From the hidden answer key, which only the verifier holds.</span>
        </li>
      </ul>
    </section>
  );
}
