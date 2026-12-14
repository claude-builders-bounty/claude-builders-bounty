import { z } from "zod";

/**
 * Server environment, validated once at import time (CLAUDE.md §9).
 * The process fails fast with the exact missing/invalid key.
 * NEXT_PUBLIC_* vars are public by definition — never put secrets here.
 */
const schema = z.object({
  NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
  DATABASE_PATH: z.string().min(1).default("./data/app.db"),
});

const parsed = schema.safeParse(process.env);

if (!parsed.success) {
  const issues = parsed.error.issues
    .map((issue) => `${issue.path.join(".")}: ${issue.message}`)
    .join("\n");
  throw new Error(`Invalid environment:\n${issues}`);
}

export const env = parsed.data;
