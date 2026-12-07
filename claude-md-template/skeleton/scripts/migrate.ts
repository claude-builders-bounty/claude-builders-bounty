import { getDb } from "../db/connection.ts";
import { runMigrations } from "../db/migrate.ts";

// Thin CLI: all logic lives in db/migrate.ts so tests import and exercise it
// directly instead of shelling out to a subprocess.
const applied = runMigrations(getDb());
console.log(applied === 0 ? "Already up to date." : `Applied ${applied} migration(s).`);