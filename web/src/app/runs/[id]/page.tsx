import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Legend } from "@/components/wp/Legend";
import { Tag, Tick } from "@/components/wp/Marks";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { agentByKey, familyOf, results, runById, taskById } from "@/lib/data";
import { costText, pct, secs } from "@/lib/format";
import { agentName, checkDetail, checkName } from "@/lib/labels";
import { runVerdict } from "@/lib/notes";

export const dynamicParams = false;

export function generateStaticParams() {
  return results.runs.map((r) => ({ id: r.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const run = runById(id);
  return { title: run ? `${agentName(run.agent_key)} on ${taskById(run.task)?.short}` : "Run" };
}

function KeyValue({ rows }: { rows: [string, string][] }) {
  return (
    <table className="kv">
      <tbody>
        {rows.map(([k, v]) => (
          <tr key={k}>
            <td>{k}</td>
            <td>{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const run = runById(id);
  if (!run) notFound();
  const task = taskById(run.task)!;
  const agent = agentByKey(run.agent_key);
  const checks = familyOf(task).checks;
  const verdict = runVerdict(results, run);
  const reconciled = verdict.kind === "reconciled";

  return (
    <>
      <p className="crumb">
        <Link href="/tasks/">Tasks</Link> / <Link href={`/tasks/${task.id}/`}>{task.short}</Link> / run
      </p>
      <WpHead
        code="C"
        sub="Run"
        fields={[
          ["Agent", agent?.display_name ?? run.agent],
          ["Task", task.short],
          ["Harbor trial", run.trial],
          ["Started", run.started_at?.slice(0, 16).replace("T", " ") ?? "n/a"],
        ]}
      />
      <h1 className="wp-title">
        {agentName(run.agent_key)} on {task.short}
      </h1>
      {agent?.role === "calibration" && (
        <p className="wp-sub">
          <Tag variant="ref">calibration agent</Tag> {agent.note}
        </p>
      )}
      <div className={reconciled ? "verdict verdict--pass" : "verdict"}>
        <b>{verdict.kind === "errored" ? "Errored: counted as not reconciled" : reconciled ? "Reconciled" : "Not reconciled"}</b>
        {verdict.text}
        {run.error && (
          <>
            <br />
            <span className="wp-note">
              {run.error.type}
              {run.error.message && `: ${run.error.message}`}
            </span>
          </>
        )}
      </div>

      <div className="cols">
        <Section id="c1" sref="C-1" title="Checks" sub="In the order the verifier runs them.">
          <table className="sched">
            <tbody>
              {checks.map((c) => {
                const v = run.checks[c];
                return (
                  <tr key={c}>
                    <th scope="row">
                      {checkName(c)}
                      <span className="sub">{checkDetail(c)}</span>
                    </th>
                    <td className="num">
                      {v === 1 ? (
                        <Tick kind="pass">passed</Tick>
                      ) : v === 0 ? (
                        <Tick kind="fail">failed</Tick>
                      ) : (
                        <Tick kind="none">not run</Tick>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Section>
        <div>
          <Section id="c2" sref="C-2" title="Diagnostics" sub="Partial credit. These never change the result.">
            <KeyValue
              rows={[
                ["Merged pairs that are real duplicates", pct(run.metrics.dedup_pair_precision, 1)],
                ["Real duplicate pairs that were merged", pct(run.metrics.dedup_pair_recall, 1)],
                ["Open items correct", pct(run.metrics.item_accuracy, 1)],
                ["Open items correct on the unseen extract", pct(run.metrics["hidden.item_accuracy"], 1)],
              ]}
            />
          </Section>
          <Section id="c3" title="Usage">
            <KeyValue
              rows={[
                ["Total time", secs(run.duration_sec)],
                ["Agent working time", secs(run.agent_sec)],
                ["Model cost", agent ? costText(run.cost_usd, agent) : "n/a"],
                ["Tokens in / out", run.tokens_in == null ? "none" : `${run.tokens_in} / ${run.tokens_out ?? 0}`],
              ]}
            />
          </Section>
        </div>
      </div>

      <Legend />
    </>
  );
}
