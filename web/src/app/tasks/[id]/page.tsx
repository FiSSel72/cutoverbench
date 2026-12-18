import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { FootingTable } from "@/components/wp/FootingTable";
import { Legend } from "@/components/wp/Legend";
import { Gates, Tag, Tick } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { agentByKey, defectByKey, familyOf, results, runsOf, taskById } from "@/lib/data";
import { pct, secs } from "@/lib/format";
import { checkName } from "@/lib/labels";
import { runVerdict, taskLede } from "@/lib/notes";
import { fileRuns, isErrored, isReconciled, leaderboard } from "@/lib/stats";
import type { Run } from "@/lib/types";

export const dynamicParams = false;

export function generateStaticParams() {
  return results.tasks.map((t) => ({ id: t.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  return { title: `Task ${taskById(id)?.short ?? id}` };
}

function Result({ run }: { run: Run }) {
  const verdict = runVerdict(results, run);
  if (verdict.kind === "errored")
    return (
      <>
        <Tick kind="error">errored</Tick> <Tag variant="fail">counted as failed</Tag>
      </>
    );
  return verdict.kind === "reconciled" ? <Tick kind="pass">reconciled</Tick> : <Tick kind="fail">not reconciled</Tick>;
}

export default async function TaskPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const task = taskById(id);
  if (!task) notFound();
  const checks = familyOf(task).checks;
  const runs = fileRuns(leaderboard(results), runsOf({ task: id }));
  const models = runs.filter((r) => agentByKey(r.agent_key)?.role !== "calibration").length;
  // register order, as on the defects page
  const defects = results.catalog.defects.filter((d) => task.defects.includes(d.key)).map((d) => defectByKey(d.key)!);
  const byAgent = [...new Set(runs.map((r) => r.agent_key))].map((key) => ({
    key,
    runs: runs.filter((r) => r.agent_key === key),
  }));
  const heldout = task.split === "heldout";

  return (
    <>
      <p className="crumb">
        <Link href="/tasks/">All tasks</Link> / {task.tier} tier
      </p>
      <WpHead
        code={`B-${task.short.split("-").at(-1)}`}
        sub="Task"
        fields={[
          ["Task", task.id],
          ["Tier, seed", heldout ? `${task.tier}, held out: seed not published` : `${task.tier}, ${task.seed}`],
          ["Currencies", task.currencies.join(" ")],
          ["Runs filed", models ? String(runs.length) : `${runs.length}, no model agent yet`],
        ]}
      />
      <h1 className="wp-title">Task {task.short}</h1>
      <p className="wp-lede">{taskLede(results, task)}</p>

      <div className="cols">
        <Section
          id="b1"
          sref="B-1"
          title="Counts the answer key expects"
          sub="Counts only. The answer key itself never leaves the verifier."
        >
          <div className="stack-tables">
            {task.footings.map((f) => (
              <FootingTable key={f.key} footing={f} caption={f.label} />
            ))}
          </div>
        </Section>

        <Section
          id="b2"
          sref="B-2"
          title="Defects in this extract"
          sub="In register order, each with the checks that catch it."
        >
          <table className="sched">
            <thead>
              <tr>
                <th scope="col">Defect</th>
                <th scope="col">Caught by</th>
              </tr>
            </thead>
            <tbody>
              {defects.map((d) => (
                <tr key={d.key}>
                  <th scope="row">
                    <Link href={`/defects/#${d.key}`}>{d.label}</Link>
                  </th>
                  <td>
                    {checks
                      .filter((c) => d.checks.includes(c))
                      .map(checkName)
                      .join(", ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      </div>

      <Section
        id="b3"
        sref="B-3"
        title="Runs filed"
        sub={
          runs.length === 0
            ? undefined
            : `${runs.length} run${runs.length === 1 ? "" : "s"}${
                models ? "" : ", all calibration agents. A model agent's runs will be listed above these"
              }. Errored runs count as failed.`
        }
      >
        {runs.length === 0 ? (
          <div className="sched-empty">
            <b>No runs yet.</b> Run an agent on this task with Harbor, then export the results.
          </div>
        ) : (
          <ScrollRegion label="Runs" sticky>
            <table className="sched stack">
              <thead>
                <tr>
                  <th scope="col">Agent</th>
                  <th scope="col">Result</th>
                  <th scope="col">Checks</th>
                  <th scope="col" className="num diag-start">
                    Open items correct
                  </th>
                  <th scope="col" className="num">
                    Unseen extract
                  </th>
                  <th scope="col" className="num">
                    Time
                  </th>
                </tr>
              </thead>
              {byAgent.map((g) => {
                const agent = agentByKey(g.key);
                const errored = g.runs.filter(isErrored).length;
                return (
                  <tbody key={g.key}>
                    <tr className="group">
                      <th colSpan={6} scope="colgroup">
                        {agent?.display_name ?? g.key}: {g.runs.filter(isReconciled).length}/{g.runs.length} reconciled
                        {errored > 0 && `, ${errored} errored`}
                      </th>
                    </tr>
                    {g.runs.map((r) => {
                      const passed = checks.filter((c) => r.checks[c] === 1).length;
                      return (
                        <tr key={r.id} className={agent?.role === "calibration" ? "ref" : undefined}>
                          <th scope="row">
                            <Link href={`/runs/${r.id}/`}>{agent?.display_name ?? r.agent}</Link>
                            <span className="sub">
                              trial {r.trial.split("__").at(-1)}
                              {agent?.role === "calibration" && ", calibration"}
                            </span>
                          </th>
                          <td data-label="Result">
                            <Result run={r} />
                          </td>
                          <td data-label="Checks">
                            <Gates checks={checks.map((c) => r.checks[c])} /> {passed}/{checks.length}
                          </td>
                          <td className="num diag diag-start" data-label="Open items correct">
                            {pct(r.metrics.item_accuracy, 1)}
                          </td>
                          <td className="num diag" data-label="Unseen extract">
                            {pct(r.metrics["hidden.item_accuracy"], 1)}
                          </td>
                          <td className="num diag" data-label="Time">
                            {secs(r.duration_sec)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                );
              })}
            </table>
          </ScrollRegion>
        )}
      </Section>

      <Legend />
    </>
  );
}
