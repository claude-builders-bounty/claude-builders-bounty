import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // better-sqlite3 is a native module: keep it out of the client bundle
  // and load it only from server code (see src/db/client.ts).
  serverExternalPackages: ["better-sqlite3"],
};

export default nextConfig;
