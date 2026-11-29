import type { NextConfig } from "next";

// Perigee is a fully static site: all numbers come from precomputed JSON in
// public/data, so Vercel never runs Python, never calls Space-Track, and holds no secrets.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
};

export default nextConfig;
