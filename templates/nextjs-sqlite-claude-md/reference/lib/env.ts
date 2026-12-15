import { resolve } from "node:path";
import { z } from "zod";

// Next loads .env* before importing this module. CLI entry points use @next/env first.
export const env = z.object({
  NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
  DATABASE_PATH: z.string().trim().min(1).default("./data/app.db")
    .transform((path) => resolve(path)),
}).parse(process.env);
