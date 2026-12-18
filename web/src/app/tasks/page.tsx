import type { Metadata } from "next";
import Link from "next/link";
import { Kn, Tag } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { footingValue, results, runsOf } from "@/lib/data";
import { tierNote } from "@/lib/labels";
import { isReconciled, leaderboard, leaderboardRows } from "@/lib/stats";

export const metadata: Metadata = { title: "Tasks" };

export default function TasksPage() {
  const families = results.catalog.families;
  // easy to hard, as the catalog lists them, across every family
  const tiers = [...new Set(families.flatMap((f) => f.tiers.map((t) => t.key)))];
  const tasks = tiers.flatMap((tier) => results.tasks.filter((t) => t.tier === tier));
  const agents = leaderboardRows(leaderboard(results)).map((r) => r.agent);
  const heldout = results.tasks.filter((t) => t.split === "heldout").length;

  return (
    <>
      <WpHead
        code="B"
        sub="Tasks"
        fields={[
          ["Family", families.map((f) => f.label).join(", ")],
          ["Tasks", heldout ? `${results.tasks.length}, ${heldout} held out` : String(results.tasks.length)],
          ["Tiers", tiers.join(", ")],
          ["Generated", "From a seed: same seed, same data and answer key"],
        ]}
      />
      <h1 className="wp-title">Tasks</h1>
      <p className="wp-lede">
        {results.tasks.length} accounts-payable cutovers at {tiers.length} difficulty tiers. Each extract is generated
        from a seed, so a task always has the same data and the same answer key.
        {heldout > 0 && " Held-out tasks publish no seed, so no agent can rebuild their answer keys."}
      </p>
      <Section id="b-list" title="Schedule of tasks" sub="Counts from each task's footing; runs reconciled per agent.">
        <ScrollRegion label="Tasks" sticky>
          <table className="sched stack">
            <thead>
              <tr>
                <th scope="col">Task</th>
                <th scope="col">Tier</th>
                <th scope="col" className="num">
                  Vendor records
                </th>
                <th scope="col" className="num">
                  Open-item rows
                </th>
                <th scope="col">Currencies</th>
                <th scope="col" className="num">
                  Defect types
                </th>
                <th scope="col">Runs reconciled</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((t) => {
                const runs = runsOf({ task: t.id });
                const ran = agents.filter((a) => runs.some((r) => r.agent_key === a.key));
                return (
                  <tr key={t.id}>
                    <th scope="row">
                      <Link href={`/tasks/${t.id}/`}>{t.short}</Link>
                      <span className="sub">{t.split === "heldout" ? "held-out" : "public"}</span>
                    </th>
                    <td data-label="Tier" className="span-all">
                      <Tag>{t.tier}</Tag>
                      <span className="sub">{tierNote(t.tier)}</span>
                    </td>
                    <td className="num" data-label="Vendor records">
                      {footingValue(t, "legacy_records") ?? "n/a"}
                      <span className="sub">{footingValue(t, "business_partners") ?? "n/a"} after dedup</span>
                    </td>
                    <td className="num" data-label="Open-item rows">
                      {footingValue(t, "legacy_rows") ?? "n/a"}
                      <span className="sub">{footingValue(t, "loaded") ?? "n/a"} to load</span>
                    </td>
                    <td data-label="Currencies">{t.currencies.join(" ")}</td>
                    <td className="num" data-label="Defect types">
                      {t.defects.length}
                    </td>
                    <td data-label="Runs reconciled">
                      {ran.length === 0 ? (
                        "No runs yet"
                      ) : (
                        <ul className="runs-by-agent">
                          {ran.map((a) => {
                            const mine = runs.filter((r) => r.agent_key === a.key);
                            return (
                              <li key={a.key}>
                                {a.display_name} <Kn cell={{ k: mine.filter(isReconciled).length, n: mine.length }} />
                              </li>
                            );
                          })}
                        </ul>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollRegion>
      </Section>
    </>
  );
}
