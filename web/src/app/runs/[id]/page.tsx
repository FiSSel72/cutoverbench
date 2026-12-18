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
import { checkNote, metricGap, runLede, runVerdict, shownMetric, type Verdict } from "@/lib/notes";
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
function verdictBody(v: Verdict, passed: number, errorType: string | null): string {
  if (v.kind === "reconciled") return "Every check agreed to the hidden answer key.";
  if (v.kind === "errored") {
    if (passed === 0) return v.text;
    // checks passed on whatever the agent left behind, yet the run errored: say why that is still a failure
    const what = errorType ? `the run errored (${errorType})` : "the verifier produced no reward";
    return `${passed === v.total ? `All ${v.total}` : `${passed} of ${v.total}`} checks passed, but ${what}, so the run counts as failed.`;
  }
  return `${v.total - v.failed} of ${v.total} checks agreed to the answer key.`;
}

function Mark({ value, errored }: { value: number | null | undefined; errored: boolean }) {
  if (value === 1) return <Tick kind="pass">agreed</Tick>;
  if (value === 0) return <Tick kind="fail">exception</Tick>;
  // no result is still a failure: "not run" is kept for cells with no runs at all
  return <Tick kind={errored ? "error" : "fail"}>no result, counted as failed</Tick>;
}

function Note({ run, check }: { run: Run; check: string }) {
  const note = checkNote(results, run, check);
  if (!note) return <>No exception.</>;
  if (run.checks[check] !== 0 && run.checks[check] !== 1) return <>The run produced no result for this check.</>;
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

const ROLE = { ceiling: "ceiling", partial: "partial effort", floor: "floor" } as const;

function KeyValue({ rows }: { rows: [string, string, string?][] }) {
  return (
    <table className="kv">
      <tbody>
        {rows.map(([k, v, title]) => (
          <tr key={k}>
            <td>{k}</td>
            <td title={title}>
              {v}
              {title && <span className="sr-only"> ({title})</span>}
            </td>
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
  const passed = checks.filter((c) => run.checks[c] === 1).length;
  const tokens =
    run.tokens_in == null
      ? "not reported"
      : `${run.tokens_in.toLocaleString("en-US")} / ${(run.tokens_out ?? 0).toLocaleString("en-US")}`;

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
          [
            "Task",
            <Link key="t" href={`/tasks/${task.id}/`}>
              {task.short}
            </Link>,
          ],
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
      <div className={verdict.kind === "reconciled" ? "verdict verdict--pass" : "verdict"}>
        <b>{verdictTitle(verdict)}</b> {verdictBody(verdict, passed, run.error?.type ?? null)}
        {run.error?.message && <span className="verdict-error">Harbor reported: {run.error.message}</span>}
      </div>
      <p className="wp-lede">
        {runLede(results, run)}
        {calibration && ` Calibration agent${agent?.calibration_role ? ` (${ROLE[agent.calibration_role]})` : ""}.`}
        {calibration && agent?.note && ` ${agent.note}`}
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

      <Section
        id="c2"
        sref="C-2"
        title="Diagnostics"
        sub="Partial-credit numbers. They explain the exceptions; they never change the result."
      >
        <KeyValue
          rows={[
            ...results.catalog.metrics
              .filter((m) => m.key !== "checks_passed")
              .map((m): [string, string, string?] => [
                m.label,
                pct(shownMetric(run, m.key), 1),
                metricGap(run, m.key) ?? undefined,
              ]),
            ["Tokens in / out", agent?.model ? tokens : "not applicable (scripted agent)"],
          ]}
        />
      </Section>

      <Legend />
    </>
  );
}
