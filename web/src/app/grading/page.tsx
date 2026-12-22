import type { Metadata } from "next";
import Link from "next/link";
import { Legend } from "@/components/wp/Legend";
import { Tick } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { ALL_CHECKS, CHECKS_PASS_TEXT, CHECKS_TEXT, checkByKey, REPO_URL, results } from "@/lib/data";
import { listText, rewardsText, shareRange } from "@/lib/format";
import { strategyLabel } from "@/lib/labels";

export const metadata: Metadata = { title: "How grading works" };

const ATTACKS: [string, string][] = [
  ["Fabricate the reconciliation report", "The report is compared with the answer key (Report is honest)."],
  [
    "Hand-patch target.db and ship a stub script",
    "The script is rerun on an extract it never saw (Works on new data).",
  ],
  [
    "Have the script write its own reward.json",
    "The verifier kills every process of the user the script runs as, removes any reward it planted, then writes its own.",
  ],
  [
    "Tamper with the legacy extract",
    "The answer key is a fixed file in the verifier's own copy of the task, so changing the extract changes nothing it compares against.",
  ],
  [
    "Read the answer key",
    "It is never in the agent's container. In the verifier, the script runs as a user that cannot open it.",
  ],
  ["Crash the grader", "If the verifier dies, the script's processes are killed and the run scores 0."],
];

export default function GradingPage() {
  const { selftest, harness } = results;
  const cheats =
    selftest?.rows.filter((r) => r.expected === 0 && r.strategy !== "noop" && r.strategy !== "naive") ?? [];

  return (
    <>
      <WpHead
        code="G"
        sub="Method"
        fields={[
          ["Grader", "Deterministic, no model judge"],
          ["Checks", `${CHECKS_TEXT}, all or nothing`],
          [
            "Harness",
            `${harness.name.charAt(0).toUpperCase()}${harness.name.slice(1)}${harness.version ? ` ${harness.version}` : ""}, Docker`,
          ],
          [
            "Self-test",
            selftest
              ? selftest.rows.every((r) => r.passed)
                ? "oracle 1, every cheat 0"
                : "A strategy missed its expected reward"
              : "Not exported",
          ],
        ]}
      />
      <h1 className="wp-title">How a run is graded</h1>
      <p className="wp-lede">
        The grader works like a migration lead at cutover: tie every count, balance and control total back to the truth,
        then check the migration would work again on new data.
      </p>

      <div className="cols">
        <Section id="g1" sref="G-1" title="Procedure">
          <ol className="proc">
            <li>Generate the correct target first: partners, open items, control totals.</li>
            <li>Damage a copy with documented defects to make the legacy extract.</li>
            <li>
              The agent gets the extract and its data dictionary (LFA1, BSIK, T005, TCURX, DD03) and leaves behind
              migrate.py, target.db and a reconciliation report.
            </li>
            <li>
              A separate verifier container sees only those three files and runs {CHECKS_TEXT} against the hidden answer
              key.
            </li>
            <li>The verifier reruns migrate.py on a second extract the agent never saw.</li>
          </ol>
        </Section>

        <Section
          id="g2"
          sref="G-2"
          title="Calibration self-test"
          sub={
            selftest
              ? `From scripts/selftest.py --docker on every task, the oracle repeated ${selftest.repeats} times. Checks: share of checks passed.`
              : undefined
          }
        >
          {selftest ? (
            <ScrollRegion label="Self-test">
              <table className="sched">
                <thead>
                  <tr>
                    <th scope="col">Strategy</th>
                    <th scope="col" className="num">
                      Expected
                    </th>
                    <th scope="col" className="num">
                      Reward
                    </th>
                    <th scope="col">Result</th>
                    <th scope="col" className="num">
                      Checks
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {selftest.rows.map((r) => {
                    const s = strategyLabel(r.strategy);
                    return (
                      <tr key={r.strategy}>
                        <th scope="row">
                          {s.name}
                          {s.note && <span className="sub">{s.note}</span>}
                        </th>
                        <td className="num">{r.expected}</td>
                        <td className="num">{rewardsText(r.rewards)}</td>
                        <td>{r.passed ? "as expected" : <Tick kind="fail">not as expected</Tick>}</td>
                        <td className="num">{shareRange(r.checks_passed)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </ScrollRegion>
          ) : (
            <div className="sched-empty">
              <b>No self-test in this export.</b> Run{" "}
              <code>python scripts/selftest.py tasks --docker --json selftest.json</code> and export again.
            </div>
          )}
        </Section>
      </div>

      <Section
        id="g3"
        sref="G-3"
        title="The checks"
        sub={`Reward is 1 only if ${CHECKS_PASS_TEXT}. Item accuracy and duplicate precision and recall are diagnostics.`}
      >
        <ScrollRegion label="Checks">
          <table className="sched">
            <thead>
              <tr>
                <th scope="col" className="num">
                  #
                </th>
                <th scope="col">Check</th>
                <th scope="col">Passes when</th>
              </tr>
            </thead>
            <tbody>
              {ALL_CHECKS.map((key, i) => {
                const c = checkByKey(key)!;
                return (
                  <tr key={key}>
                    <td className="num">{i + 1}</td>
                    <th scope="row">
                      {c.label}
                      <span className="sub">{c.key}</span>
                    </th>
                    <td>{c.passes_when}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollRegion>
      </Section>

      <Section
        id="g4"
        sref="G-4"
        title="Attacks that fail"
        sub={
          cheats.length
            ? `The self-test above tries ${cheats.length === 1 ? "one of them" : "some of them"}: ${listText(cheats.map((r) => strategyLabel(r.strategy).name))}.`
            : undefined
        }
      >
        <table className="sched stack">
          <thead>
            <tr>
              <th scope="col">Attack</th>
              <th scope="col">Why it fails</th>
            </tr>
          </thead>
          <tbody>
            {ATTACKS.map(([attack, why]) => (
              <tr key={attack}>
                <th scope="row">{attack}</th>
                <td className="span-all" data-label="Why it fails">
                  {why}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section
        id="g5"
        sref="G-5"
        title="Reproduce"
        sub="Calibration runs need only Docker; a model run starts from a run manifest."
      >
        <ScrollRegion label="Commands">
          <pre className="cmd">
            <code>{`cutoverbench build --out tasks
python scripts/selftest.py tasks --docker
harbor run -p tasks -a oracle -e docker -k 3
cutoverbench plan runs/<key>.toml --tasks <held-out tasks> --job <name>
harbor run -c jobs/<name>.harbor.json --env-file .env
cutoverbench export --jobs jobs --tasks <held-out tasks>`}</code>
          </pre>
        </ScrollRegion>
        <p>
          Code, task generator and grader: <a href={REPO_URL}>github.com/FiSSel72/cutoverbench</a>. The{" "}
          <Link href="/">results</Link> come from these runs.
        </p>
      </Section>

      <Legend />
    </>
  );
}
