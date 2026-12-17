import { CHECKS, REPO_URL, results } from "@/lib/data";

export function WpFoot() {
  const harbor = results.harness.version ? `Harbor ${results.harness.version}` : "Harbor";
  return (
    <footer className="wp-foot">
      <p>
        Results exported <time dateTime={results.generated_at}>{results.generated_at.slice(0, 10)}</time> from{" "}
        {harbor} runs. Reward is all or nothing over {CHECKS.length} checks; every other number is a diagnostic.
        Source, tasks and verifier are on <a href={REPO_URL}>GitHub</a> under the MIT license.
      </p>
    </footer>
  );
}
