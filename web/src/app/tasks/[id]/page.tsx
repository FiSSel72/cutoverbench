import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CheckPips, Reward } from "@/components/Marks";
import { getTask, results, runsForTask } from "@/lib/data";
import { agentLabel, secs, shortTask } from "@/lib/format";
import { TIER_NOTES } from "@/lib/labels";

export const dynamicParams = false;

export function generateStaticParams() {
  return results.tasks.map((t) => ({ id: t.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  return { title: `Task ${shortTask(id)}` };
}

export default async function TaskPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const task = getTask(id);
  if (!task) notFound();
  const runs = runsForTask(id);
  const defects = results.defects.filter((d) => task.defects.includes(d.key));
  const facts: [string, string][] = [
    ["Legacy vendor records", String(task.counts.legacy_vendors)],
    ["Business partners after dedup", String(task.counts.partners)],
    ["Open-item rows in the extract", String(task.counts.legacy_rows)],
    ["Valid open items to load", String(task.counts.items)],
    ["Rows that belong in exceptions", String(task.counts.exceptions)],
    ["Currencies", task.currencies.join(" ")],
  ];

  return (
    <>
      <p className="text-sm text-muted">
        <Link href="/tasks/">Tasks</Link> / {task.tier}
      </p>
      <h1 className="figure mt-2 text-3xl font-bold">{task.id}</h1>
      <p className="mt-3 max-w-[40rem] text-muted">
        {TIER_NOTES[task.tier]} Generated from seed <span className="figure">{task.seed}</span>.
      </p>

      <div className="mt-10 grid gap-12 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <section aria-labelledby="facts">
          <h2 id="facts" className="text-lg font-bold">
            What the answer key expects
          </h2>
          <dl className="mt-3">
            {facts.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-b border-rule py-2 text-[0.9375rem]">
                <dt className="text-muted">{k}</dt>
                <dd className="figure text-right">{v}</dd>
              </div>
            ))}
          </dl>
          <h2 className="mt-8 text-lg font-bold">Defects in this extract</h2>
          <ul className="mt-3 space-y-1.5 text-[0.9375rem]">
            {defects.map((d) => (
              <li key={d.key}>
                <Link href={`/defects/#${d.key}`}>{d.label}</Link>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="runs" className="min-w-0">
          <h2 id="runs" className="text-lg font-bold">
            Runs
          </h2>
          {runs.length === 0 ? (
            <p className="mt-3 text-muted">
              No runs yet. Run an agent with Harbor, then export the results to see it here.
            </p>
          ) : (
            <div className="-mx-5 mt-3 overflow-x-auto px-5 sm:mx-0 sm:px-0">
              <table className="ledger min-w-[36rem]">
                <thead>
                  <tr>
                    <th scope="col">Agent</th>
                    <th scope="col">Result</th>
                    <th scope="col">Checks</th>
                    <th scope="col" className="num">
                      Time
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <Link href={`/runs/${r.id}/`} className="font-semibold">
                          {agentLabel(r.agent, r.model)}
                        </Link>
                      </td>
                      <td>
                        <Reward value={r.reward} />
                      </td>
                      <td>
                        <CheckPips run={r} checks={results.checks} />
                      </td>
                      <td className="num figure">{secs(r.duration_sec)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </>
  );
}
