// The ONLY file that reads process.env (CLAUDE.md §2 rule 3, §8).
import { z } from "zod";

const EnvSchema = z.object({
  DATABASE_PATH: z.string().default("./db/app.db"),
  APP_URL: z.string().url().default("http://localhost:3000"),
  NODE_ENV: z
    .enum(["development", "test", "production"])
    .default("development"),
});

export const env = EnvSchema.parse(process.env);
