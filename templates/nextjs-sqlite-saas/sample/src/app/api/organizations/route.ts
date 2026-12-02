import { NextResponse } from "next/server";
import { listUsersByOrg } from "@/lib/organizations";

// Route handlers exist for webhooks and external clients ONLY.
// Browser UI mutations go through Server Actions (src/app/page.tsx),
// not through this route. Note the org scoping: no orgId, no data.
export async function GET(request: Request) {
  const orgId = new URL(request.url).searchParams.get("orgId");
  if (!orgId) {
    return NextResponse.json({ error: "orgId is required" }, { status: 400 });
  }
  const rows = await listUsersByOrg(orgId);
  return NextResponse.json(rows);
}
