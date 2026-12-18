import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Page not found" };

/** Static export writes this as 404.html. */
export default function NotFound() {
  return (
    <>
      <h1 className="wp-title">No page at this address</h1>
      <p className="wp-lede">
        Task and run pages exist only for the results in the current export, so a link to a run from an earlier export
        no longer works. Start from one of these:
      </p>
      <ul className="proc">
        <li>
          <Link href="/">Results</Link>: every agent, ranked by runs reconciled.
        </li>
        <li>
          <Link href="/tasks/">Tasks</Link>: each task and every run filed on it.
        </li>
        <li>
          <Link href="/defects/">Defects</Link>: what is wrong with the extract and which checks catch it.
        </li>
        <li>
          <Link href="/grading/">How grading works</Link>: the checks, the self-test and how to reproduce it.
        </li>
      </ul>
    </>
  );
}
