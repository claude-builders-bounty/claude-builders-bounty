import { countProjectsByStatus, listProjectsForUser } from '../../db/queries/projects';
import { getCurrentUser } from '../../lib/session';
import { ProjectCard } from '../../components/project-card';
import { NewProjectForm } from '../../components/new-project-form';

// C6: this page reads SQLite, so it must never be prerendered at build time.
export const dynamic = 'force-dynamic';

export default async function ProjectsPage() {
  const user = await getCurrentUser();
  const projects = listProjectsForUser(user.id);
  const counts = countProjectsByStatus(user.id);

  return (
    <main className="space-y-8">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold">Projects</h1>
        <p className="text-sm text-neutral-400">
          {counts.active} active · {counts.archived} archived · signed in as {user.displayName}
        </p>
      </header>

      <NewProjectForm />

      {projects.length === 0 ? (
        <p className="text-sm text-neutral-400">No projects yet — create one above.</p>
      ) : (
        <ul className="space-y-3">
          {projects.map((project) => (
            <li key={project.publicId}>
              <ProjectCard project={project} />
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
