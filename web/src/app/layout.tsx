import type { Metadata } from "next";
import Link from "next/link";
import { Recursive } from "next/font/google";
import { Nav } from "@/components/Nav";
import { REPO_URL, results } from "@/lib/data";
import "./globals.css";

const recursive = Recursive({
  subsets: ["latin"],
  axes: ["MONO", "CASL"],
  variable: "--font-recursive",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "CutoverBench", template: "%s | CutoverBench" },
  description:
    "AI agents migrate a legacy ERP extract and are graded by whether the books still reconcile.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const generated = results.generated_at.slice(0, 10);
  return (
    <html lang="en" className={recursive.variable}>
      <body className="min-h-screen antialiased">
        <a href="#main" className="skip">
          Skip to content
        </a>
        <header className="mx-auto max-w-6xl px-5 pt-6 sm:px-8">
          <div className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-3 border-b-[3px] border-double border-rule pb-3">
            <Link href="/" className="text-xl font-bold tracking-tight no-underline">
              CutoverBench
            </Link>
            <Nav />
          </div>
        </header>
        <main id="main" className="mx-auto max-w-6xl px-5 pb-20 pt-10 sm:px-8">
          {children}
        </main>
        <footer className="mx-auto max-w-6xl px-5 pb-10 text-sm text-muted sm:px-8">
          <p className="border-t border-rule pt-4">
            Results exported <time dateTime={results.generated_at}>{generated}</time> from Harbor runs.
            Source, tasks and grader are on <a href={REPO_URL}>GitHub</a> under the MIT license.
          </p>
        </footer>
      </body>
    </html>
  );
}
