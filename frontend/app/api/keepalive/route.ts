export const runtime = "edge";

export async function GET() {
  const apiUrl = (
    process.env.BACKEND_API_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "https://ai-bot-tp8d.onrender.com"
  ).replace(/\/+$/, "");

  try {
    const res = await fetch(`${apiUrl}/health`, {
      method: "GET",
      cache: "no-store",
    });

    if (!res.ok) {
      return Response.json(
        { status: "degraded", upstream_status: res.status },
        { status: 502, headers: { "Cache-Control": "no-store" } }
      );
    }

    const backend = await res.json();
    return Response.json(
      { status: "ok", backend },
      { status: 200, headers: { "Cache-Control": "no-store" } }
    );
  } catch {
    return Response.json(
      { status: "unreachable" },
      { status: 503, headers: { "Cache-Control": "no-store" } }
    );
  }
}
