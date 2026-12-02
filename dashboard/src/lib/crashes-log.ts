/**
 * Reads the monitor's own log files for the crash list.
 *
 * Kept apart from `crashes.ts` so the analysis stays pure and testable and this
 * module — the only one that touches the filesystem — is server-only.
 */

import fs from "node:fs";
import path from "node:path";

import {
  analyzeCrashLogs,
  MONITOR_LOG_FILES,
  type AnalyzeOptions,
  type CrashLogFile,
  type CrashReport,
} from "./crashes";

/** 8 MB is plenty to cover the requested window; these logs can grow to 90 MB. */
const MAX_BYTES_PER_FILE = 8 * 1024 * 1024;

function readTail(filePath: string): { text: string; bytesScanned: number; bytesTotal: number } | null {
  let handle: number | null = null;
  try {
    const stat = fs.statSync(filePath);
    if (!stat.isFile()) return null;
    const bytesTotal = stat.size;
    const start = Math.max(0, bytesTotal - MAX_BYTES_PER_FILE);
    const length = bytesTotal - start;
    if (length <= 0) return { text: "", bytesScanned: 0, bytesTotal };
    handle = fs.openSync(filePath, "r");
    const buffer = Buffer.alloc(length);
    fs.readSync(handle, buffer, 0, length, start);
    let text = buffer.toString("utf8");
    // Drop a partial first line unless we started at the top of the file.
    if (start > 0) {
      const firstBreak = text.indexOf("\n");
      text = firstBreak === -1 ? "" : text.slice(firstBreak + 1);
    }
    return { text, bytesScanned: length, bytesTotal };
  } catch {
    return null;
  } finally {
    if (handle !== null) {
      try {
        fs.closeSync(handle);
      } catch {
        // best effort
      }
    }
  }
}

export function readMonitorLogs(logDir: string | null): CrashLogFile[] {
  if (!logDir) return [];
  const files: CrashLogFile[] = [];
  for (const name of MONITOR_LOG_FILES) {
    const filePath = path.join(logDir, name);
    const tail = readTail(filePath);
    if (!tail) continue;
    let modifiedAt: string | null = null;
    try {
      modifiedAt = fs.statSync(filePath).mtime.toISOString();
    } catch {
      modifiedAt = null;
    }
    files.push({ name, path: filePath, modifiedAt, ...tail });
  }
  return files;
}

export function buildCrashReport(
  options: AnalyzeOptions & { logDir: string | null },
): CrashReport {
  const { logDir, ...analyzeOptions } = options;
  const available = Boolean(logDir) && fs.existsSync(logDir as string);
  const files = available ? readMonitorLogs(logDir) : [];
  return analyzeCrashLogs(files, {
    ...analyzeOptions,
    logDir,
    logDirAvailable: available && files.length > 0,
    notice:
      analyzeOptions.notice ??
      (available
        ? files.length === 0
          ? "Log directory exists but none of the monitor logs are readable from this process."
          : null
        : `No monitor log directory on this host${logDir ? ` (${logDir})` : ""}. Crash evidence lives with the sync and dashboard launchd jobs; a hosted dashboard cannot see it.`),
  });
}
