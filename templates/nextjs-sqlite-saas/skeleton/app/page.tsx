import Link from 'next/link';

export default function HomePage() {
  return (
    <main className="space-y-6">
      <h1 className="text-2xl font-semibold">SQLite SaaS starter</h1>
      <p className="text-sm text-neutral-400">
        Next.js 15 App Router, Server Components, better-sqlite3. Every rule in <code>CLAUDE.md</code> is
        implemented in this skeleton and checked by <code>npm run verify</code>.
      </p>
      <Link className="inline-block underline" href="/projects">
        Open the projects list
      </Link>
    </main>
  );
}
