import { footingTies } from "@/lib/footing";
import type { Footing } from "@/lib/types";
import { LetterMark } from "./Marks";

/**
 * A footing: signed lines and their total. F marks the total only when the lines add up
 * (the parser already refuses a file where they do not); R marks counts from the answer key.
 */
export function FootingTable({ footing, caption }: { footing: Footing; caption?: string }) {
  return (
    <table className="sched">
      {caption && <caption className="wp-sub sched-caption">{caption}</caption>}
      <tbody>
        {footing.lines.map((l) => (
          <tr key={l.key}>
            <th scope="row">
              {l.label}
              <span className="sub">{l.source === "extract" ? "From the extract" : "From the answer key"}</span>
            </th>
            <td className="num">
              {l.sign < 0 ? "−" : ""}
              {l.value.toLocaleString("en-US")}
              {l.source === "answer_key" && <LetterMark letter="R" />}
            </td>
          </tr>
        ))}
        <tr className="total">
          <th scope="row">{footing.total.label}</th>
          <td className="num">
            {footing.total.value.toLocaleString("en-US")}
            {footingTies(footing) && <LetterMark letter="F" />}
          </td>
        </tr>
      </tbody>
    </table>
  );
}
