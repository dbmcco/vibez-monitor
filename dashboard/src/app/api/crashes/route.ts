import { NextRequest, NextResponse } from "next/server";

import { buildCrashReport } from "@/lib/crashes-log";
import { resolveLogDir } from "@/lib/crashes";

export const dynamic = "force-dynamic";

function parseDays(raw: string | null): number {
  const parsed = Number.parseInt(raw || "", 10);
  if (!Number.isFinite(parsed)) return 30;
  return Math.min(Math.max(parsed, 1), 365);
}

export async function GET(request: NextRequest) {
  try {
    const days = parseDays(request.nextUrl.searchParams.get("days"));
    const report = buildCrashReport({ logDir: resolveLogDir(), windowDays: days });
    return NextResponse.json({ report });
  } catch (error) {
    console.error("GET /api/crashes failed:", error);
    return NextResponse.json({ report: null }, { status: 500 });
  }
}
