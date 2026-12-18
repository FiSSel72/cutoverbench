import type { ReactNode } from "react";

/** Wide tables scroll inside a focusable, labelled region instead of the page. */
export function ScrollRegion({
  label,
  sticky = false,
  children,
}: {
  label: string;
  sticky?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={sticky ? "scroll scroll--sticky" : "scroll"} role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
  );
}
