import type { CSSProperties } from "react";
import type { Run } from "@/lib/types";
import { checkName } from "@/lib/labels";
import { passedChecks } from "@/lib/stats";

/**
 * A sign-off mark for a pass rate between 0 and 1.
 * Full pass: filled square with a tick. Zero: hollow square struck through in red.
 * Partial: the square fills from the bottom by the share of runs that passed.
 */
export function SignOffMark({
  rate,
  label,
  size = 36,
  animate = false,
  style,
}: {
  rate: number;
  label: string;
  size?: number;
  animate?: boolean;
  style?: CSSProperties;
}) {
  const s = size;
  const fill = Math.max(0, Math.min(1, rate));
  return (
    <svg
      width={s}
      height={s}
      viewBox="0 0 36 36"
      role="img"
      aria-label={label}
      className={animate ? "stamp block" : "block"}
      style={style}
    >
      <title>{label}</title>
      {fill === 1 ? (
        <>
          <rect x="3" y="3" width="30" height="30" rx="2" fill="var(--color-pass)" />
          <path d="M10 18.5l5.5 5.5L26.5 12" fill="none" stroke="var(--color-paper)" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
        </>
      ) : fill === 0 ? (
        <>
          <rect x="4" y="4" width="28" height="28" rx="2" fill="none" stroke="var(--color-fail)" strokeWidth="2" />
          <path d="M9 27L27 9" stroke="var(--color-fail)" strokeWidth="2.4" strokeLinecap="round" />
        </>
      ) : (
        <>
          <rect x="4" y="4" width="28" height="28" rx="2" fill="none" stroke="var(--color-pass)" strokeWidth="2" />
          <rect x="4" y={4 + 28 * (1 - fill)} width="28" height={28 * fill} fill="var(--color-pass)" opacity="0.55" />
        </>
      )}
    </svg>
  );
}

/** Nine small marks for one run, in verifier order. */
export function CheckPips({ run, checks }: { run: Run; checks: string[] }) {
  const passed = passedChecks(run, checks);
  return (
    <span className="inline-flex items-center gap-2">
      <span className="inline-flex gap-[3px]" role="img" aria-label={`${passed} of ${checks.length} checks passed`}>
        {checks.map((c) => {
          const ok = run.checks[c] === 1;
          return (
            <span
              key={c}
              title={`${checkName(c)}: ${ok ? "passed" : "failed"}`}
              className={
                ok
                  ? "block h-3 w-3 rounded-[2px] bg-pass"
                  : "block h-3 w-3 rounded-[2px] border-[1.5px] border-fail bg-[linear-gradient(135deg,transparent_45%,var(--color-fail)_45%,var(--color-fail)_58%,transparent_58%)]"
              }
            />
          );
        })}
      </span>
      <span className="figure text-sm text-muted">
        {passed}/{checks.length}
      </span>
    </span>
  );
}

export function Reward({ value }: { value: number | null }) {
  if (value === null) return <span className="text-fail">error</span>;
  return value === 1 ? (
    <span className="font-semibold text-pass">reconciled</span>
  ) : (
    <span className="text-fail">not reconciled</span>
  );
}
