"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import { getDb } from "@/db/connection";
import { createProject } from "@/db/queries/projects";
import { firstUser } from "@/db/queries/users";

const AddProject = z.object({
  name: z.string().min(1, "Project name is required"),
});

// Mutations are server actions: parse at the boundary, call one query,
// revalidate the path you changed. route.ts handlers are for webhooks and
// external consumers, not for the app's own forms.
export async function addProject(formData: FormData): Promise<void> {
  const { name } = AddProject.parse({ name: formData.get("name") });

  // No auth yet: attribute to the first user. Replace once login exists.
  const owner = firstUser(getDb());
  if (!owner) throw new Error("No users yet — run pnpm db:seed.");

  createProject(getDb(), { userId: owner.id, name });
  revalidatePath("/dashboard");
}