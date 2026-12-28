#!/usr/bin/env bash
# vibez-monitor healthcheck: alerts if the sync daemon or the daily Workbench report
# has gone stale. Runs every 30 min via launchd (com.vibez-monitor.healthcheck).
# Pure bash + macOS built-ins — no external dependencies.
#
# In July 2026 both the sync daemon and the nightly 4:30 run failed silently for
# ~2 days with no alert. This script exists to catch that class of outage fast.
#
# In Aug 2026 the nightly run skipped again after a reboot: launchd loaded the
# agent but never armed the 4:30 calendar interval, so the run silently missed
# and the healthcheck only logged FAIL all day. This script now self-heals:
# when it detects a missed report it says so loudly (no auto-kickstart)
# (the report job has no auto-kickstart: a miss is reported, not retried).
#
# Checks:
#   A)  sync.log freshness     — must have been written within SYNC_STALE_SECONDS.
#   A2) sync not crash-looping — recent tail must be free of 401/traceback lines.
#   B)  report ran today       — only enforced after REPORT_BUFFER_HOUR (ET), to
#                               avoid false alerts before the 4:30 job's window.
#                               The report job runs at 05:10 ET.
# On any failure: macOS notification + line in healthcheck.log + exit 1.
set -uo pipefail

SYNC_LOG="/Users/braydon/Library/Logs/vibez-monitor/sync.log"
REPORT_LOG="/Users/braydon/Library/Logs/vibez-monitor/workbench-report-stdout.log"
HC_LOG="/Users/braydon/Library/Logs/vibez-monitor/healthcheck.log"
SYNC_STALE_SECONDS=3600   # 60 min — the sync daemon writes every few minutes
REPORT_BUFFER_HOUR=7      # don't expect the 05:10 report until after 7 AM ET

mkdir -p "$(dirname "$HC_LOG")"

now_s="$(date +%s)"
stamp="$(date '+%Y-%m-%d %H:%M:%S %Z')"
et_today="$(TZ=America/New_York date +%Y-%m-%d)"
# Desktop notification with a hard cap.
#
# 2026-11-14 23:52:19 → 2026-12-01: an unattended `osascript -e display
# notification` never returned. Because this script waited on it, the run never
# exited, launchd kept the job in `running`, and the healthcheck did not check
# anything for 17 days — the watcher was down and nothing said so. A
# notification is best effort: fire it, cap it at NOTIFY_TIMEOUT_SECONDS, and
# carry on.
NOTIFY_TIMEOUT_SECONDS=5
notify() {
  local msg="$1"
  msg="${msg//\"/\'}"
  command -v osascript >/dev/null 2>&1 || return 0
  osascript -e "display notification \"$msg\" with title \"vibez-monitor healthcheck\"" >/dev/null 2>&1 &
  local child=$!
  local waited=0
  while kill -0 "$child" 2>/dev/null && (( waited < NOTIFY_TIMEOUT_SECONDS )); do
    sleep 1
    waited=$(( waited + 1 ))
  done
  kill -9 "$child" 2>/dev/null || true
  wait "$child" 2>/dev/null || true
  return 0
}

fail() {
  # Record the failure, notify the desktop user, and exit non-zero so launchd
  # also registers a failure (last exit code) on the healthcheck job itself.
  local msg="$1"
  echo "$stamp healthcheck: FAIL — $msg" >> "$HC_LOG"
  notify "$msg"
  echo "healthcheck FAIL: $msg" >&2
  exit 1
}

# --- CHECK A: sync daemon freshness --------------------------------------
[[ -f "$SYNC_LOG" ]] || fail "sync.log missing at $SYNC_LOG"
sync_mtime="$(stat -f %m "$SYNC_LOG" 2>/dev/null || echo 0)"
sync_age=$(( now_s - sync_mtime ))
(( sync_age <= SYNC_STALE_SECONDS )) \
  || fail "sync.log stale (last write ${sync_age}s ago; threshold ${SYNC_STALE_SECONDS}s)"
sync_human="$(stat -f '%Sm' -t '%Y-%m-%d %H:%M:%S' "$SYNC_LOG")"

# --- CHECK A2: sync not crash-looping ------------------------------------
# A fresh mtime isn't enough — during the Jul 2026 outage the daemon was
# crash-looping and writing 401/Traceback lines constantly, so the log stayed
# "fresh" while sync was actually dead. Scan the recent tail for the error
# signatures of an actively-failing sync.
sync_tail_errors="$(tail -30 "$SYNC_LOG" 2>/dev/null | grep -ciE 'HTTP Error 401|HTTPError|Unauthorized|token is INACTIVE|Traceback \(most recent')"
if (( sync_tail_errors > 0 )); then
  fail "sync.log shows ${sync_tail_errors} recent error line(s) (401/traceback) — sync likely crash-looping"
fi

# --- CHECK B: workbench report published today (after the 7 AM ET buffer) -
# The Railway nightly went with the site (retired 28 Dec 2026); what must
# arrive daily now is the Workbench report card (05:10 ET). A successful
# publish writes a "Kept in Folio" line to the stdout log; a failed or empty
# run writes nothing and exits non-zero, so mtime-today means it landed.
et_hour_10=$(( 10#$(TZ=America/New_York date +%H) ))
report_status="n/a"
et_today_report="$(TZ=America/New_York date +%F)"
if (( et_hour_10 >= REPORT_BUFFER_HOUR )); then
  [[ -f "$REPORT_LOG" ]] || fail "workbench-report-stdout.log missing at $REPORT_LOG"
  report_day="$(stat -f '%Sm' -t '%Y-%m-%d' "$REPORT_LOG")"
  if [[ "$report_day" == "$et_today_report" ]]; then
    report_status="ran"
  else
    fail "workbench report did not publish today ($et_today_report; log last written $report_day)"
  fi
fi

# --- all checks passed ---------------------------------------------------
echo "$stamp healthcheck: OK — sync=$sync_human; report=$report_status" >> "$HC_LOG"
echo "healthcheck OK — sync=$sync_human; report=$report_status"
exit 0
