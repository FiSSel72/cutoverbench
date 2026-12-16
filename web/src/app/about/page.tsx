import type { Metadata } from "next";
import Link from "next/link";
import { REPO_URL } from "@/lib/data";

export const metadata: Metadata = { title: "How grading works" };

const STEPS = [
  {
    title: "Generate the truth first",
    body: "A seeded generator creates clean vendors and invoices, records the correct answer, then damages a copy into an SAP-style extract. The answer key is never derived from the dirty data.",
  },
  {
    title: "The agent works in a sandbox",
    body: "The agent gets the extract, a data dictionary and written cutover rules in a Docker container. It must leave a migration script and a target database behind.",
  },
  {
    title: "A separate container grades",
    body: "The verifier runs in its own container with the answer key, which the agent never sees. It runs nine deterministic checks, with no model acting as judge.",
  },
  {
    title: "The script runs again on new data",
    body: "The verifier reruns the agent's script on a fresh extract from a different seed. Hard-coding the answers for the visible extract fails this step.",
  },
];

export default function AboutPage() {
  return (
    <div className="max-w-[42rem]">
      <h1 className="text-3xl font-bold">How grading works</h1>
      <p className="mt-3 text-lg text-muted">
        Migration projects fail on reconciliation: totals that drift, vendors paid twice, invoices that
        vanish. CutoverBench grades agents the way a finance team signs off a cutover.
      </p>

      <ol className="mt-10 space-y-8">
        {STEPS.map((s, i) => (
          <li key={s.title} className="grid grid-cols-[2.5rem_1fr] gap-x-3">
            <span className="figure text-2xl font-bold text-rule" aria-hidden="true">
              {i + 1}
            </span>
            <div>
              <h2 className="text-lg font-bold">{s.title}</h2>
              <p className="mt-1">{s.body}</p>
            </div>
          </li>
        ))}
      </ol>

      <h2 className="mt-14 text-xl font-bold">Why the grader is hard to game</h2>
      <ul className="mt-3 list-disc space-y-2 pl-5">
        <li>The reward is all or nothing: one failed check and the task is not reconciled.</li>
        <li>The agent&apos;s own report is checked against what it actually loaded.</li>
        <li>The reward file is written last, after any process the agent left running is stopped.</li>
        <li>
          Before release, a self-test confirms the reference solution scores 1 and that doing nothing, a naive
          script and three cheating strategies all score 0.
        </li>
      </ul>

      <h2 className="mt-14 text-xl font-bold">Run it yourself</h2>
      <p className="mt-2">
        Tasks use the <a href="https://github.com/harbor-framework/harbor">Harbor</a> format and run on Docker.
      </p>
      <pre className="figure mt-4 overflow-x-auto bg-band p-4 text-sm leading-relaxed">
        {`pip install -e ".[dev]" harbor
cutoverbench build --out tasks
harbor run -p tasks -a oracle -e docker
cutoverbench export`}
      </pre>
      <p className="mt-4">
        Code, task generator and grader: <a href={REPO_URL}>github.com/FiSSel72/cutoverbench</a>. Results on
        this site come from the <Link href="/">same runs</Link>.
      </p>
    </div>
  );
}
