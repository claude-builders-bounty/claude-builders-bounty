import { getDb } from "@/db/connection";

// Never cache: health must reflect the live database.
export const dynamic = "force-dynamic";

export function GET() {
  const row = getDb().prepare("SELECT 1 AS ok").get() as { ok: number } | undefined;
  return Response.json({ ok: row?.ok === 1 });
}