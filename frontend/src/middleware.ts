/**
 * Next.js ミドルウェア: JWT認証ガード
 *
 * - /login 以外のすべてのページで認証を要求
 * - アクセストークンがない場合は /login へリダイレクト
 * - Edge Runtime 対応 (jose を使用)
 */

import { NextResponse, type NextRequest } from "next/server";
import { jwtVerify, type JWTPayload } from "jose";

// ---------------------------------------------------------------------------
// 定数
// ---------------------------------------------------------------------------

/** 認証不要のパブリックパス */
const PUBLIC_PATHS = ["/login", "/api/"];

/** アクセストークンを格納するクッキー名（SSR時フォールバック用） */
const ACCESS_TOKEN_COOKIE = "access_token";

// ---------------------------------------------------------------------------
// ミドルウェア本体
// ---------------------------------------------------------------------------

export async function middleware(request: NextRequest): Promise<NextResponse> {
  const { pathname } = request.nextUrl;

  // パブリックパスはスキップ
  if (PUBLIC_PATHS.some((p) => pathname.startsWith(p))) {
    return NextResponse.next();
  }

  // トークンの取得: クッキー優先 → Authorization ヘッダー
  const token =
    request.cookies.get(ACCESS_TOKEN_COOKIE)?.value ??
    request.headers.get("Authorization")?.replace("Bearer ", "");

  if (!token) {
    // 未認証 → ログインページへリダイレクト
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("from", pathname);
    return NextResponse.redirect(loginUrl);
  }

  // トークンの検証 (署名 + 有効期限)
  try {
    const secret = new TextEncoder().encode(
      process.env.JWT_SECRET ?? "dev-secret-key"
    );
    await jwtVerify(token, secret) as { payload: JWTPayload };
    return NextResponse.next();
  } catch {
    // 無効・期限切れトークン → ログインページへリダイレクト
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("from", pathname);
    loginUrl.searchParams.set("reason", "token_expired");
    return NextResponse.redirect(loginUrl);
  }
}

// ---------------------------------------------------------------------------
// マッチャー設定
// ---------------------------------------------------------------------------

export const config = {
  matcher: [
    /*
     * 以下を除くすべてのパスにミドルウェアを適用:
     * - _next/static (静的ファイル)
     * - _next/image (画像最適化)
     * - favicon.ico
     * - public ディレクトリのファイル
     */
    "/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)",
  ],
};
