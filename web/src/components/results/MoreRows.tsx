"use client";

import { type ReactNode, useId, useState, useSyncExternalStore } from "react";

const noop = () => () => {};

/**
 * Compared agents below the top 10, once there are more than 20. The static HTML shows
 * every row and no button (without script there is nothing to press); after hydration the
 * rows fold behind the button.
 */
export function MoreRows({ count, columns, children }: { count: number; columns: number; children: ReactNode }) {
  // false in the static HTML (rows shown), true once hydrated (rows folded until asked for)
  const hydrated = useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
  const [choice, setChoice] = useState<boolean | null>(null);
  const open = choice ?? !hydrated;
  const id = useId();
  return (
    <>
      <tbody>
        <tr>
          <td colSpan={columns} className="span-all">
            <button
              type="button"
              className="more"
              hidden={!hydrated}
              aria-expanded={open}
              aria-controls={id}
              onClick={() => setChoice(!open)}
            >
              {open ? `Show the top 10 only` : `Show all: ${count} more compared agents`}
            </button>
          </td>
        </tr>
      </tbody>
      <tbody id={id} hidden={!open}>
        {children}
      </tbody>
    </>
  );
}
