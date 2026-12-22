import { Kn, Tag } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { allTrialsHeader, allTrialsText, costCell, diagnosticCell, intervalText, pct } from "@/lib/format";
import {
  type AgentSummary,
  type Leaderboard as Board,
  collidingNames,
  leaderboardRows,
  splitRanked,
} from "@/lib/stats";
import { MoreRows } from "./MoreRows";

const ROLE_TAG = { ceiling: "ceiling", partial: "partial effort", floor: "floor" } as const;
const COLUMNS = 8;

function Diag({
  cell,
  label,
  start,
  className,
}: {
  cell: { text: string; note?: string };
  label: string;
  start?: boolean;
  className?: string;
}) {
  return (
    <td className={["num diag", start && "diag-start", className].filter(Boolean).join(" ")} data-label={label}>
      {cell.text}
      {cell.note && <span className="sub">{cell.note}</span>}
    </td>
  );
}

function AgentRow({ row, trialsHeader, showKey }: { row: AgentSummary; trialsHeader: string; showKey: boolean }) {
  const { agent } = row;
  return (
    <tr className={agent.role === "calibration" ? "ref" : undefined}>
      <th scope="row">
        {agent.display_name} {agent.calibration_role && <Tag variant="ref">{ROLE_TAG[agent.calibration_role]}</Tag>}
        {row.errored > 0 && <Tag variant="fail">{row.errored} errored, counted as failed</Tag>}
        {showKey && <span className="sub">{agent.key}</span>}
        {agent.note && <span className="sub">{agent.note}</span>}
      </th>
      <td className="num" data-label="Reconciled">
        <Kn cell={{ k: row.reconciled, n: row.runs }} />
        <span className="interval">
          runs, over {row.tasks} task{row.tasks === 1 ? "" : "s"}
        </span>
      </td>
      <td className="num" data-label="95% interval">
        {intervalText(row.interval)}
      </td>
      <td className="num" data-label={trialsHeader}>
        {allTrialsText(row.allTrialsPass)}
      </td>
      <Diag cell={{ text: pct(row.checksPassed) }} label="Checks passed" start />
      <Diag cell={diagnosticCell(row.metrics.item_accuracy)} label="Open items correct" />
      <Diag cell={diagnosticCell(row.metrics["hidden.item_accuracy"])} label="Unseen extract" />
      <Diag cell={costCell(row.cost)} label="Cost" className="cost" />
    </tr>
  );
}

function Group({ label }: { label: string }) {
  return (
    <tr className="group">
      <th colSpan={COLUMNS} scope="colgroup">
        {label}
      </th>
    </tr>
  );
}

/** Shown where the first model agent's row will land, with the exact commands to get it there. */
function EmptyState() {
  return (
    <tr className="empty">
      <td colSpan={COLUMNS} className="span-all">
        <div className="sched-empty">
          <b>Awaiting first model run.</b> No language-model agent has been graded yet. Its row will appear here, ranked
          by runs reconciled, once it has run on the held-out tasks with its network limited to the model API. From a
          run manifest:
          <ScrollRegion label="Commands for the first model run">
            <pre className="cmd">
              <code>{`cutoverbench plan runs/<key>.toml --tasks <held-out tasks> --job <name>
harbor run -c jobs/<name>.harbor.json --env-file .env
cutoverbench export --jobs jobs --tasks <held-out tasks>`}</code>
            </pre>
          </ScrollRegion>
        </div>
      </td>
    </tr>
  );
}

/** A-2: one rank (runs reconciled), calibration bands above and below, diagnostics apart. */
export function Leaderboard({ board }: { board: Board }) {
  const trialsHeader = allTrialsHeader(leaderboardRows(board).map((r) => r.allTrialsPass));
  const { visible, more } = splitRanked(board.ranked);
  const twins = collidingNames(leaderboardRows(board).map((r) => r.agent));
  const row = (r: AgentSummary) => (
    <AgentRow key={r.agent.key} row={r} trialsHeader={trialsHeader} showKey={twins.has(r.agent.key)} />
  );
  return (
    <ScrollRegion label="Results table" sticky>
      <table className="sched stack">
        <thead>
          <tr>
            <th scope="col" rowSpan={2}>
              Agent
            </th>
            <th scope="colgroup" colSpan={3}>
              Result (ranks agents)
            </th>
            <th scope="colgroup" colSpan={4} className="diag-group diag-start">
              Diagnostics (never change the rank)
            </th>
          </tr>
          <tr>
            <th scope="col" className="num">
              Reconciled
            </th>
            <th scope="col" className="num">
              95% interval
            </th>
            <th scope="col" className="num">
              {trialsHeader}
            </th>
            <th scope="col" className="num diag-start">
              Checks passed
            </th>
            <th scope="col" className="num">
              Open items correct
            </th>
            <th scope="col" className="num">
              Unseen extract
            </th>
            <th scope="col" className="num">
              Cost
            </th>
          </tr>
        </thead>
        <tbody>
          {board.ceiling.length > 0 && <Group label="Reference: ceiling" />}
          {board.ceiling.map(row)}
          <Group label="Compared agents" />
          {board.ranked.length === 0 ? <EmptyState /> : visible.map(row)}
        </tbody>
        {more.length > 0 && (
          <MoreRows count={more.length} columns={COLUMNS}>
            {more.map(row)}
          </MoreRows>
        )}
        <tbody>
          {board.below.length > 0 && <Group label="Reference: partial effort and floor" />}
          {board.below.map(row)}
        </tbody>
      </table>
    </ScrollRegion>
  );
}
