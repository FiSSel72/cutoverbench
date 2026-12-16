import type { Metadata } from "next";
import Link from "next/link";
import { results, runsForTask } from "@/lib/data";
import { shortTask } from "@/lib/format";
import { TIER_NOTES } from "@/lib/labels";

export const metadata: Metadata = { title: "Tasks" };

export default function TasksPage() {
  const tiers = ["easy", "medium", "hard"] as const;
  return (
    <>
      <h1 className="text-3xl font-bold">Tasks</h1>
      <p className="mt-3 max-w-[40rem] text-muted">
        Six accounts-payable cutovers at three difficulty tiers. Each is generated from a seed, so the same
        task always has the same data and the same answer key.
      </p>
      <div className="-mx-5 mt-8 overflow-x-auto px-5 sm:mx-0 sm:px-0">
        <table className="ledger min-w-[44rem]">
          <thead>
            <tr>
              <th scope="col">Task</th>
              <th scope="col">Tier</th>
              <th scope="col" className="num">
                Vendor records
              </th>
              <th scope="col" className="num">
                Open items
              </th>
              <th scope="col">Currencies</th>
              <th scope="col" className="num">
                Defect types
              </th>
              <th scope="col" className="num">
                Runs
              </th>
            </tr>
          </thead>
          <tbody>
            {tiers.flatMap((tier) =>
              results.tasks
                .filter((t) => t.tier === tier)
                .map((t) => (
                  <tr key={t.id}>
                    <td>
                      <Link href={`/tasks/${t.id}/`} className="figure font-semibold">
                        {shortTask(t.id)}
                      </Link>
                    </td>
                    <td>
                      {t.tier}
                      <span className="block max-w-[16rem] text-sm text-muted">{TIER_NOTES[t.tier]}</span>
                    </td>
                    <td className="num figure">
                      {t.counts.legacy_vendors}
                      <span className="block text-sm text-muted">{t.counts.partners} after dedup</span>
                    </td>
                    <td className="num figure">
                      {t.counts.legacy_rows}
                      <span className="block text-sm text-muted">{t.counts.items} valid</span>
                    </td>
                    <td className="figure">{t.currencies.join(" ")}</td>
                    <td className="num figure">{t.defects.length}</td>
                    <td className="num figure">{runsForTask(t.id).length}</td>
                  </tr>
                )),
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
