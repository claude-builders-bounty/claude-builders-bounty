import { UserCard } from "@/components/user-card";
import { listProjects } from "@/db/queries/projects";
import { listUsers } from "@/db/queries/users";

import { addProject } from "./actions";

// Reads SQLite, so this page must not be prerendered at build time.
export const dynamic = "force-dynamic";

export default function DashboardPage() {
  const users = listUsers();
  const projects = listProjects();

  return (
    <main className="mx-auto max-w-2xl p-8">
      <h1 className="text-2xl font-semibold">Dashboard</h1>

      <section className="mt-6">
        <h2 className="text-lg font-medium">Projects</h2>
        <ul className="mt-2 space-y-1 text-sm">
          {projects.map((p) => (
            <li key={p.id} className="rounded border border-neutral-200 p-2">
              {p.name}
            </li>
          ))}
        </ul>
        <form action={addProject} className="mt-3 flex gap-2">
          <input
            name="name"
            placeholder="New project"
            className="rounded border border-neutral-300 px-2 py-1 text-sm"
          />
          <button type="submit" className="rounded bg-neutral-900 px-3 py-1 text-sm text-white">
            Add
          </button>
        </form>
      </section>

      <section className="mt-8">
        <h2 className="text-lg font-medium">Users</h2>
        {users.length === 0 ? (
          <p className="mt-2 text-sm text-neutral-500">No users yet — run pnpm db:seed.</p>
        ) : (
          <ul className="mt-2 space-y-2">
            {users.map((u) => (
              <UserCard key={u.id} user={u} />
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}