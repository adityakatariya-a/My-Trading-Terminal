import { NextResponse, type NextRequest } from "next/server";

const ENGINE_URL = (process.env.ENGINE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);
const ENGINE_TOKEN = process.env.ENGINE_API_TOKEN;
const SEGMENT = /^[a-zA-Z0-9_-]+$/;

function errorResponse(
  status: number,
  code: string,
  message: string,
): NextResponse {
  return NextResponse.json({ error: { code, message } }, { status });
}

async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const { path } = await context.params;
  if (!path?.length || !path.every((segment) => SEGMENT.test(segment))) {
    return errorResponse(400, "INVALID_PATH", "Invalid engine path.");
  }

  const url = new URL(`${ENGINE_URL}/api/v1/${path.join("/")}`);
  request.nextUrl.searchParams.forEach((value, key) => {
    url.searchParams.set(key, value);
  });

  const headers: Record<string, string> = { accept: "application/json" };
  if (ENGINE_TOKEN) headers["x-engine-token"] = ENGINE_TOKEN;
  const authorization = request.headers.get("authorization");
  if (authorization) headers["authorization"] = authorization;

  let body: string | undefined;
  if (request.method !== "GET" && request.method !== "HEAD") {
    body = await request.text();
    headers["content-type"] =
      request.headers.get("content-type") ?? "application/json";
  }

  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch (error) {
    const timedOut = error instanceof Error && error.name === "TimeoutError";
    return errorResponse(
      timedOut ? 504 : 503,
      timedOut ? "ENGINE_TIMEOUT" : "ENGINE_UNAVAILABLE",
      timedOut
        ? "The analysis engine timed out."
        : "The analysis engine is not reachable.",
    );
  }

  const contentType = upstream.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return errorResponse(
      502,
      "ENGINE_BAD_RESPONSE",
      "The analysis engine returned an unexpected response.",
    );
  }

  const text = await upstream.text();
  return new NextResponse(text, {
    status: upstream.status,
    headers: {
      "content-type": "application/json",
      "cache-control": "no-store",
    },
  });
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE };
