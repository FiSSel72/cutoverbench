import type { ReactNode } from "react";
import { type Cell, tickKind, tickWords, type TickKind } from "@/lib/marks";

/** A tickmark: glyph shape, pencil colour and visible text together; `sr` adds words for screen readers. */
export function Tick({ kind, children, sr }: { kind: TickKind; children?: ReactNode; sr?: string }) {
  return (
    <span className={`tick tick--${kind}`}>
      {children}
      {sr && <span className="sr-only"> {sr}</span>}
    </span>
  );
}

/** k of n runs, marked by how many passed. */
export function Kn({ cell }: { cell: Cell }) {
  if (cell.n === 0) return <Tick kind="none">not run</Tick>;
  return (
    <Tick kind={tickKind(cell)} sr={tickWords(cell)}>
      {cell.k}/{cell.n}
    </Tick>
  );
}

/** Letter tickmarks: F footed, R recomputed by the verifier. */
export function LetterMark({ letter }: { letter: "F" | "R" }) {
  const title = letter === "F" ? "Footed" : "From the hidden answer key";
  return (
    <span className="tm" title={title}>
      {letter}
      <span className="sr-only"> ({title.toLowerCase()})</span>
    </span>
  );
}

export function Tag({ variant, children }: { variant?: "ref" | "fail"; children: ReactNode }) {
  return <span className={variant ? `tag tag--${variant}` : "tag"}>{children}</span>;
}

/** One block per check in verifier order: tall filled = passed, short outline = failed or missing. */
export function Gates({ checks }: { checks: (0 | 1 | null)[] }) {
  const passed = checks.filter((c) => c === 1).length;
  return (
    <span className="gates" role="img" aria-label={`${passed} of ${checks.length} checks passed`}>
      {checks.map((c, i) => (
        <i key={i} className={c === 1 ? "p" : "f"} />
      ))}
    </span>
  );
}
