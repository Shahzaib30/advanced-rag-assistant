import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  // Produces a self-contained server, which keeps the Docker image small.
  output: "standalone",
};

export default nextConfig;
