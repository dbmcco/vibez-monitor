# launchd Templates

These plist files are templates for macOS `launchd`. Render the placeholders (`__VIBEZ_ROOT__`, `__LOG_DIR__`, `__PYTHON_BIN__`) to real absolute paths before loading; `reload.sh` shows the canonical load sequence for the installed set.

## The installed set

- `com.vibez-monitor.sync` — the continuous local ingest (Beeper + Google Groups into the local Postgres).
- `com.vibez-monitor.synthesis` — the daily briefing legs.
- `com.vibez-monitor.dashboard` — the local dashboard on :3100.
- `com.vibez-monitor.healthcheck` — the watcher: sync freshness, sync crash-loop signatures, and the daily report check.
- `com.vibez-monitor.workbench-report` — the daily report card, 05:10 ET: reads the local vibez Postgres and publishes the day's card to the Workbench (Folio, tenant reports). A successful publish writes a "Kept in Folio" line to `workbench-report-stdout.log`; the healthcheck checks for it after 7 AM ET.

`classify-missing` and `enrich-link-authors` templates exist but are not part of the canonical load set.

## Retired 28 December 2026

The Railway push jobs — `push-railway` (15-minute cloud freshness) and `daily-update` (the 04:30 nightly push + remote Atlas publish) — were removed with the public site. Nothing pushes to Railway anymore; local classification and embedding jobs run against the local Postgres only.
