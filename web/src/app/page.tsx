import { CountrySlice, CurrencySlice, DuplicateSlice, OrphanSlice } from "@/components/results/Exhibit";
import { Leaderboard } from "@/components/results/Leaderboard";
import { ByTaskMatrix, CheckMatrix, DefectMatrix } from "@/components/results/Matrices";
import { FootingTable } from "@/components/wp/FootingTable";
import { Legend } from "@/components/wp/Legend";
import { Section } from "@/components/wp/Section";
import { WpHead } from "@/components/wp/WpHead";
import { CHECKS_PASS_TEXT, CHECKS_TEXT, EVERY_CHECK_TEXT, results } from "@/lib/data";
import { leaderboard, splitRanked } from "@/lib/stats";

export default function Home() {
  const board = leaderboard(results);
  // the matrices show the agents the folded table shows: reference rows and the top compared ones
  const rows = [...board.ceiling, ...splitRanked(board.ranked).visible, ...board.below];
  const folded = board.ranked.length - splitRanked(board.ranked).visible.length;
  const wide = rows.length > 4;
  const heldoutOnly = board.scope === "heldout" ? " Held-out tasks only, like A-3." : "";
  const foldNote = folded
    ? ` The top ${board.ranked.length - folded} compared agents; the other ${folded} are in A-3.`
    : "";
  const scope = new Set(board.taskIds);
  const heldout = results.tasks.filter((t) => t.split === "heldout").length;
  const publicTasks = results.tasks.length - heldout;
  const taskText = heldout ? `${heldout} held-out and ${publicTasks} public tasks` : `${publicTasks} tasks`;
  const graded = board.ranked.length;
  const { showcase } = results;

  return (
    <>
      <WpHead
        code="A"
        sub="Results"
        fields={[
          ["Prepared by", "Deterministic verifier, no model judge"],
          ["Evidence", `${results.runs.length} Harbor runs on ${taskText}`],
          ["As of", results.generated_at.slice(0, 10)],
          ["Model agents tested", graded ? String(graded) : "None yet"],
        ]}
      />

      <div className="cols cols--hero">
        <div>
          <h1 className="wp-title">Can an AI agent migrate a legacy ERP so every count and total still ties out?</h1>
          <p className="wp-lede">
            Each task gives an agent an SAP-style extract of vendors and open payables, full of the defects that break
            real cutovers. The agent writes a migration script. A separate verifier checks the result against a hidden
            answer key, {CHECKS_TEXT}, all or nothing, then reruns the script on an extract the agent never saw.
          </p>
          <ul className="wp-facts">
            <li>
              <b>{results.runs.length} runs</b> on {taskText}
              {graded ? "." : ", all from calibration agents."}
            </li>
            <li>
              {graded ? (
                <>
                  <b>
                    {graded} language-model agent{graded === 1 ? "" : "s"}
                  </b>{" "}
                  ranked on {board.taskIds.length} held-out tasks, whose seeds are not published.
                </>
              ) : (
                <>
                  <b>No language-model agent</b> has been graded yet.
                </>
              )}
            </li>
            <li>
              <b>Reconciled</b> means {EVERY_CHECK_TEXT} passed. Nothing else changes the rank.
            </li>
          </ul>
        </div>
        <Section
          id="a1"
          sref="A-1"
          title="What the agent receives"
          sub={`Real rows from a showcase extract (seed ${showcase.seed}, not one of the graded tasks). Red underline: a dirty value.`}
          className="exhibit"
        >
          <DuplicateSlice showcase={showcase} />
        </Section>
      </div>

      <Section
        id="a2"
        sref="A-2"
        title="Three more traps, and the footing"
        sub="The same showcase extract. Whatever the agent does, the counts must tie out to the answer key."
      >
        <div className="cols cols--3">
          <CurrencySlice item={showcase.tcurx_item} german={showcase.german_item} />
          <OrphanSlice orphan={showcase.orphan} />
          <CountrySlice rows={showcase.bad_countries} />
        </div>
        <div className="cols footings">
          {showcase.footings.map((f) => (
            <FootingTable key={f.key} footing={f} caption={f.label} />
          ))}
        </div>
      </Section>

      <Section
        id="a3"
        sref="A-3"
        title="Results"
        sub={`Ranked by runs reconciled. The oracle sets the ceiling and the no-op agent sets the floor; model agents are ranked between them. A run is reconciled only when ${CHECKS_PASS_TEXT}, and the diagnostics never change the rank.${
          board.scope === "heldout"
            ? ` Ranked on the ${board.taskIds.length} held-out tasks, whose seeds are not published, so no agent can rebuild their answer keys.`
            : ""
        }`}
      >
        <Leaderboard board={board} />
        <p className="wp-sub after">
          95% Wilson interval over runs, runs treated as independent. Trials of the same task are related, so read it as
          a rough guide. Calibration agents are instruments, not competitors: they prove the grader pays for the full
          job and nothing less.
        </p>
      </Section>

      <Section
        id="a4"
        sref="A-4"
        title="Results by task"
        sub={heldoutOnly || foldNote ? `${heldoutOnly}${foldNote}`.trim() : undefined}
      >
        <ByTaskMatrix results={results} rows={rows} taskIds={board.taskIds} />
        <p className="wp-sub after">
          Each cell: runs reconciled on that task, then one block per check in verifier order. A tall blue block passed
          on every run; a short red outline failed on at least one.
        </p>
      </Section>

      {/* side by side while they are narrow; each full width once agents make them wide */}
      <div className={wide ? undefined : "cols"}>
        <Section
          id="a5"
          sref="A-5"
          title="Exceptions by check"
          sub={`Runs that passed each check. Each check names the defects it targets.${heldoutOnly}${foldNote}`}
        >
          <CheckMatrix results={results} rows={rows} scope={scope} />
        </Section>
        <Section
          id="a6"
          sref="A-6"
          title="Defects handled"
          sub={`Runs in which every check that targets the defect passed, out of runs on tasks seeded with it.${heldoutOnly}${foldNote}`}
        >
          <DefectMatrix results={results} rows={rows} scope={scope} />
        </Section>
      </div>

      <Legend />
    </>
  );
}
