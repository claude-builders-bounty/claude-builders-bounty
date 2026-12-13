import { pingDatabase } from '../../../db/queries/health';

// C3 applies to components, not to the one endpoint a load balancer hits.
export const dynamic = 'force-dynamic';

export function GET(): Response {
  const ok = pingDatabase();
  return Response.json({ status: ok ? 'ok' : 'degraded', database: ok }, { status: ok ? 200 : 503 });
}
