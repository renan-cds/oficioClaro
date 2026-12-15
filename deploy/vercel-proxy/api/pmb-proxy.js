import { timingSafeEqual } from "node:crypto";

const ALLOWED_HOSTS = new Set([
  "www2.bauru.sp.gov.br",
  "www.bauru.sp.gov.br",
]);

const SAFE_RESPONSE_HEADERS = [
  "content-type",
  "content-disposition",
  "cache-control",
  "last-modified",
  "etag",
];

function tokensMatch(expected, received) {
  if (!expected || !received) return false;
  const a = Buffer.from(expected, "utf8");
  const b = Buffer.from(received, "utf8");
  if (a.length !== b.length) return false;
  return timingSafeEqual(a, b);
}

function extractToken(request) {
  const direct = (request.headers.get("x-proxy-token") || "").trim();
  if (direct) return direct;
  const auth = (request.headers.get("authorization") || "").trim();
  if (auth.toLowerCase().startsWith("bearer ")) {
    return auth.slice(7).trim();
  }
  return "";
}

function validateTarget(rawUrl) {
  if (!rawUrl) return { error: "Missing url query parameter", status: 400 };
  let parsed;
  try {
    parsed = new URL(rawUrl);
  } catch {
    return { error: "Invalid url query parameter", status: 400 };
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return { error: "Only http and https protocols are allowed", status: 403 };
  }
  if (!ALLOWED_HOSTS.has(parsed.hostname.toLowerCase())) {
    return { error: "Target host is not in allowlist", status: 403 };
  }
  return { url: parsed.toString() };
}

async function handleProxy(request) {
  const expectedToken = (process.env.PMB_PROXY_TOKEN || "").trim();
  if (!expectedToken) {
    return Response.json(
      { error: "PMB_PROXY_TOKEN is not configured on this deployment" },
      { status: 503 }
    );
  }

  const receivedToken = extractToken(request);
  if (!tokensMatch(expectedToken, receivedToken)) {
    return Response.json({ error: "Unauthorized" }, { status: 401 });
  }

  const reqUrl = new URL(request.url);
  if (reqUrl.searchParams.get("ping") === "1") {
    return Response.json({
      ok: true,
      region: process.env.VERCEL_REGION || "unknown",
      runtime: "nodejs",
    });
  }

  const check = validateTarget(reqUrl.searchParams.get("url") || "");
  if (check.error) {
    return Response.json({ error: check.error }, { status: check.status });
  }

  const upstreamHeaders = new Headers({
    "user-agent":
      request.headers.get("user-agent") ||
      "Mozilla/5.0 (compatible; OficioClaro/1.0)",
    accept: request.headers.get("accept") || "*/*",
    "accept-language": "pt-BR,pt;q=0.9,en;q=0.5",
  });

  const cookie = request.headers.get("cookie");
  if (cookie) upstreamHeaders.set("cookie", cookie);

  const init = {
    method: request.method,
    headers: upstreamHeaders,
    redirect: "follow",
    signal: request.signal,
  };

  if (request.method === "POST") {
    const contentType = request.headers.get("content-type");
    if (contentType) upstreamHeaders.set("content-type", contentType);
    init.body = await request.arrayBuffer();
  }

  let upstream;
  try {
    upstream = await fetch(check.url, init);
  } catch (err) {
    return Response.json(
      {
        error: "Upstream fetch failed",
        detail: err instanceof Error ? err.message : String(err),
        region: process.env.VERCEL_REGION || "unknown",
      },
      { status: 502 }
    );
  }

  const outHeaders = new Headers();
  for (const name of SAFE_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) outHeaders.set(name, value);
  }

  if (typeof upstream.headers.getSetCookie === "function") {
    for (const sc of upstream.headers.getSetCookie()) {
      outHeaders.append("set-cookie", sc);
    }
  } else {
    const sc = upstream.headers.get("set-cookie");
    if (sc) outHeaders.set("set-cookie", sc);
  }

  outHeaders.set("x-proxy-region", process.env.VERCEL_REGION || "unknown");
  outHeaders.set("x-upstream-status", String(upstream.status));

  // Streaming response bypasses Vercel's 4.5 MB buffered payload cap (PDFs > 4.5 MB).
  return new Response(upstream.body, {
    status: upstream.status,
    headers: outHeaders,
  });
}

export async function GET(request) {
  return handleProxy(request);
}

export async function POST(request) {
  return handleProxy(request);
}
