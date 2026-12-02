"use client";

import { useCallback, useEffect, useState } from "react";

interface CrashRecord {
  id: string;
  kind: "crash" | "monitor";
  failure: string;
  cause: string | null;
  occurrences: number;
  occurrences_scanned: number;
  first_seen: string | null;
  last_seen: string | null;
  state: "open" | "fixed";
  source: string;
  dated: boolean;
  note: string | null;
}

interface CrashSource {
  name: string;
  path: string;
  present: boolean;
  scanned: boolean;
  bytes_scanned: number;
  bytes_total: number;
  modified_at: string | null;
  covers_from: string | null;
  covers_to: string | null;
  expected_write_seconds: number | null;
  stale: boolean;
  note: string | null;
}

interface CrashReport {
  generated_at: string;
  window_days: number;
  window_start: string;
  window_end: string;
  open_window_hours: number;
  log_dir: string | null;
  log_dir_available: boolean;
  notice: string | null;
  total_crashes_window: number;
  total_crashes_undated: number;
  total_monitor_failures: number;
  crashes: CrashRecord[];
  sources: CrashSource[];
}

const WINDOWS = [7, 30, 90, 365] as const;

function day(value: string | null): string {
  if (!value) return "—";
  return value.slice(0, 16);
}

function megabytes(bytes: number): string {
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(1)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${bytes} B`;
}

function ago(iso: string | null): string {
  if (!iso) return "unknown";
  const elapsed = Date.now() - Date.parse(iso);
  if (!Number.isFinite(elapsed) || elapsed < 0) return "unknown";
  const hours = Math.floor(elapsed / 3_600_000);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

function StateBadge({ state }: { state: "open" | "fixed" }) {
  const open = state === "open";
  return (
    <span
      className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${
        open
          ? "border-rose-700/60 bg-rose-950/40 text-rose-300"
          : "border-emerald-800/60 bg-emerald-950/30 text-emerald-300"
      }`}
    >
      {open ? "open" : "fixed"}
    </span>
  );
}

function CrashRow({ record }: { record: CrashRecord }) {
  return (
    <div className="rounded-lg border border-slate-800/70 bg-slate-950/50 px-3 py-2.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-100">{record.failure}</p>
          {record.cause ? (
            <p className="mt-0.5 break-words font-mono text-[11px] text-slate-400">{record.cause}</p>
          ) : (
            <p className="mt-0.5 text-[11px] text-slate-500">no exception text in the log for this signature</p>
          )}
        </div>
        <StateBadge state={record.state} />
      </div>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] text-slate-400 sm:grid-cols-4">
        <div>
          <dt className="text-[10px] uppercase tracking-wider text-slate-600">Times</dt>
          <dd className="tabular-nums text-slate-200">
            {record.occurrences.toLocaleString()}
            {record.dated ? null : <span className="text-slate-500"> whole log</span>}
            {record.occurrences_scanned !== record.occurrences ? (
              <span className="text-slate-500"> in window · {record.occurrences_scanned.toLocaleString()} scanned</span>
            ) : null}
          </dd>
        </div>
        <div>
          <dt className="text-[10px] uppercase tracking-wider text-slate-600">First seen</dt>
          <dd className="tabular-nums">{day(record.first_seen)}</dd>
        </div>
        <div>
          <dt className="text-[10px] uppercase tracking-wider text-slate-600">Last seen</dt>
          <dd className="tabular-nums">
            {day(record.last_seen)}
            {record.dated ? "" : " (log mtime, UTC)"}
          </dd>
        </div>
        <div>
          <dt className="text-[10px] uppercase tracking-wider text-slate-600">Evidence</dt>
          <dd className="font-mono text-[10px]">{record.source}</dd>
        </div>
      </dl>
      {record.note ? <p className="mt-1.5 text-[11px] text-slate-500">{record.note}</p> : null}
    </div>
  );
}

export default function CrashesPage() {
  const [days, setDays] = useState<number>(30);
  const [report, setReport] = useState<CrashReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (windowDays: number) => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`/api/crashes?days=${windowDays}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload = (await response.json()) as { report: CrashReport | null };
      setReport(payload.report);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "failed to load crashes");
      setReport(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(days);
  }, [days, load]);

  const crashes = (report?.crashes || []).filter((record) => record.kind === "crash");
  const monitorFailures = (report?.crashes || []).filter((record) => record.kind === "monitor");
  const scannedSources = (report?.sources || []).filter((source) => source.scanned);
  const staleSources = (report?.sources || []).filter((source) => source.stale);

  return (
    <div className="newspaper-section atlas-newspaper fade-up space-y-5">
      <header className="newspaper-section-header flex items-baseline justify-between gap-3">
        <div>
          <p className="newspaper-kicker">Monitor Health</p>
          <h1 className="vibe-title text-3xl text-slate-100 sm:text-4xl">Crashes</h1>
          <p className="vibe-subtitle mt-1 max-w-2xl text-sm">
            What took the monitor down, read off its own launchd logs — sync, dashboard and healthcheck.
            Every row is a signature found in a log file; nothing here is a placeholder.
          </p>
        </div>
        <div className="flex items-center gap-1">
          {WINDOWS.map((windowDays) => (
            <button
              key={windowDays}
              type="button"
              onClick={() => setDays(windowDays)}
              className={`rounded-full border px-2.5 py-1 text-[11px] transition ${
                days === windowDays
                  ? "border-cyan-400/60 bg-cyan-900/30 text-cyan-200"
                  : "border-slate-700/50 text-slate-500 hover:border-slate-500 hover:text-slate-300"
              }`}
            >
              {windowDays}d
            </button>
          ))}
        </div>
      </header>

      {report ? (
        <div className="rounded-lg border border-[#d6cdb8] bg-[#f7f0e2] px-3 py-2 text-xs text-[#5b4f3b]">
          Window {day(report.window_start)} → {day(report.window_end)} ·{" "}
          {report.total_crashes_window.toLocaleString()} crash
          {report.total_crashes_window === 1 ? "" : "es"} in window
          {report.total_crashes_undated > 0
            ? ` · ${report.total_crashes_undated.toLocaleString()} more in the timestamp-less dashboard log`
            : ""}
          {" · "}
          {report.total_monitor_failures.toLocaleString()} healthcheck
          failure{report.total_monitor_failures === 1 ? "" : "s"} · logs: {report.log_dir || "none"}
        </div>
      ) : null}

      {report?.notice ? (
        <div className="rounded-lg border border-amber-800/40 bg-amber-950/20 px-3 py-2 text-xs text-amber-200/90">
          {report.notice}
        </div>
      ) : null}

      {error ? (
        <div className="rounded-lg border border-rose-800/50 bg-rose-950/25 px-3 py-2 text-xs text-rose-200">
          Could not read the crash list: {error}
        </div>
      ) : null}

      {staleSources.length > 0 ? (
        <div className="rounded-lg border border-rose-800/50 bg-rose-950/25 px-3 py-2 text-xs text-rose-100">
          <p className="font-semibold uppercase tracking-wider">Log silence</p>
          {staleSources.map((source) => (
            <p key={source.name} className="mt-1">
              <span className="font-mono">{source.name}</span> has not been written since{" "}
              {day(source.modified_at)} ({ago(source.modified_at)}; expected at least every{" "}
              {Math.round((source.expected_write_seconds || 0) / 60)} min). Whatever writes it is not
              running, so a quiet row below is missing evidence, not recovery.
            </p>
          ))}
        </div>
      ) : null}

      {loading && !report ? <p className="text-xs text-slate-500">Reading monitor logs…</p> : null}

      {report ? (
        <>
          <section className="space-y-2">
            <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Crashes {crashes.length > 0 ? `(${crashes.length})` : ""}
            </h2>
            {crashes.length > 0 ? (
              <div className="space-y-2">
                {crashes.map((record) => (
                  <CrashRow key={record.id} record={record} />
                ))}
              </div>
            ) : (
              <div className="rounded-lg border border-slate-800/70 bg-slate-950/40 px-3 py-3 text-sm text-slate-300">
                <p>
                  <strong className="text-slate-100">Zero crashes</strong> in this window (
                  {day(report.window_start)} → {day(report.window_end)}).
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {scannedSources.length > 0
                    ? `Read from ${scannedSources.map((source) => `${source.name} (${megabytes(source.bytes_scanned)})`).join(", ")}.`
                    : "No monitor log was readable from this host, so the zero is unverified rather than good news."}
                </p>
              </div>
            )}
          </section>

          <section className="space-y-2">
            <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
              Monitor checks failing {monitorFailures.length > 0 ? `(${monitorFailures.length})` : ""}
            </h2>
            {monitorFailures.length > 0 ? (
              <div className="space-y-2">
                {monitorFailures.map((record) => (
                  <CrashRow key={record.id} record={record} />
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">No healthcheck failures in this window.</p>
            )}
          </section>

          <section className="space-y-1.5">
            <h2 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Log coverage</h2>
            <div className="space-y-1 rounded-lg border border-slate-800/70 bg-slate-950/40 px-3 py-2">
              {report.sources.length > 0 ? (
                report.sources.map((source) => (
                  <div key={source.name} className="flex flex-wrap items-baseline justify-between gap-2 text-[11px]">
                    <span className="font-mono text-slate-300">{source.name}</span>
                    <span className="text-slate-500">
                      {source.scanned
                        ? `${megabytes(source.bytes_scanned)} of ${megabytes(source.bytes_total)} scanned · ${day(source.covers_from)} → ${day(source.covers_to)}`
                        : source.note || "not scanned"}
                    </span>
                  </div>
                ))
              ) : (
                <p className="text-xs text-slate-500">No log files found.</p>
              )}
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
