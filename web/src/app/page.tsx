import Link from "next/link";
import { Legend } from "@/components/wp/Legend";
import { Kn, Tag } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { ALL_CHECKS, CHECKS_TEXT, results } from "@/lib/data";
import { costCell, diagnosticCell, pct } from "@/lib/format";
import { checkName } from "@/lib/labels";
import { checkCell } from "@/lib/matrices";
import { leaderboard, leaderboardRows } from "@/lib/stats";

const ROLE_TAG = { ceiling: "ceiling", partial: "partial effort", floor: "floor" } as const;

export default function Home() {
  const board = leaderboard(results);
  const rows = leaderboardRows(board);
  const scope = new Set(board.taskIds);
  const heldoutCount = results.tasks.filter((t) => t.split === "heldout").length;
  const publicCount = results.tasks.length - heldoutCount;
  const taskCountText = heldoutCount
    ? `${heldoutCount} held-out and ${publicCount} public tasks`
    : `${publicCount} public tasks`;
  const compared = results.agents.filter((a) => a.role === "compared");

  return (
    <>
      <WpHead
        code="A"
        sub="Results"
        fields={[
          ["Prepared by", "Deterministic verifier, no model judge"],
          ["Evidence", `${results.runs.length} Harbor runs on ${taskCountText}`],
          ["As of", results.generated_at.slice(0, 10)],
          ["Model agents tested", compared.length ? String(compared.length) : "None yet"],
        ]}
      />
      <h1 className="wp-title">AI agents migrate a legacy ERP. The books have to balance afterwards.</h1>
      <p className="wp-lede">
        Each task gives an agent an SAP-style extract of vendors and unpaid invoices, seeded with the defects that
        break real cutovers: duplicate suppliers, yen stored with two decimals, documents for vendors that no
        longer exist. The agent writes a migration script. The verifier reconciles its output against a hidden
        answer key, then reruns the script on an extract it has never seen.
      </p>

      <Section
        id="a3"
        sref="A-3"
        title="Results"
        sub={`A run is reconciled only when all ${CHECKS_TEXT} pass. The other columns are diagnostics.${
          board.scope === "heldout"
            ? ` Ranked on the ${board.taskIds.length} held-out tasks, whose seeds are not published, so no agent can rebuild their answer keys.`
            : ""
        }`}
      >
        <table className="sched stack">
          <thead>
            <tr>
              <th scope="col">Agent</th>
              <th scope="col" className="num">Runs reconciled</th>
              <th scope="col" className="num">Checks passed</th>
              <th scope="col" className="num">Open items correct</th>
              <th scope="col" className="num">On unseen extract</th>
              <th scope="col" className="num">Model cost</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const { agent } = r;
              const items = diagnosticCell(r.metrics.item_accuracy);
              const hidden = diagnosticCell(r.metrics["hidden.item_accuracy"]);
              return (
                <tr key={agent.key} className={agent.role === "calibration" ? "ref" : undefined}>
                  <th scope="row">
                    {agent.display_name}{" "}
                    {agent.calibration_role && <Tag variant="ref">{ROLE_TAG[agent.calibration_role]}</Tag>}
                    {agent.note && <span className="sub">{agent.note}</span>}
                  </th>
                  <td className="num" data-label="Runs reconciled">
                    <Kn cell={{ k: r.reconciled, n: r.runs }} />
                  </td>
                  <td className="num" data-label="Checks passed">{pct(r.checksPassed)}</td>
                  <td className="num diag" data-label="Open items correct">
                    {items.text}
                    {items.note && <span className="sub">{items.note}</span>}
                  </td>
                  <td className="num diag" data-label="On unseen extract">
                    {hidden.text}
                    {hidden.note && <span className="sub">{hidden.note}</span>}
                  </td>
                  <td className="num diag" data-label="Model cost">{costCell(r.cost)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {compared.length === 0 && (
          <p className="wp-note">
            No language-model agent has been scored yet. The rows above are calibration agents: they show the
            grader rewards the full job and nothing less.
          </p>
        )}
      </Section>

      <Section id="a5" sref="A-5" title="Checks by agent" sub="How many runs passed each check, in the order the verifier runs them.">
        <ScrollRegion label="Checks by agent" sticky>
          <table className="sched sched--matrix">
            <thead>
              <tr>
                <th scope="col">Check</th>
                {rows.map((r) => (
                  <th key={r.agent.key} scope="col">{r.agent.display_name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ALL_CHECKS.map((c) => (
                <tr key={c}>
                  <th scope="row">{checkName(c)}</th>
                  {rows.map((r) => (
                    <td key={r.agent.key}>
                      <Kn cell={checkCell(results, r.agent.key, c, scope)} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
        <p className="wp-sub">
          Every run is listed on its <Link href="/tasks/">task page</Link>.
        </p>
      </Section>

      <Legend />
    </>
  );
}
