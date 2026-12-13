import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'SQLite SaaS starter',
  description: 'Next.js 15 App Router + better-sqlite3',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="mx-auto max-w-3xl px-6 py-10">{children}</body>
    </html>
  );
}
