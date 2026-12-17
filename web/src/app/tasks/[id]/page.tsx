import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Legend } from "@/components/wp/Legend";
import { Gates, LetterMark, Tag, Tick } from "@/components/wp/Marks";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { defectByKey, familyOf, results, runsOf, taskById } from "@/lib/data";
import { secs } from "@/lib/format";
import { agentName, checkName, tierNote } from "@/lib/labels";

export const dynamicParams = false;

export function generateStaticParams() {
  return results.tasks.map((t) => ({ id: t.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  return { title: `Task ${taskById(id)?.short ?? id}` };
}

export default async function TaskPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const task = taskById(id);
  if (!task) notFound();
  const runs = runsOf({ task: id });
  const defects = task.defects.map((k) => defectByKey(k)!);

  return (
    <>
      <p className="crumb">
        <Link href="/tasks/">Tasks</Link> / {task.short}
      </p>
      <WpHead
        code="B-1"
        sub={task.short}
        fields={[
          ["Tier", task.tier],
          ["Split", task.split === "heldout" ? "Held-out" : "Public"],
          ["Seed", task.seed === null ? "Not published" : String(task.seed)],
          ["Currencies", task.currencies.join(" ")],
          ["Runs", String(runs.length)],
        ]}
      />
      <h1 className="wp-title">{task.id}</h1>
      <p className="wp-lede">{tierNote(task.tier)}</p>

      <div className="cols">
        {task.footings.map((f) => (
          <Section key={f.key} id={`f-${f.key}`} title={f.label} sub="Counts the answer key expects.">
            <table className="sched">
              <tbody>
                {f.lines.map((l) => (
                  <tr key={l.key}>
                    <th scope="row">
                      {l.label}
                      <span className="sub">{l.source === "extract" ? "From the extract" : "From the answer key"}</span>
                    </th>
                    <td className="num">
                      {l.sign < 0 ? "− " : ""}
                      {l.value}
                    </td>
                  </tr>
                ))}
                <tr className="total">
                  <th scope="row">{f.total.label}</th>
                  <td className="num">
                    {f.total.value}
                    <LetterMark letter="F" />
                  </td>
                </tr>
              </tbody>
            </table>
          </Section>
        ))}
      </div>

      <Section id="b2" sref="B-2" title="Defects in this extract" sub="Counted by the generator when it damaged the extract.">
        <ul className="proc">
          {defects.map((d) => (
            <li key={d.key}>
              <Link href={`/defects/#${d.key}`}>{d.label}</Link>
              <span className="sub">Targeted by {d.checks.map(checkName).join(", ")}</span>
            </li>
          ))}
        </ul>
      </Section>

      <Section id="b3" sref="B-3" title="Runs" sub="Every run of every agent on this task, errored runs included.">
        {runs.length === 0 ? (
          <div className="sched-empty">
            <b>No runs yet</b>Run an agent with Harbor, then export the results.
          </div>
        ) : (
          <table className="sched stack">
            <thead>
              <tr>
                <th scope="col">Agent</th>
                <th scope="col">Result</th>
                <th scope="col">Checks</th>
                <th scope="col" className="num">Time</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <th scope="row">
                    <Link href={`/runs/${r.id}/`}>{agentName(r.agent_key)}</Link>
                  </th>
                  <td data-label="Result">
                    {r.reward === null ? (
                      <Tick kind="error">errored</Tick>
                    ) : r.reward === 1 ? (
                      <Tick kind="pass">reconciled</Tick>
                    ) : (
                      <Tick kind="fail">not reconciled</Tick>
                    )}
                    {r.error && <Tag variant="fail">{r.error.type}</Tag>}
                  </td>
                  <td data-label="Checks">
                    <Gates checks={familyOf(task).checks.map((c) => r.checks[c])} />
                  </td>
                  <td className="num" data-label="Time">{secs(r.duration_sec)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>

      <Legend />
    </>
  );
}
