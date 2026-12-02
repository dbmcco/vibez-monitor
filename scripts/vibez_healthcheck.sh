#!/usr/bin/env bash
# vibez-monitor healthcheck: alerts if the sync daemon or the nightly Atlas run
# has gone stale. Runs every 30 min via launchd (com.vibez-monitor.healthcheck).
# Pure bash + macOS built-ins — no external dependencies.
#
# In July 2026 both the sync daemon and the nightly 4:30 run failed silently for
# ~2 days with no alert. This script exists to catch that class of outage fast.
#
# In Aug 2026 the nightly run skipped again after a reboot: launchd loaded the
# agent but never armed the 4:30 calendar interval, so the run silently missed
# and the healthcheck only logged FAIL all day. This script now self-heals:
# when it detects a missed nightly it kickstarts the daily-update job itself
# (once per day, guarded so a broken nightly can't loop kickstarts).
#
# Checks:
#   A)  sync.log freshness     — must have been written within SYNC_STALE_SECONDS.
#   A2) sync not crash-looping — recent tail must be free of 401/traceback lines.
#   B)  nightly ran today      — only enforced after NIGHTLY_BUFFER_HOUR (ET), to
#                               avoid false alerts before the 4:30 job's window.
#                               If missed, auto-kickstart the daily-update job.
# On any failure: macOS notification + line in healthcheck.log + exit 1.
set -uo pipefail

SYNC_LOG="/Users/braydon/Library/Logs/vibez-monitor/sync.log"
DAILY_LOG="/Users/braydon/Library/Logs/vibez-monitor/daily-update-stdout.log"
HC_LOG="/Users/braydon/Library/Logs/vibez-monitor/healthcheck.log"
SYNC_STALE_SECONDS=3600   # 60 min — the sync daemon writes every few minutes
NIGHTLY_BUFFER_HOUR=6     # don't expect the 4:30 nightly until after 6 AM ET
DAILY_LABEL="com.vibez-monitor.daily-update"

mkdir -p "$(dirname "$HC_LOG")"

now_s="$(date +%s)"
stamp="$(date '+%Y-%m-%d %H:%M:%S %Z')"
et_today="$(TZ=America/New_York date +%Y-%m-%d)"
# One-shot-per-day remediation marker so a broken nightly can't loop kickstarts.
REMEDIATED_MARKER="/tmp/vibez-daily-remediated-$et_today"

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

# --- CHECK B: nightly ran today (only after the 6 AM ET buffer) -----------
# `date +%H` is zero-padded; force base-10 so hours 08/09 aren't read as octal.
et_hour="$(TZ=America/New_York date +%H)"
nightly_status="n/a"
if (( 10#$et_hour >= NIGHTLY_BUFFER_HOUR )); then
  [[ -f "$DAILY_LOG" ]] || fail "daily-update-stdout.log missing at $DAILY_LOG"
  # A "Starting" line whose timestamp contains today's ET date => it ran today.
  if grep "Starting daily Vibez update" "$DAILY_LOG" 2>/dev/null | grep -q "$et_today"; then
    nightly_status="ran"
  else
    # Self-heal: the 4:30 calendar trigger is flaky after reboots (Aug 2026
    # outage — launchd loaded the agent post-reboot but never armed the
    # calendar interval, so the run silently skipped). If we detect a missed
    # nightly, the job isn't already running, and we haven't already
    # kickstarted it today, trigger it now instead of just alerting.
    daily_running=0
    launchctl print "gui/$(id -u)/$DAILY_LABEL" 2>/dev/null | grep -q 'state = running' && daily_running=1
    if [[ ! -f "$REMEDIATED_MARKER" ]] && (( daily_running == 0 )); then
      launchctl kickstart -k "gui/$(id -u)/$DAILY_LABEL" 2>/dev/null || true
      touch "$REMEDIATED_MARKER"
      echo "$stamp healthcheck: REMEDIATED — nightly missed; kickstarted $DAILY_LABEL" >> "$HC_LOG"
      notify 'nightly run missed — auto-kickstarted daily-update'
      echo "healthcheck REMEDIATED: nightly missed; kickstarted $DAILY_LABEL"
      # Don't fail — we took corrective action. The next healthcheck cycle
      # confirms the run landed (a fresh 'Starting' line appears in the log).
      exit 0
    fi
    fail "daily-update did not run today ($et_today) and self-heal unavailable (running or already attempted)"
  fi
fi

# --- all checks passed ---------------------------------------------------
echo "$stamp healthcheck: OK — sync=$sync_human; nightly=$nightly_status" >> "$HC_LOG"
echo "healthcheck OK — sync=$sync_human; nightly=$nightly_status"
exit 0
