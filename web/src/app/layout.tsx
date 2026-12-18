import type { Metadata } from "next";
import { Public_Sans } from "next/font/google";
import { WpFoot } from "@/components/wp/WpFoot";
import { WpNav } from "@/components/wp/WpNav";
import "@/styles/main.scss";

const publicSans = Public_Sans({
  subsets: ["latin"],
  variable: "--font-public-sans",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "CutoverBench", template: "%s | CutoverBench" },
  description: "AI agents migrate a legacy ERP extract and are graded by whether the books still reconcile.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={publicSans.variable}>
      <body>
        <a href="#main" className="skip">
          Skip to content
        </a>
        <div className="wp">
          <WpNav />
          <main id="main">{children}</main>
          <WpFoot />
        </div>
      </body>
    </html>
  );
}
