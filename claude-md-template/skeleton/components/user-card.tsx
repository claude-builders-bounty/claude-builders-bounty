import type { User } from "@/db/queries/users";

// Presentational: typed props in, markup out. No db, no env, no fetching —
// that is what makes it trivially testable and cacheable.
export function UserCard({ user }: { user: User }) {
  return (
    <li className="rounded border border-neutral-200 p-3 text-sm">
      <span className="font-medium">{user.name}</span>{" "}
      <span className="text-neutral-500">{user.email}</span>
    </li>
  );
}