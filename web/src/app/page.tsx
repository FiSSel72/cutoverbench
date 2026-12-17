import Link from "next/link";
import { SignOffSheet } from "@/components/SignOffSheet";
import { results } from "@/lib/data";
import { CHECKS } from "@/lib/data";
import { pct, usd } from "@/lib/format";
import { agentName, agentNote } from "@/lib/labels";
import { leaderboard } from "@/lib/stats";

export default function Home() {
  const rows = leaderboard(results.runs, CHECKS);
  const hasModels = rows.some((r) => r.model);
  const totalRuns = results.runs.length;

  return (
    <>
      <section className="max-w-[44rem]">
        <h1 className="text-[2.125rem] font-bold leading-[1.12] sm:text-[2.75rem]">
          AI agents migrate a legacy ERP. The books have to balance afterwards.
        </h1>
        <p className="mt-5 text-lg leading-relaxed text-muted">
          Each task gives an agent an SAP-style extract of vendors and unpaid invoices, seeded with the
          defects that break real cutovers: duplicate suppliers, yen stored with two decimals, documents
          for vendors that no longer exist. The agent writes a migration script. We reconcile its output
          against a hidden answer key, then rerun the script on an extract it has never seen.
        </p>
      </section>

      <section aria-labelledby="sheet" className="mt-14">
        <h2 id="sheet" className="text-xl font-bold">
          Sign-off sheet
        </h2>
        <p className="mt-1 max-w-[40rem] text-muted">
          A task counts as reconciled only when all {CHECKS.length} checks pass. Partly filled squares mean the check
          passed on some tasks and not others.
        </p>
        <div className="mt-6">
          <SignOffSheet rows={rows} checks={CHECKS} />
        </div>
        {!hasModels && (
          <p className="pen mt-6 max-w-[40rem] text-muted">
            No language-model agent has been scored yet. The rows above are calibration agents: the reference
            solution, an agent that does nothing, and a naive script. They show the grader rewards the
            full job and nothing less.
          </p>
        )}
      </section>

      <section aria-labelledby="board" className="mt-14">
        <h2 id="board" className="text-xl font-bold">
          Leaderboard
        </h2>
        <div className="-mx-5 mt-4 overflow-x-auto px-5 sm:mx-0 sm:px-0">
          <table className="ledger min-w-[44rem]">
            <thead>
              <tr>
                <th scope="col">Agent</th>
                <th scope="col" className="num">
                  Tasks reconciled
                </th>
                <th scope="col" className="num">
                  Checks passed
                </th>
                <th scope="col" className="num">
                  Open items correct
                </th>
                <th scope="col" className="num">
                  On unseen extract
                </th>
                <th scope="col" className="num">
                  Cost
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.key}>
                  <td>
                    <span className="font-semibold">{agentName(r.key)}</span>
                    {agentNote(r.key) && (
                      <span className="block max-w-[22rem] text-sm text-muted">{agentNote(r.key)}</span>
                    )}
                  </td>
                  <td className="num figure">
                    {pct(r.solveRate)}
                    <span className="block text-sm text-muted">
                      {r.solved}/{r.runs} runs
                    </span>
                  </td>
                  <td className="num figure">{pct(r.meanChecks)}</td>
                  <td className="num figure">{pct(r.itemAccuracy, 1)}</td>
                  <td className="num figure">{pct(r.hiddenAccuracy, 1)}</td>
                  <td className="num figure">{usd(r.costUsd)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td colSpan={6} className="figure text-sm">
                  {totalRuns} runs over {results.tasks.length} tasks
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p className="mt-4 text-sm text-muted">
          Open items correct and the unseen-extract score are partial-credit diagnostics. They do not change
          whether a task is reconciled. See every run on the <Link href="/tasks/">task pages</Link>.
        </p>
      </section>
    </>
  );
}
