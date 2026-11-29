import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  title: "Notes — CLAUDE.md demo",
  description: "Demo app for the Next.js 15 + SQLite CLAUDE.md template.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "sans-serif", margin: "2rem" }}>
        {children}
      </body>
    </html>
  );
}
