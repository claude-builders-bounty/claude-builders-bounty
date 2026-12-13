import type { Project } from '../db/queries/projects';
import { formatDate } from '../lib/dates';

// Presentational only: no database access, no environment reads (CLAUDE.md §2 / C7).
export function ProjectCard({ project }: { project: Project }) {
  return (
    <article className="rounded border border-neutral-800 p-4">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="font-medium">{project.name}</h2>
        <span className="text-xs uppercase tracking-wide text-neutral-500">{project.status}</span>
      </div>
      <p className="mt-1 text-xs text-neutral-500">
        /{project.slug} · updated {formatDate(project.updatedAt)}
        {project.dueAt === null ? null : <span> · due {formatDate(project.dueAt)}</span>}
      </p>
    </article>
  );
}
