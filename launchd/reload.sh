#!/usr/bin/env bash
# Idempotently reload the installed vibez-monitor launchd jobs it can reach.
#
# WHY THIS EXISTS:
# The daily briefing stalled in July 2026 because a plist reload only loaded
# 2 of the jobs (sync + push-railway) and silently dropped `synthesis`, which
# generates the briefing. Running a single script after a reboot or after
# editing any vibez plist guarantees the full recurring set is loaded, so no
# job gets dropped by a partial manual reload.
#
# Run any time: after reboot, after editing a plist, or to verify health.
#   ./launchd/reload.sh
#
# Scope = the gui-domain jobs installed under ~/Library/LaunchAgents.
# The root-domain estate (sync, synthesis, dashboard, healthcheck, wisdom)
# was moved to the system domain on 3 Dec 2026; bootstrapping there needs
# sudo, so this script does not touch it. Since 28 Dec 2026 the only
# gui-domain vibez job is the workbench report card; the two Railway push
# jobs (push-railway, daily-update) were removed with the public site.
set -uo pipefail

LA="$HOME/Library/LaunchAgents"
JOBS=(
  com.vibez-monitor.workbench-report
)

UID_NUM="$(id -u)"
DOMAIN="gui/${UID_NUM}"
echo "Reloading vibez-monitor gui-domain launchd jobs (bootout/bootstrap into $DOMAIN)..."
fail=0
for j in "${JOBS[@]}"; do
  plist="$LA/$j.plist"
  if [[ ! -f "$plist" ]]; then
    echo "  SKIP  $j (no plist installed at $plist)"
    continue
  fi
  # Use the modern bootout/bootstrap API. The legacy unload/load pair can leave
  # StartCalendarInterval timers registered-but-unarmed (the job lists as
  # loaded but its run count stays 0 forever), which silently killed a
  # scheduled run in Jul 2026.
  launchctl bootout "$DOMAIN/$j" 2>/dev/null || true
  if err="$(launchctl bootstrap "$DOMAIN" "$plist" 2>&1)"; then
    echo "  OK    $j"
  else
    echo "  FAIL  $j (launchctl bootstrap returned non-zero)"
    echo "        $err"
    fail=1
  fi
done
exit "$fail"
