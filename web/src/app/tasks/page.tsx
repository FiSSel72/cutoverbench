import type { Metadata } from "next";
import Link from "next/link";
import { Tag } from "@/components/wp/Marks";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { footingValue, results, runsOf } from "@/lib/data";
import { tierNote } from "@/lib/labels";

export const metadata: Metadata = { title: "Tasks" };

export default function TasksPage() {
  const tiers = results.catalog.families[0].tiers.map((t) => t.key);
  return (
    <>
      <WpHead
        code="B"
        sub="Tasks"
        fields={[
          ["Family", results.catalog.families[0].label],
          ["Tasks", String(results.tasks.length)],
          ["Tiers", tiers.join(", ")],
          ["Generated", "From a seed: same seed, same data and answer key"],
        ]}
      />
      <h1 className="wp-title">Tasks</h1>
      <p className="wp-lede">
        {results.tasks.length} accounts-payable cutovers at {tiers.length} difficulty tiers. Each extract is
        generated from a seed, so a task always has the same data and the same answer key.
      </p>
      <Section id="b-list" title="Schedule of tasks">
        <table className="sched stack">
          <thead>
            <tr>
              <th scope="col">Task</th>
              <th scope="col">Tier</th>
              <th scope="col" className="num">Vendor records</th>
              <th scope="col" className="num">Open-item rows</th>
              <th scope="col">Currencies</th>
              <th scope="col" className="num">Defect types</th>
              <th scope="col" className="num">Runs</th>
            </tr>
          </thead>
          <tbody>
            {tiers.flatMap((tier) =>
              results.tasks
                .filter((t) => t.tier === tier)
                .map((t) => (
                  <tr key={t.id}>
                    <th scope="row">
                      <Link href={`/tasks/${t.id}/`}>{t.short}</Link>
                    </th>
                    <td data-label="Tier" className="span-all">
                      <Tag>{t.tier}</Tag>
                      <span className="sub">{tierNote(t.tier)}</span>
                    </td>
                    <td className="num" data-label="Vendor records">
                      {footingValue(t, "legacy_records")}
                      <span className="sub">{footingValue(t, "business_partners")} after dedup</span>
                    </td>
                    <td className="num" data-label="Open-item rows">
                      {footingValue(t, "legacy_rows")}
                      <span className="sub">{footingValue(t, "loaded")} to load</span>
                    </td>
                    <td data-label="Currencies">{t.currencies.join(" ")}</td>
                    <td className="num" data-label="Defect types">{t.defects.length}</td>
                    <td className="num" data-label="Runs">{runsOf({ task: t.id }).length}</td>
                  </tr>
                )),
            )}
          </tbody>
        </table>
      </Section>
    </>
  );
}
