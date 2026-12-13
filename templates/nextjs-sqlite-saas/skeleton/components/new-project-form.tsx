'use client';

import { useActionState } from 'react';
import { createProjectAction, type CreateProjectState } from '../app/projects/actions';

// A leaf: state + events only, and it receives its action from the server segment.
export function NewProjectForm() {
  const [state, formAction, pending] = useActionState<CreateProjectState | null, FormData>(
    createProjectAction,
    null,
  );

  return (
    <form action={formAction} className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col text-xs text-neutral-400">
        Name
        <input className="mt-1 rounded border border-neutral-700 bg-transparent px-2 py-1" name="name" required />
      </label>
      <label className="flex flex-col text-xs text-neutral-400">
        Slug
        <input
          className="mt-1 rounded border border-neutral-700 bg-transparent px-2 py-1"
          name="slug"
          placeholder="my-project"
          required
        />
      </label>
      <button className="rounded border border-neutral-600 px-3 py-1 text-sm" disabled={pending} type="submit">
        {pending ? 'Creating…' : 'Create'}
      </button>
      {state && !state.ok ? <p className="basis-full text-xs text-red-400">{state.error}</p> : null}
    </form>
  );
}
