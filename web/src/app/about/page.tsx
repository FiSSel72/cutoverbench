import type { Metadata } from "next";
import Link from "next/link";
import { Section } from "@/components/wp/Section";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { WpHead } from "@/components/wp/WpHead";
import { CHECKS, REPO_URL } from "@/lib/data";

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
    body: "The verifier runs in its own container with the answer key, which the agent never sees. It runs deterministic checks, with no model acting as judge.",
  },
  {
    title: "The script runs again on new data",
    body: "The verifier reruns the agent's script on a fresh extract from a different seed. Hard-coding the answers for the visible extract fails this step.",
  },
];

export default function AboutPage() {
  return (
    <>
      <WpHead
        code="G"
        sub="Method"
        fields={[
          ["Grader", "Deterministic, no model judge"],
          ["Reward", `All or nothing over ${CHECKS.length} checks`],
          ["Answer key", "Generated first, kept in the verifier"],
          ["Format", "Harbor tasks on Docker"],
        ]}
      />
      <h1 className="wp-title">How grading works</h1>
      <p className="wp-lede">
        Migration projects fail on reconciliation: totals that drift, vendors paid twice, invoices that vanish.
        CutoverBench grades agents the way a finance team signs off a cutover.
      </p>

      <Section id="g1" sref="G-1" title="Procedure">
        <ol className="proc">
          {STEPS.map((s) => (
            <li key={s.title}>
              <b>{s.title}.</b> {s.body}
            </li>
          ))}
        </ol>
      </Section>

      <Section id="g4" sref="G-4" title="Why the grader is hard to game">
        <ul className="proc">
          <li>The reward is all or nothing: one failed check and the task is not reconciled.</li>
          <li>The agent&apos;s own report is checked against what it actually loaded.</li>
          <li>The reward file is written last, after any process the agent left running is stopped.</li>
          <li>
            Before release, a self-test confirms the reference solution scores 1 and that doing nothing, a naive
            script and three cheating strategies all score 0.
          </li>
        </ul>
      </Section>

      <Section id="g5" sref="G-5" title="Run it yourself">
        <p>
          Tasks use the <a href="https://github.com/harbor-framework/harbor">Harbor</a> format and run on Docker.
        </p>
        <ScrollRegion label="Commands">
          <pre>
            <code>{`pip install -e ".[dev]" harbor
cutoverbench build --out tasks
harbor run -p tasks -a oracle -e docker
cutoverbench export`}</code>
          </pre>
        </ScrollRegion>
        <p>
          Code, task generator and grader: <a href={REPO_URL}>github.com/FiSSel72/cutoverbench</a>. Results on this
          site come from the <Link href="/">same runs</Link>.
        </p>
      </Section>
    </>
  );
}
