import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // バックエンドAPIへのリバースプロキシ設定
  async rewrites() {
    return [
      {
        source: "/api/backend/:path*",
        destination: `${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}/api/:path*`,
      },
    ];
  },

  // Docker環境での出力設定
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,

  // 画像最適化設定
  images: {
    domains: ["localhost"],
  },
};

export default nextConfig;
