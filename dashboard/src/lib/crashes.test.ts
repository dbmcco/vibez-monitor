import { describe, expect, test } from "vitest";

import { analyzeCrashLogs, type CrashLogFile } from "./crashes";

/**
 * Excerpts below are verbatim tails of the real logs on the Mac that runs the
 * launchd jobs (`~/Library/Logs/vibez-monitor`), trimmed to the lines the
 * parser needs. Do not "clean them up" — their exact shape is the input.
 */
const BEEPER_CRASH_BLOCK = `2026-11-06 16:00:28,884 vibez.sync ERROR Beeper source crashed; restarting in 10s
Traceback (most recent call last):
  File "/Users/braydon/projects/personal/vibez-monitor/backend/scripts/run_sync.py", line 152, in run_source_with_restart
    await source_coro_factory()
  File "/Users/braydon/projects/personal/vibez-monitor/backend/vibez/beeper_sync.py", line 342, in sync_loop
    init_db(db_path)
  File "/Users/braydon/projects/personal/vibez-monitor/backend/.venv/lib/python3.12/site-packages/psycopg_pool/pool.py", line 218, in getconn
    raise PoolTimeout(
psycopg_pool.PoolTimeout: couldn't get a connection after 30.00 sec
2026-11-06 16:00:58,951 vibez.sync ERROR Google Groups source crashed; restarting in 10s
Traceback (most recent call last):
  File "/Users/braydon/projects/personal/vibez-monitor/backend/scripts/run_sync.py", line 152, in run_source_with_restart
    await source_coro_factory()
urllib.error.URLError: <urlopen error [Errno 61] Connection refused>
`;

const BEEPER_CONNECTION_REFUSED_BLOCK = `2026-09-28 22:09:32,740 vibez.sync ERROR Beeper source crashed; restarting in 10s
Traceback (most recent call last):
  File "/Users/braydon/.local/share/uv/python/cpython-3.12.13-macos-aarch64-none/lib/python3.12/urllib/request.py", line 1347, in do_open
    raise URLError(err)
urllib.error.URLError: <urlopen error [Errno 61] Connection refused>

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "/Users/braydon/.local/share/uv/python/cpython-3.12.13-macos-aarch64-none/lib/python3.12/http/client.py", line 1057, in send
    raise ConnectionRefusedError(err)
ConnectionRefusedError: [Errno 61] Connection refused
`;

const HEALTHCHECK_FAILS = `2026-11-14 20:21:41 EST healthcheck: FAIL — daily-update did not run today (2026-11-14) and self-heal unavailable (running or already attempted)
2026-11-14 21:21:52 EST healthcheck: FAIL — sync.log stale (last write 4384s ago; threshold 3600s)
2026-11-14 21:51:57 EST healthcheck: FAIL — daily-update did not run today (2026-11-14) and self-heal unavailable (running or already attempted)
2026-11-14 23:52:19 EST healthcheck: FAIL — daily-update did not run today (2026-11-14) and self-heal unavailable (running or already attempted)
`;

const DASHBOARD_CRASH_BLOCK = `Detected newer dashboard sources; rebuilding before start.
node:internal/modules/cjs/loader:1386
  throw err;
  ^

Error: Cannot find module '/Users/braydon/projects/personal/vibez-monitor/dashboard/node_modules/next/dist/bin/next'
    at Module._resolveFilename (node:internal/modules/cjs/loader:1383:15)
  code: 'MODULE_NOT_FOUND',
  requireStack: []
}

Node.js v22.22.0
Detected newer dashboard sources; rebuilding before start.
node:internal/modules/cjs/loader:1386
  throw err;
  ^

Error: Cannot find module '/Users/braydon/projects/personal/vibez-monitor/dashboard/node_modules/next/dist/bin/next'
  code: 'MODULE_NOT_FOUND',
  requireStack: []
}

Node.js v22.22.0
`;

function file(name: string, text: string, overrides: Partial<CrashLogFile> = {}): CrashLogFile {
  const bytes = Buffer.byteLength(text, "utf8");
  return {
    name,
    path: `/Users/braydon/Library/Logs/vibez-monitor/${name}`,
    text,
    bytesScanned: bytes,
    bytesTotal: bytes,
    modifiedAt: "2026-11-06T21:00:00.000Z",
    ...overrides,
  };
}

const NOW = new Date("2026-12-01T20:00:00Z");

describe("analyzeCrashLogs", () => {
  test("counts each sync source crash and reads the root exception from the traceback", () => {
    const report = analyzeCrashLogs([file("sync.log", BEEPER_CRASH_BLOCK)], { now: NOW });

    const beeper = report.crashes.find((record) => record.id === "beeper-source-crash");
    const google = report.crashes.find((record) => record.id === "google-groups-source-crash");

    expect(beeper?.occurrences).toBe(1);
    expect(beeper?.first_seen).toBe("2026-11-06 16:00:28");
    expect(beeper?.last_seen).toBe("2026-11-06 16:00:28");
    expect(beeper?.cause).toBe("psycopg_pool.PoolTimeout: couldn't get a connection after 30.00 sec");
    expect(beeper?.state).toBe("fixed");
    expect(google?.cause).toBe("urllib.error.URLError: <urlopen error [Errno 61] Connection refused>");
    expect(report.total_crashes_window).toBe(2);
  });

  test("reports the last chained exception, not the first", () => {
    const report = analyzeCrashLogs([file("sync.log", BEEPER_CONNECTION_REFUSED_BLOCK)], { now: NOW });
    const beeper = report.crashes.find((record) => record.id === "beeper-source-crash");
    expect(beeper?.cause).toBe("ConnectionRefusedError: [Errno 61] Connection refused");
  });

  test("keeps an occurrence that is still happening inside the open window marked open", () => {
    const text = `2026-12-01 18:00:00,000 vibez.sync ERROR Beeper source crashed; restarting in 10s
Traceback (most recent call last):
urllib.error.URLError: <urlopen error [Errno 61] Connection refused>
`;
    const report = analyzeCrashLogs([file("sync.log", text, { modifiedAt: "2026-12-01T18:00:01.000Z" })], { now: NOW });
    expect(report.crashes[0]?.state).toBe("open");
    expect(report.total_crashes_window).toBe(1);
  });

  test("counts the whole file but only reports the window for dated crashes", () => {
    const text = `2026-08-01 10:00:00,000 vibez.sync ERROR Beeper source crashed; restarting in 10s
Traceback (most recent call last):
ConnectionRefusedError: [Errno 61] Connection refused
2026-11-30 10:00:00,000 vibez.sync ERROR Beeper source crashed; restarting in 10s
Traceback (most recent call last):
ConnectionRefusedError: [Errno 61] Connection refused
`;
    const report = analyzeCrashLogs([file("sync.log", text)], { now: NOW, windowDays: 30 });
    const beeper = report.crashes.find((record) => record.id === "beeper-source-crash");
    expect(beeper?.occurrences).toBe(1);
    expect(beeper?.occurrences_scanned).toBe(2);
    expect(beeper?.first_seen).toBe("2026-08-01 10:00:00");
    expect(beeper?.last_seen).toBe("2026-11-30 10:00:00");
  });

  test("counts dashboard process exits even though that log has no timestamps", () => {
    const report = analyzeCrashLogs(
      [file("dashboard-stderr.log", DASHBOARD_CRASH_BLOCK, { modifiedAt: "2026-10-30T15:57:00.000Z" })],
      { now: NOW },
    );
    const crash = report.crashes.find((record) => record.id === "dashboard-node-crash");
    expect(crash?.occurrences).toBe(2);
    expect(crash?.occurrences_scanned).toBe(2);
    expect(crash?.dated).toBe(false);
    expect(crash?.first_seen).toBeNull();
    expect(crash?.last_seen).toBe("2026-10-30 15:57");
    expect(crash?.state).toBe("fixed");
    expect(crash?.note).toContain("no timestamps");
  });

  test("groups healthcheck failures by message shape and keeps them out of the crash total", () => {
    const report = analyzeCrashLogs([file("healthcheck.log", HEALTHCHECK_FAILS)], { now: NOW });

    expect(report.total_crashes_window).toBe(0);
    expect(report.total_monitor_failures).toBe(4);
    const daily = report.crashes.find((record) => record.failure.includes("daily-update did not run today"));
    expect(daily?.kind).toBe("monitor");
    expect(daily?.occurrences).toBe(3);
    expect(daily?.first_seen).toBe("2026-11-14 20:21:41");
    expect(daily?.last_seen).toBe("2026-11-14 23:52:19");
  });

  test("says zero when the logs hold no crash", () => {
    const healthy = `2026-11-30 21:45:15,293 vibez.sync INFO Agentic Weather Report: 1 new messages
2026-12-01 19:03:15,512 vibez.sync INFO Off-topic: 1 new messages
`;
    const report = analyzeCrashLogs([file("sync.log", healthy)], { now: NOW });
    expect(report.crashes).toHaveLength(0);
    expect(report.total_crashes_window).toBe(0);
    expect(report.sources[0]?.scanned).toBe(true);
  });

  test("flags a silent healthcheck log: a quiet row is missing evidence, not recovery", () => {
    // The real 2026-11-14 → 2026-12-01 hang: the healthcheck never wrote again.
    const report = analyzeCrashLogs(
      [file("healthcheck.log", HEALTHCHECK_FAILS, { modifiedAt: "2026-11-15T04:52:19.000Z" })],
      { now: NOW },
    );
    const coverage = report.sources.find((source) => source.name === "healthcheck.log");
    expect(coverage?.expected_write_seconds).toBe(3600);
    expect(coverage?.stale).toBe(true);
  });

  test("a healthcheck log written minutes ago is not stale", () => {
    const report = analyzeCrashLogs(
      [file("healthcheck.log", HEALTHCHECK_FAILS, { modifiedAt: "2026-12-01T19:30:00.000Z" })],
      { now: NOW },
    );
    expect(report.sources.find((source) => source.name === "healthcheck.log")?.stale).toBe(false);
  });

  test("marks an unavailable log directory instead of pretending it read something", () => {    const report = analyzeCrashLogs([], {
      now: NOW,
      logDir: "/nowhere/vibez-monitor",
      logDirAvailable: false,
      notice: "No monitor log directory on this host",
    });
    expect(report.log_dir_available).toBe(false);
    expect(report.notice).toContain("No monitor log directory");
    expect(report.crashes).toHaveLength(0);
  });
});
