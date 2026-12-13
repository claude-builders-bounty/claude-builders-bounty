'use server';

import { revalidatePath } from 'next/cache';
import { z } from 'zod';
import { createProject } from '../../db/queries/projects';
import { getCurrentUser } from '../../lib/session';

// C4: validate with zod, return a discriminated result, never throw for user input.
export type CreateProjectState = { ok: true; publicId: string } | { ok: false; error: string };

const CreateProjectInput = z.object({
  name: z.string().trim().min(1, 'Name is required').max(80, 'Name must be 80 characters or fewer'),
  slug: z
    .string()
    .trim()
    .regex(/^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$/, 'Slug: 3-40 chars, lowercase letters, digits and dashes'),
});

export async function createProjectAction(
  _previous: CreateProjectState | null,
  formData: FormData,
): Promise<CreateProjectState> {
  const parsed = CreateProjectInput.safeParse({
    name: formData.get('name') ?? '',
    slug: formData.get('slug') ?? '',
  });

  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? 'Invalid input' };
  }

  const user = await getCurrentUser();
  try {
    const project = createProject({ userId: user.id, name: parsed.data.name, slug: parsed.data.slug });
    revalidatePath('/projects'); // C5
    return { ok: true, publicId: project.publicId };
  } catch (error) {
    // UNIQUE(user_id, slug) is the only expected conflict here.
    const message = error instanceof Error ? error.message : 'Unknown error';
    return { ok: false, error: message.includes('UNIQUE') ? 'That slug is already taken' : message };
  }
}
