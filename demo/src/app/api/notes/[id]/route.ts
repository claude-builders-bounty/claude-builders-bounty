import { NextRequest } from "next/server";
import { AppError, toErrorResponse } from "@/lib/errors";
import { deleteNote, getNoteById } from "@/features/notes/queries";

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const note = getNoteById(Number((await params).id));
    if (!note) throw new AppError("NOT_FOUND", 404, "Note not found.");
    return Response.json(note);
  } catch (err) {
    return toErrorResponse(err);
  }
}

export async function DELETE(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    const deleted = deleteNote(Number((await params).id));
    if (!deleted) throw new AppError("NOT_FOUND", 404, "Note not found.");
    return Response.json({ ok: true });
  } catch (err) {
    return toErrorResponse(err);
  }
}
