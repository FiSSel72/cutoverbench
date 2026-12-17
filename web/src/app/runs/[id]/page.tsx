import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Reward, SignOffMark } from "@/components/Marks";
import { CHECKS, results, runById } from "@/lib/data";
import { pct, secs, shortTask, usd } from "@/lib/format";
import { agentName, checkDetail, checkName } from "@/lib/labels";

export const dynamicParams = false;

export function generateStaticParams() {
  return results.runs.map((r) => ({ id: r.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const run = runById(id);
  return { title: run ? `${agentName(run.agent_key)} on ${shortTask(run.task)}` : "Run" };
}

export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const run = runById(id);
  if (!run) notFound();

  const metrics: [string, string][] = [
    ["Duplicate pairs found (precision)", pct(run.metrics.dedup_pair_precision, 1)],
    ["Duplicate pairs found (recall)", pct(run.metrics.dedup_pair_recall, 1)],
    ["Open items correct", pct(run.metrics.item_accuracy, 1)],
    ["Open items correct on unseen extract", pct(run.metrics["hidden.item_accuracy"], 1)],
  ];
  const usage: [string, string][] = [
    ["Total time", secs(run.duration_sec)],
    ["Agent working time", secs(run.agent_sec)],
    ["Model cost", usd(run.cost_usd)],
    ["Tokens in / out", run.tokens_in == null ? "none" : `${run.tokens_in} / ${run.tokens_out ?? 0}`],
  ];

  return (
    <>
      <p className="text-sm text-muted">
        <Link href="/tasks/">Tasks</Link> / <Link href={`/tasks/${run.task}/`}>{shortTask(run.task)}</Link>
      </p>
      <h1 className="mt-2 text-3xl font-bold">
        {agentName(run.agent_key)} on <span className="figure">{shortTask(run.task)}</span>
      </h1>
      <p className="mt-3 text-lg">
        <Reward value={run.reward} />
        {run.error && (
          <span className="figure ml-3 text-fail">
            {run.error.type}
            {run.error.message && `: ${run.error.message}`}
          </span>
        )}
      </p>

      <div className="mt-10 grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,20rem)]">
        <section aria-labelledby="checks">
          <h2 id="checks" className="text-lg font-bold">
            Checks, in the order the verifier runs them
          </h2>
          <ol className="mt-3">
            {CHECKS.map((c) => {
              const ok = run.checks[c] === 1;
              return (
                <li key={c} className="flex items-start gap-4 border-b border-rule py-3">
                  <SignOffMark rate={ok ? 1 : 0} size={26} label={`${checkName(c)}: ${ok ? "passed" : "failed"}`} />
                  <div>
                    <p className="font-semibold">{checkName(c)}</p>
                    <p className="text-[0.9375rem] text-muted">{checkDetail(c)}</p>
                  </div>
                </li>
              );
            })}
          </ol>
        </section>

        <aside className="space-y-8">
          {[
            ["Diagnostics", metrics],
            ["Usage", usage],
          ].map(([title, rows]) => (
            <section key={title as string}>
              <h2 className="text-lg font-bold">{title as string}</h2>
              <dl className="mt-3">
                {(rows as [string, string][]).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-4 border-b border-rule py-2 text-[0.9375rem]">
                    <dt className="text-muted">{k}</dt>
                    <dd className="figure text-right">{v}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
          <p className="figure break-all text-xs text-muted">Harbor trial {run.trial}</p>
        </aside>
      </div>
    </>
  );
}
