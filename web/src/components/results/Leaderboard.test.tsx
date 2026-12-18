import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import realRaw from "../../../data/results.json";
import synthetic from "../../../tests/fixtures/results.synthetic.json";
import { parseResults } from "@/lib/schema";
import { type Leaderboard as Board, leaderboard, splitRanked } from "@/lib/stats";
import { Leaderboard } from "./Leaderboard";

const html = (board: Board) => renderToStaticMarkup(<Leaderboard board={board} />);
const rowNames = (markup: string) => [...markup.matchAll(/<th scope="row">([^<]+)/g)].map((m) => m[1].trim());

/** The synthetic board with its compared rows cloned to `n`, so the fold has something to fold. */
function padded(n: number): Board {
  const board = leaderboard(parseResults(synthetic));
  const ranked = Array.from({ length: n }, (_, i) => {
    const row = board.ranked[i % board.ranked.length];
    return { ...row, agent: { ...row.agent, key: `clone-${i}`, display_name: `clone ${String(i).padStart(2, "0")}` } };
  });
  return { ...board, ranked };
}

describe("splitRanked", () => {
  it("keeps every row up to the limit and folds past it", () => {
    const xs = Array.from({ length: 21 }, (_, i) => i);
    expect(splitRanked(xs.slice(0, 20))).toEqual({ visible: xs.slice(0, 20), more: [] });
    expect(splitRanked(xs)).toEqual({ visible: xs.slice(0, 10), more: xs.slice(10) });
  });
});

describe("Leaderboard", () => {
  it("brackets the empty state between the ceiling and the floor while no model agent has run", () => {
    const board = leaderboard(parseResults(realRaw));
    expect(board.ranked).toHaveLength(0);
    const markup = html(board);
    const order = [
      "Reference: ceiling",
      "Compared agents",
      "Awaiting first model run.",
      "Reference: partial effort and floor",
    ];
    const at = order.map((s) => markup.indexOf(s));
    expect(at.every((i) => i >= 0)).toBe(true);
    expect([...at].sort((a, b) => a - b)).toEqual(at);
    expect(markup).toContain("cutoverbench plan runs/&lt;key&gt;.toml");
  });

  it("ranks the synthetic agents between the bands and labels errored runs", () => {
    const board = leaderboard(parseResults(synthetic));
    const names = rowNames(html(board));
    const ranked = board.ranked.map((r) => r.agent.display_name);
    const start = names.indexOf(ranked[0]);
    expect(names.slice(start, start + ranked.length)).toEqual(ranked);
    expect(names.slice(0, start).every((n) => board.ceiling.some((r) => r.agent.display_name === n))).toBe(true);
    const errored = board.ranked.find((r) => r.errored > 0)!;
    expect(html(board)).toContain(`${errored.errored} errored, counted as failed`);
    expect(html(board)).not.toContain("Awaiting first model run.");
  });

  it("has no fold at 20 compared agents", () => {
    expect(html(padded(20))).not.toContain("Show all");
  });

  it("past 20, ships every row in the static HTML with the fold control, reference rows outside it", () => {
    const board = padded(23);
    const markup = html(board);
    const names = rowNames(markup);
    for (const r of [...board.ceiling, ...board.ranked, ...board.below]) expect(names).toContain(r.agent.display_name);
    expect(markup).toContain("Show the top 10 only");
    expect(markup).toContain('aria-expanded="true"');
    // without script there is nothing to press: the button ships hidden and every row shows
    expect(markup).toMatch(/<button[^>]*hidden[^>]*>Show the top 10 only/);
    expect(markup).not.toMatch(/<tbody[^>]*hidden/);
    // the folded rows are the 11th onward, in rank order, and the floor follows them outside the fold
    const fold = markup.slice(markup.indexOf("Show the top 10 only"));
    const folded = rowNames(fold).slice(0, 13);
    expect(folded).toEqual(board.ranked.slice(10).map((r) => r.agent.display_name));
    expect(rowNames(fold).slice(13)).toEqual(board.below.map((r) => r.agent.display_name));
  });

  it("keeps the cost column narrow: detail goes on a second line in a wrapping cell", () => {
    const markup = html(leaderboard(parseResults(synthetic)));
    expect(markup).toMatch(
      /<td class="num diag cost" data-label="Cost">self-hosted, not priced<span class="sub">\d+k tokens in/,
    );
  });
});
