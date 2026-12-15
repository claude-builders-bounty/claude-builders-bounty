import nextEnv from "@next/env";

// Run from the project root, just like Next. Node 24 loads the shared TS schema.
export async function loadCliEnv() {
  nextEnv.loadEnvConfig(process.cwd(), process.env.NODE_ENV !== "production");
  const { env } = await import("../lib/env.ts");
  return env;
}
