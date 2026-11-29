import { NextRequest } from "next/server";
import { AppError, toErrorResponse } from "@/lib/errors";
import {
  CreateNoteSchema,
  ListNotesQuerySchema,
} from "@/features/notes/schema";
import { createNote, listNotes } from "@/features/notes/queries";

// GET /api/notes — list (default 20, max 100). POST /api/notes — create.
// Input is validated with Zod before touching the database (CLAUDE.md §7.2).
export async function GET(request: NextRequest) {
  try {
    const parsed = ListNotesQuerySchema.safeParse(
      Object.fromEntries(request.nextUrl.searchParams),
    );
    if (!parsed.success) {
      throw new AppError("VALIDATION_FAILED", 400, "Invalid query params.");
    }
    return Response.json(
      listNotes(parsed.data.limit, parsed.data.offset),
    );
  } catch (err) {
    return toErrorResponse(err);
  }
}

export async function POST(request: NextRequest) {
  try {
    const parsed = CreateNoteSchema.safeParse(await request.json());
    if (!parsed.success) {
      throw new AppError("VALIDATION_FAILED", 400, "Invalid note data.");
    }
    return Response.json(createNote(parsed.data.title, parsed.data.body), {
      status: 201,
    });
  } catch (err) {
    return toErrorResponse(err);
  }
}
