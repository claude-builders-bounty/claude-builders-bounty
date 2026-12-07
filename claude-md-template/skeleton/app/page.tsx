import Link from "next/link";

export default function HomePage() {
  return (
    <main className="mx-auto max-w-2xl p-8">
      <h1 className="text-2xl font-semibold">Next.js + SQLite SaaS</h1>
      <p className="mt-2 text-neutral-600">
        Opinionated starter: Next.js 15 App Router, better-sqlite3, node:test. The
        conventions live in CLAUDE.md.
      </p>
      <nav className="mt-6 flex gap-4 text-sm underline">
        <Link href="/dashboard">Dashboard</Link>
        <Link href="/api/health">API health</Link>
      </nav>
    </main>
  );
}