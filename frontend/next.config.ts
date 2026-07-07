import type { NextConfig } from "next";
import path from "node:path";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Standalone server output for a small Docker runtime image (deployment).
  output: "standalone",
  // Pin the workspace root (a stray parent lockfile otherwise confuses Next).
  outputFileTracingRoot: path.join(__dirname),
  // Proxy /api to the FastAPI backend in dev so the browser stays same-origin
  // (simplifies cookies/CORS). In prod, Nginx fronts both.
  async rewrites() {
    const apiUrl = process.env.BACKEND_ORIGIN ?? "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
