import type { Metadata } from "next";
import { Legend } from "@/components/wp/Legend";
import { Kn } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { CHECKS, results } from "@/lib/data";
import { agentName, checkName } from "@/lib/labels";
import { defectCatch, leaderboard } from "@/lib/stats";

export const metadata: Metadata = { title: "Defects" };

export default function DefectsPage() {
  const agents = leaderboard(results.runs, CHECKS);
  const defects = results.catalog.defects;
  return (
    <>
      <WpHead
        code="D"
        sub="Defects"
        fields={[
          ["Defect types", String(defects.length)],
          ["Seeded by", "The generator, after it records the answer"],
          ["Counted as caught", "Every check that targets it passed"],
          ["Runs", String(results.runs.length)],
        ]}
      />
      <h1 className="wp-title">Defects</h1>
      <p className="wp-lede">
        The {defects.length} kinds of dirty data seeded into the extracts, and how often each agent handled
        them. A defect counts as handled in a run when every check that targets it passed.
      </p>
      <Section id="d1" sref="D-1" title="Defect register">
        <ScrollRegion label="Defects by agent" sticky>
          <table className="sched sched--matrix">
            <thead>
              <tr>
                <th scope="col">Defect</th>
                <th scope="col">Caught by</th>
                {agents.map((a) => (
                  <th key={a.key} scope="col">{agentName(a.key)}</th>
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
                  {agents.map((a) => {
                    const { caught, total } = defectCatch(
                      d,
                      results.tasks,
                      results.runs.filter((r) => r.agent_key === a.key),
                    );
                    return (
                      <td key={a.key}>
                        <Kn cell={{ k: caught, n: total }} />
                      </td>
                    );
                  })}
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
