import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  // better-sqlite3 is a native addon: it must stay a runtime require, not be bundled.
  serverExternalPackages: ['better-sqlite3'],
  reactStrictMode: true,
};

export default nextConfig;
