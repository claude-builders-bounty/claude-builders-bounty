import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // better-sqlite3 is a native addon; keep it out of the server bundle so
  // Next loads the compiled .node binary instead of trying to trace it.
  serverExternalPackages: ["better-sqlite3"],
};

export default nextConfig;