"use server";

import { revalidatePath } from "next/cache";
import { CreateNoteSchema } from "./schema";
import { createNote } from "./queries";

// Forms use Server Actions + Zod, not API routes (CLAUDE.md §6 rule 3).
// A form action must return void (Next.js type-checks this at build time).
export async function createNoteAction(formData: FormData): Promise<void> {
  const parsed = CreateNoteSchema.safeParse({
    title: formData.get("title"),
    body: formData.get("body"),
  });
  if (!parsed.success) return;
  createNote(parsed.data.title, parsed.data.body);
  revalidatePath("/");
}
