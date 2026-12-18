import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Legend } from "@/components/wp/Legend";
import { Tick } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { agentByKey, defectByKey, familyOf, results, runById, taskById } from "@/lib/data";
import { costText, pct, secs } from "@/lib/format";
import { agentName, checkDetail, checkName } from "@/lib/labels";
import { checkNote, runLede, runVerdict, type Verdict } from "@/lib/notes";
import type { Run } from "@/lib/types";

export const dynamicParams = false;

export function generateStaticParams() {
  return results.runs.map((r) => ({ id: r.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const run = runById(id);
  return { title: run ? `${agentName(run.agent_key)} on ${taskById(run.task)?.short}` : "Run" };
}

function verdictTitle(v: Verdict): string {
  if (v.kind === "reconciled") return `Reconciled: all ${v.total} checks agreed`;
  if (v.kind === "errored") return "Not reconciled: the run errored";
  return `Not reconciled: ${v.failed} of ${v.total} checks failed`;
}

/** The line under the title: says what the title does not. */
function verdictBody(v: Verdict): string {
  if (v.kind === "reconciled") return "Every check agreed to the hidden answer key.";
  if (v.kind === "errored") return v.text;
  return `${v.total - v.failed} of ${v.total} checks agreed to the answer key.`;
}

function Mark({ value, errored }: { value: number | null | undefined; errored: boolean }) {
  if (value === 1) return <Tick kind="pass">agreed</Tick>;
  if (value === 0) return <Tick kind="fail">exception</Tick>;
  return <Tick kind={errored ? "error" : "none"}>not run</Tick>;
}

function Note({ run, check }: { run: Run; check: string }) {
  const note = checkNote(results, run, check);
  if (!note) return <>No exception.</>;
  const targets = note.targets.map((k) => defectByKey(k)!);
  if (targets.length === 0 && !note.metric) return <>No defect in this task targets this check.</>;
  return (
    <>
      {targets.length > 0 && (
        <>
          Targets in this task:{" "}
          {targets.map((d, i) => (
            <span key={d.key}>
              {i > 0 && ", "}
              <Link href={`/defects/#${d.key}`}>{d.label}</Link>
            </span>
          ))}
          .{" "}
        </>
      )}
      {note.metric}
    </>
  );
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
  const errored = verdict.kind === "errored";
  const calibration = agent?.role === "calibration";
  const tokens = run.tokens_in == null ? "not reported" : `${run.tokens_in.toLocaleString("en-US")} / ${(run.tokens_out ?? 0).toLocaleString("en-US")}`;

  return (
    <>
      <p className="crumb">
        <Link href={`/tasks/${task.id}/`}>Task {task.short}</Link> / run {run.id.slice(0, 8)}
      </p>
      <WpHead
        code={`C-${run.id.slice(0, 4)}`}
        sub="Run"
        fields={[
          ["Agent", `${agent?.display_name ?? run.agent}${calibration ? ", calibration" : ""}`],
          ["Task", <Link key="t" href={`/tasks/${task.id}/`}>{task.short}</Link>],
          ["Harbor trial", run.trial],
          [
            "Time and cost",
            `${secs(run.duration_sec)} wall, ${secs(run.agent_sec)} agent, ${agent ? costText(run.cost_usd, agent) : "cost n/a"}`,
          ],
        ]}
      />
      <h1 className="wp-title">
        {agent?.display_name ?? run.agent} on task {task.short}
      </h1>
      <div className={verdict.kind === "reconciled" ? "verdict verdict--pass" : "verdict"} role="status">
        <b>{verdictTitle(verdict)}</b> {verdictBody(verdict)}
        {run.error?.message && (
          <span className="verdict-error">
            {run.error.type}: {run.error.message}
          </span>
        )}
      </div>
      <p className="wp-lede">
        {runLede(results, run)}
        {calibration && agent?.note && ` It is a calibration agent: ${agent.note}`}
      </p>

      <Section id="c1" sref="C-1" title="Checks, in the order the verifier runs them">
        <ScrollRegion label="Checks">
          <table className="sched stack">
            <thead>
              <tr>
                <th scope="col">Check</th>
                <th scope="col">Mark</th>
                <th scope="col">Note for this run</th>
              </tr>
            </thead>
            <tbody>
              {checks.map((c) => (
                <tr key={c}>
                  <th scope="row">
                    {checkName(c)}
                    <span className="sub">{checkDetail(c)}</span>
                  </th>
                  <td data-label="Mark">
                    <Mark value={run.checks[c]} errored={errored} />
                  </td>
                  <td className="wp-note span-all" data-label="Note">
                    <Note run={run} check={c} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      </Section>

      <Section id="c2" sref="C-2" title="Diagnostics" sub="Partial-credit numbers. They explain the exceptions; they never change the result.">
        <KeyValue
          rows={[
            ...results.catalog.metrics
              .filter((m) => m.key !== "checks_passed")
              .map((m): [string, string] => [m.label, pct(run.metrics[m.key], 1)]),
            ["Tokens in / out", agent?.model ? tokens : "not applicable (scripted agent)"],
          ]}
        />
      </Section>

      <Legend />
    </>
  );
}
