import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const headers = {
  "Cache-Control": "private, no-store",
  "X-Robots-Tag": "noindex, nofollow, noarchive",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "SAMEORIGIN",
};

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ path?: string[] }> },
) {
  const { path = [] } = await params;
  const suffix = path.join("/");
  const origin = process.env.FUEL_PLANNER_ORIGIN;
  const key = process.env.FUEL_PLANNER_KEY;
  if (!origin || !key || (suffix && !/^(api\/(cities|route)|map\/[a-f0-9]{64})$/.test(suffix))) {
    return new Response("Not found", { status: 404, headers });
  }

  const url = new URL("/private/fuel-planner" + (suffix ? "/" + suffix : ""), origin);
  for (const name of suffix === "api/cities" ? ["q"] : ["start", "finish", "initial_price"]) {
    const value = request.nextUrl.searchParams.get(name);
    if (value !== null) url.searchParams.set(name, value);
  }
  try {
    const upstream = await fetch(url, {
      headers: { "X-Planner-Key": key },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(25000),
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        ...headers,
        "Content-Type": upstream.headers.get("content-type") ?? "text/plain",
      },
    });
  } catch {
    return Response.json({ error: "Planner unavailable. Please try again." }, { status: 502, headers });
  }
}
