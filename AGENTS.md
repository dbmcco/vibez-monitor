# AGENTS.md — vibez-monitor

Repo-specific; inherits /projects/AGENTS.md -> personal/AGENTS.md (content default).

## Project Type

content

## What This Is

Personal rhythm/activity monitor. Lightweight; no TDD default applies.

## Notes

- This repo is driftdriver-managed (`.workgraph/` present). Runtime guidance
  for speedrift/workgraph lives in the `speedrift`/`rifts` skills and the
  driftdriver tooling — not duplicated here.
- Adding monitored channels (2026-10-08): append exact Beeper chat titles to
  `VIBEZ_ALLOWED_GROUPS` in `.env`, run `./launchd/reload.sh` (and confirm
  `com.vibez-monitor.sync` actually loaded — a reload once silently dropped
  it; `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.vibez-monitor.sync.plist`
  if missing), then backfill bounded history with
  `backend/.venv/bin/python backend/scripts/backfill_rooms.py --rooms "<titles>" --days 14`.
  The continuous sync only takes NEW messages for newly added rooms.
- Separation ruling (owner, 2026-10-08): vibez is the AGI-community lane;
  Cyrcle chats ("Menopause medical chat", "EDC / exposures info chat") stay
  OUT of VIBEZ_ALLOWED_GROUPS — Cyrcle runs its own lane via msgvault.
