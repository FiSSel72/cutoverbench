import type { Metadata } from "next";
import { DefectMatrix } from "@/components/results/Matrices";
import { Legend } from "@/components/wp/Legend";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { ALL_CHECKS, results } from "@/lib/data";
import { listText } from "@/lib/format";
import { checkName } from "@/lib/labels";
import { leaderboard, leaderboardRows } from "@/lib/stats";

export const metadata: Metadata = { title: "Defects" };

export default function DefectsPage() {
  const board = leaderboard(results);
  const rows = leaderboardRows(board);
  const scope = new Set(board.taskIds);
  const { defects } = results.catalog;
  const tiers = [...new Set(results.catalog.families.flatMap((f) => f.tiers.map((t) => t.key)))];
  const examples = results.showcase.examples;

  return (
    <>
      <WpHead
        code="D"
        sub="Defects"
        fields={[
          ["Defect types", String(defects.length)],
          ["Tasks", `${results.tasks.length} (${tiers.join(", ")})`],
          ["Examples", `Showcase seed ${results.showcase.seed}, not a graded task`],
          ["As of", results.generated_at.slice(0, 10)],
        ]}
      />
      <h1 className="wp-title">The ways the extract is wrong</h1>
      <p className="wp-lede">
        Each defect is injected into a copy of the correct data, so the answer key is right by construction. Harder
        tiers add more of them. A check can target several defects, so a passed check is evidence a defect was
        handled, not proof on its own.
      </p>

      <Section id="d1" sref="D-1" title="Defect register">
        <ScrollRegion label="Defect register">
          <table className="sched stack">
            <thead>
              <tr>
                <th scope="col">Defect</th>
                <th scope="col">What it looks like</th>
                <th scope="col">What a naive migration does</th>
                <th scope="col">Caught by</th>
              </tr>
            </thead>
            <tbody>
              {defects.map((d) => {
                const tasks = results.tasks.filter((t) => t.defects.includes(d.key));
                const inTiers = tiers.filter((tier) => tasks.some((t) => t.tier === tier));
                return (
                  <tr key={d.key} id={d.key}>
                    <th scope="row">
                      {d.label}
                      <span className="sub">
                        in {tasks.length} of {results.tasks.length} tasks
                        {inTiers.length > 0 && ` (${listText(inTiers)})`}
                      </span>
                    </th>
                    <td data-label="What it looks like">
                      {d.looks_like}
                      {examples[d.key] && <span className="sub">Showcase: {examples[d.key]}</span>}
                    </td>
                    <td data-label="What a naive migration does">{d.naive_does}</td>
                    <td data-label="Caught by">
                      {ALL_CHECKS.filter((c) => d.checks.includes(c))
                        .map(checkName)
                        .join(", ")}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollRegion>
      </Section>

      <Section
        id="d2"
        sref="D-2"
        title="Defects handled, by agent"
        sub="Runs in which every check that targets the defect passed, out of runs on tasks seeded with it."
      >
        <DefectMatrix results={results} rows={rows} scope={scope} />
      </Section>

      <Legend />
    </>
  );
}
