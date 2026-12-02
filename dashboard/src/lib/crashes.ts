/**
 * Crash list for the monitor's dashboard.
 *
 * Every row is read off a real monitor log — `sync.log`, `dashboard-stderr.log`,
 * `healthcheck.log` — written by the launchd jobs in this repo. Nothing here
 * invents a crash, and nothing here parses group-chat content: the inputs are
 * the monitor's own run logs.
 *
 * Parsing is deliberately pure (text in, report out) so the rules can be
 * unit-tested against verbatim log excerpts. File reading lives in
 * `crashes-log.ts`; the Next route wires the two together.
 */

export type CrashKind = "crash" | "monitor";
export type CrashState = "open" | "fixed";

export interface CrashLogFile {
  name: string;
  path: string;
  /** Log text actually scanned (may be a tail slice of a larger file). */
  text: string;
  bytesScanned: number;
  bytesTotal: number;
  /** ISO timestamp of the file's last write, or null when absent. */
  modifiedAt: string | null;
}

export interface CrashRecord {
  id: string;
  kind: CrashKind;
  /** What failed, in words. */
  failure: string;
  /** Root exception when the log carries a traceback. */
  cause: string | null;
  /** Occurrences inside the requested window (dated logs only). */
  occurrences: number;
  /** Occurrences anywhere in the scanned text. */
  occurrences_scanned: number;
  first_seen: string | null;
  last_seen: string | null;
  state: CrashState;
  source: string;
  /** False when the log has no timestamps; counts are then file-wide. */
  dated: boolean;
  note: string | null;
}

export interface CrashSourceCoverage {
  name: string;
  path: string;
  present: boolean;
  scanned: boolean;
  bytes_scanned: number;
  bytes_total: number;
  modified_at: string | null;
  covers_from: string | null;
  covers_to: string | null;
  /** How often this log is expected to be written, when that is known. */
  expected_write_seconds: number | null;
  /** True when the log has gone quiet for longer than that expectation. */
  stale: boolean;
  note: string | null;
}

export interface CrashReport {
  generated_at: string;
  window_days: number;
  window_start: string;
  window_end: string;
  open_window_hours: number;
  log_dir: string | null;
  log_dir_available: boolean;
  notice: string | null;
  /** Crash restarts inside the requested window (dated logs only). */
  total_crashes_window: number;
  /** Crash restarts found in logs that carry no timestamps; not window-bounded. */
  total_crashes_undated: number;
  total_monitor_failures: number;
  crashes: CrashRecord[];
  sources: CrashSourceCoverage[];
}

export interface AnalyzeOptions {
  now?: Date;
  windowDays?: number;
  openWindowHours?: number;
  logDir?: string | null;
  logDirAvailable?: boolean;
  notice?: string | null;
}

const DEFAULT_WINDOW_DAYS = 30;
const DEFAULT_OPEN_WINDOW_HOURS = 24;

/** `2026-09-28 22:09:32,740` — the formatter used by vibez.sync. */
const LOG_TIMESTAMP = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})/;
/** `ConnectionRefusedError: [Errno 61] Connection refused` — final traceback line. */
const EXCEPTION_LINE = /^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Timeout)):?\s*(.*)$/;
const HEALTHCHECK_FAIL =
  /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})\s+\S*\s*healthcheck: FAIL —\s*(.+)$/;

interface LogSignature {
  id: string;
  kind: CrashKind;
  source: string;
  failure: string;
  match: RegExp;
  /** Whether a traceback follows the matched line and should supply the cause. */
  readTraceback?: boolean;
  /** Log carries no per-record timestamps; counts are file-wide. */
  undated?: boolean;
}

/**
 * Signatures of things that actually took the monitor down, as emitted by the
 * code in this repo (`backend/scripts/run_sync.py`, `dashboard/scripts/`).
 */
const SIGNATURES: LogSignature[] = [
  {
    id: "beeper-source-crash",
    kind: "crash",
    source: "sync.log",
    failure: "Beeper ingestion source crashed and was restarted",
    match: /\svibez\.[\w.]+\s+ERROR\s+Beeper source crashed; restarting in \d+s/,
    readTraceback: true,
  },
  {
    id: "google-groups-source-crash",
    kind: "crash",
    source: "sync.log",
    failure: "Google Groups ingestion source crashed and was restarted",
    match: /\svibez\.[\w.]+\s+ERROR\s+Google Groups source crashed; restarting in \d+s/,
    readTraceback: true,
  },
  {
    id: "sync-loop-error",
    kind: "crash",
    source: "sync.log",
    failure: "Sync loop raised out of its poll cycle",
    match: /\svibez\.[\w.]+\s+ERROR\s+Error in sync loop\. Retrying in \d+s/,
    readTraceback: true,
  },
  {
    id: "room-fetch-failure",
    kind: "crash",
    source: "sync.log",
    failure: "Room message fetch failed",
    match: /\svibez\.[\w.]+\s+ERROR\s+Failed to fetch messages for /,
    readTraceback: true,
  },
  {
    id: "dashboard-node-crash",
    kind: "crash",
    source: "dashboard-stderr.log",
    failure: "Dashboard process exited before serving (node fatal error)",
    match: /^Node\.js v\d+\./,
    undated: true,
  },
];

function timestampOf(line: string): number | null {
  const match = LOG_TIMESTAMP.exec(line);
  if (!match) return null;
  const epoch = Date.parse(`${match[1]}T${match[2]}`);
  return Number.isFinite(epoch) ? epoch : null;
}

function stampOf(line: string): string | null {
  const match = LOG_TIMESTAMP.exec(line);
  return match ? `${match[1]} ${match[2]}` : null;
}

function trimmedStamp(iso: string | null): string | null {
  if (!iso) return null;
  return iso.slice(0, 16).replace("T", " ");
}

function findCause(lines: string[], fromIndex: number): string | null {
  let cause: string | null = null;
  const limit = Math.min(lines.length, fromIndex + 80);
  for (let index = fromIndex + 1; index < limit; index += 1) {
    const line = lines[index] ?? "";
    if (EXCEPTION_LINE.test(line)) {
      cause = line.trim();
      continue;
    }
    // A new log record starts here; the traceback is over. Blank lines are kept
    // as part of the scan: chained Python tracebacks separate with one.
    if (timestampOf(line) !== null) break;
  }
  return cause;
}

/** `last write 4384s ago` → `last write Ns ago`, so one failure shape groups together. */
function healthcheckTemplate(message: string): string {
  return message
    .replace(/\d{4}-\d{2}-\d{2}/g, "<date>")
    .replace(/\d+/g, "N")
    .trim();
}

function stateFor(
  lastEpoch: number | null,
  fileModifiedEpoch: number | null,
  openWindowHours: number,
  nowEpoch: number,
): { state: CrashState; note: string } {
  const cutoff = nowEpoch - openWindowHours * 60 * 60 * 1000;
  const reference = lastEpoch ?? fileModifiedEpoch;
  if (reference === null) {
    return { state: "fixed", note: "no timestamp available in this log" };
  }
  if (reference >= cutoff) {
    return {
      state: "open",
      note: lastEpoch === null
        ? `log still being written (last write ${new Date(reference).toISOString().slice(0, 16).replace("T", " ")} UTC)`
        : `still occurring within the last ${openWindowHours}h`,
    };
  }
  const hours = Math.floor((nowEpoch - reference) / (60 * 60 * 1000));
  const age = hours >= 48 ? `${Math.floor(hours / 24)}d ago` : `${hours}h ago`;
  return {
    state: "fixed",
    note: `no occurrence since ${new Date(reference).toISOString().slice(0, 10)} (${age})`,
  };
}

interface SignatureAccumulator {
  signature: LogSignature;
  count: number;
  inWindow: number;
  firstSeen: string | null;
  firstEpoch: number | null;
  lastSeen: string | null;
  lastEpoch: number | null;
  cause: string | null;
}

function newAccumulator(signature: LogSignature): SignatureAccumulator {
  return {
    signature,
    count: 0,
    inWindow: 0,
    firstSeen: null,
    firstEpoch: null,
    lastSeen: null,
    lastEpoch: null,
    cause: null,
  };
}

function accumulate(
  accumulator: SignatureAccumulator,
  lineIndex: number,
  lines: string[],
  windowStart: number,
): void {
  accumulator.count += 1;
  const line = lines[lineIndex] ?? "";
  const epoch = accumulator.signature.undated ? null : timestampOf(line);
  if (epoch !== null) {
    const stamp = stampOf(line);
    if (accumulator.firstEpoch === null || epoch < accumulator.firstEpoch) {
      accumulator.firstEpoch = epoch;
      accumulator.firstSeen = stamp;
    }
    if (accumulator.lastEpoch === null || epoch > accumulator.lastEpoch) {
      accumulator.lastEpoch = epoch;
      accumulator.lastSeen = stamp;
    }
    if (epoch >= windowStart) accumulator.inWindow += 1;
  }
  if (accumulator.signature.readTraceback && !accumulator.cause) {
    accumulator.cause = findCause(lines, lineIndex);
  }
}

function coverageFrom(
  file: CrashLogFile,
  records: CrashRecord[],
  scanned: boolean,
  note: string | null,
  nowEpoch: number,
): CrashSourceCoverage {
  const dated = records.filter((record) => record.source === file.name && record.dated);
  const from = dated.map((record) => record.first_seen).filter((v): v is string => Boolean(v)).sort()[0] ?? null;
  const to = dated.map((record) => record.last_seen).filter((v): v is string => Boolean(v)).sort().at(-1) ?? null;
  const expected = EXPECTED_WRITE_SECONDS[file.name] ?? null;
  const modifiedEpoch = file.modifiedAt === null ? null : Date.parse(file.modifiedAt);
  const quietSeconds =
    modifiedEpoch === null || !Number.isFinite(modifiedEpoch)
      ? null
      : Math.floor((nowEpoch - modifiedEpoch) / 1000);
  return {
    name: file.name,
    path: file.path,
    present: true,
    scanned,
    bytes_scanned: scanned ? file.bytesScanned : 0,
    bytes_total: file.bytesTotal,
    modified_at: file.modifiedAt,
    covers_from: from,
    covers_to: to ?? trimmedStamp(file.modifiedAt),
    expected_write_seconds: expected,
    stale: expected !== null && quietSeconds !== null && quietSeconds > expected,
    note,
  };
}

/** How often each log should be written before its silence becomes a finding. */
const EXPECTED_WRITE_SECONDS: Record<string, number> = {
  // launchd runs the healthcheck every 1800s; two missed runs is silence.
  // sync.log is deliberately absent: the daemon only writes when a message
  // arrives, so a quiet hour there is normal traffic, not a dead monitor.
  "healthcheck.log": 3600,
};

/**
 * Turn scanned monitor logs into the crash list. Pure: same inputs, same rows.
 */
export function analyzeCrashLogs(
  files: CrashLogFile[],
  options: AnalyzeOptions = {},
): CrashReport {
  const now = options.now ?? new Date();
  const nowEpoch = now.getTime();
  const windowDays = options.windowDays ?? DEFAULT_WINDOW_DAYS;
  const openWindowHours = options.openWindowHours ?? DEFAULT_OPEN_WINDOW_HOURS;
  const windowStartEpoch = nowEpoch - windowDays * 24 * 60 * 60 * 1000;

  const records: CrashRecord[] = [];
  const coverage: CrashSourceCoverage[] = [];

  for (const file of files) {
    const lines = file.text.split("\n");
    const modifiedEpochRaw = file.modifiedAt === null ? null : Date.parse(file.modifiedAt);
    const modifiedEpoch = Number.isFinite(modifiedEpochRaw as number) ? (modifiedEpochRaw as number) : null;
    const signatureRows = SIGNATURES.filter((signature) => signature.source === file.name);

    if (signatureRows.length > 0) {
      const accumulators = new Map<string, SignatureAccumulator>();
      for (let index = 0; index < lines.length; index += 1) {
        const line = lines[index] ?? "";
        for (const signature of signatureRows) {
          if (!signature.match.test(line)) continue;
          let accumulator = accumulators.get(signature.id);
          if (!accumulator) {
            accumulator = newAccumulator(signature);
            accumulators.set(signature.id, accumulator);
          }
          accumulate(accumulator, index, lines, windowStartEpoch);
        }
      }
      for (const accumulator of accumulators.values()) {
        const { state, note } = stateFor(
          accumulator.lastEpoch,
          modifiedEpoch,
          openWindowHours,
          nowEpoch,
        );
        records.push({
          id: accumulator.signature.id,
          kind: accumulator.signature.kind,
          failure: accumulator.signature.failure,
          cause: accumulator.cause,
          occurrences: accumulator.signature.undated ? accumulator.count : accumulator.inWindow,
          occurrences_scanned: accumulator.count,
          first_seen: accumulator.signature.undated ? null : accumulator.firstSeen,
          last_seen: accumulator.signature.undated
            ? trimmedStamp(file.modifiedAt)
            : accumulator.lastSeen,
          state,
          source: file.name,
          dated: !accumulator.signature.undated,
          note: accumulator.signature.undated
            ? `${note}; this log carries no timestamps, so the count is the whole ${(file.bytesScanned / 1_048_576).toFixed(1)} MB scanned`
            : note,
        });
      }
      coverage.push(coverageFrom(file, records, true, null, nowEpoch));
      continue;
    }

    if (file.name === "healthcheck.log") {
      const groups = new Map<
        string,
        { message: string; count: number; inWindow: number; first: string | null; firstEpoch: number | null; last: string | null; lastEpoch: number | null }
      >();
      for (const line of lines) {
        const match = HEALTHCHECK_FAIL.exec(line);
        if (!match) continue;
        const stamp = `${match[1]} ${match[2]}`;
        const epoch = Date.parse(`${match[1]}T${match[2]}`);
        const message = (match[3] ?? "").trim();
        const key = healthcheckTemplate(message);
        let group = groups.get(key);
        if (!group) {
          group = { message, count: 0, inWindow: 0, first: stamp, firstEpoch: null, last: stamp, lastEpoch: null };
          groups.set(key, group);
        }
        group.count += 1;
        if (Number.isFinite(epoch)) {
          if (group.firstEpoch === null || epoch < group.firstEpoch) {
            group.firstEpoch = epoch;
            group.first = stamp;
          }
          if (group.lastEpoch === null || epoch > group.lastEpoch) {
            group.lastEpoch = epoch;
            group.last = stamp;
          }
          if (epoch >= windowStartEpoch) group.inWindow += 1;
        }
      }
      for (const [key, group] of groups) {
        const { state, note } = stateFor(group.lastEpoch, modifiedEpoch, openWindowHours, nowEpoch);
        records.push({
          id: `healthcheck:${key.slice(0, 60)}`,
          kind: "monitor",
          failure: `Healthcheck failure — ${key}`,
          cause: null,
          occurrences: group.inWindow,
          occurrences_scanned: group.count,
          first_seen: group.first,
          last_seen: group.last,
          state,
          source: file.name,
          dated: true,
          note,
        });
      }
      coverage.push(coverageFrom(file, records, true, null, nowEpoch));
      continue;
    }

    coverage.push(
      coverageFrom(file, records, false, "not scanned (duplicate of sync.log, or not a crash source)", nowEpoch),
    );
  }

  const isOpen = (record: CrashRecord) => record.state === "open";
  records.sort((a, b) => {
    if (isOpen(a) !== isOpen(b)) return isOpen(a) ? -1 : 1;
    if (b.occurrences !== a.occurrences) return b.occurrences - a.occurrences;
    return (b.last_seen ?? "").localeCompare(a.last_seen ?? "");
  });

  return {
    generated_at: now.toISOString(),
    window_days: windowDays,
    window_start: new Date(windowStartEpoch).toISOString(),
    window_end: now.toISOString(),
    open_window_hours: openWindowHours,
    log_dir: options.logDir ?? null,
    log_dir_available: options.logDirAvailable ?? files.length > 0,
    notice: options.notice ?? null,
    total_crashes_window: records
      .filter((record) => record.kind === "crash" && record.dated)
      .reduce((sum, record) => sum + record.occurrences, 0),
    total_crashes_undated: records
      .filter((record) => record.kind === "crash" && !record.dated)
      .reduce((sum, record) => sum + record.occurrences, 0),
    total_monitor_failures: records
      .filter((record) => record.kind === "monitor")
      .reduce((sum, record) => sum + record.occurrences, 0),
    crashes: records,
    sources: coverage,
  };
}

/** Log files the crash list reads, in order. `sync-stderr.log` is a byte copy of `sync.log`. */
export const MONITOR_LOG_FILES = ["sync.log", "dashboard-stderr.log", "healthcheck.log", "sync-stderr.log"] as const;

export function resolveLogDir(env: Record<string, string | undefined> = process.env, home?: string): string {
  const configured = (env.VIBEZ_LOG_DIR || "").trim();
  if (configured) return configured;
  const base = home ?? env.HOME ?? "";
  return `${base}/Library/Logs/vibez-monitor`;
}
