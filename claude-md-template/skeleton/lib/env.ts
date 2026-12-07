import { z } from "zod";

// Every environment variable is declared and validated here. Nothing else in
// the codebase reads process.env directly, so a missing or malformed variable
// fails at boot with a readable message instead of at 3am in production.
const Env = z.object({
  // Relative to the project root (where you run pnpm from).
  DATABASE_PATH: z.string().min(1).default("./data/app.db"),
});

export const env = Env.parse(process.env);