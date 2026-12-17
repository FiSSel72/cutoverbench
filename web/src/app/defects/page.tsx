import type { Metadata } from "next";
import { Legend } from "@/components/wp/Legend";
import { Kn } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { results } from "@/lib/data";
import { checkName } from "@/lib/labels";
import { defectCell } from "@/lib/matrices";
import { leaderboard, leaderboardRows } from "@/lib/stats";

export const metadata: Metadata = { title: "Defects" };

export default function DefectsPage() {
  const board = leaderboard(results);
  const agents = leaderboardRows(board).map((r) => r.agent);
  const scope = new Set(board.taskIds);
  const defects = results.catalog.defects;
  return (
    <>
      <WpHead
        code="D"
        sub="Defects"
        fields={[
          ["Defect types", String(defects.length)],
          ["Seeded by", "The generator, after it records the answer"],
          ["A run counts when", "Every check that targets the defect passed"],
          ["Runs", String(results.runs.length)],
        ]}
      />
      <h1 className="wp-title">Defects</h1>
      <p className="wp-lede">
        The {defects.length} kinds of dirty data seeded into the extracts, and in how many runs every check
        that targets each one passed. Checks are shared: several defects can depend on the same check, so a
        passed check is evidence the defect was handled, not proof on its own.
      </p>
      <Section id="d1" sref="D-1" title="Defect register">
        <ScrollRegion label="Defects by agent" sticky>
          <table className="sched sched--matrix">
            <thead>
              <tr>
                <th scope="col">Defect</th>
                <th scope="col">Targeting checks</th>
                {agents.map((a) => (
                  <th key={a.key} scope="col">{a.display_name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {defects.map((d) => (
                <tr key={d.key} id={d.key}>
                  <th scope="row">
                    {d.label}
                    <span className="sub">{d.looks_like}</span>
                  </th>
                  <td>{d.checks.map(checkName).join(", ")}</td>
                  {agents.map((a) => (
                    <td key={a.key}>
                      <Kn cell={defectCell(results, a.key, d.key, scope)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      </Section>
      <Legend />
    </>
  );
}
