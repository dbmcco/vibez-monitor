"""Restart policy for the long-running sync sources.

`run_sync.py` wraps each source (Beeper, Google Groups) in a restart loop. That
loop used a fixed 10-second delay, so when a source could not even reach its
dependency — Beeper Desktop's local API unreachable, Postgres refusing
connections — it crash-restarted forever at roughly one traceback every 20
seconds. On 2026-09-29 that produced 3,882 crash tracebacks in one day
(`vibez.sync ERROR Beeper source crashed`), which buried every other line in
`sync.log` and left the healthcheck unable to tell a crash loop from real work.

Policy here, dependency-free so it can be tested on its own:

- delay after the nth consecutive crash: 10s, 20s, 40s … capped at 300s;
- a source that stayed up for `HEALTHY_RUN_SECONDS` before dying counts as a
  fresh crash: the delay starts over and the full traceback is logged again;
- while the same failure repeats, one line per restart instead of a traceback,
  so a long outage cannot flood the log.
"""

from __future__ import annotations

START_SECONDS = 10.0
MAX_SECONDS = 300.0
HEALTHY_RUN_SECONDS = 300.0


def restart_delay(streak: int) -> float:
    """Delay before restart after the `streak`-th consecutive crash (1 = first)."""
    exponent = max(streak - 1, 0)
    return min(START_SECONDS * (2 ** exponent), MAX_SECONDS)


def is_fresh_crash(uptime_seconds: float | None) -> bool:
    """True when the source ran long enough that this looks like a new failure."""
    return uptime_seconds is not None and uptime_seconds >= HEALTHY_RUN_SECONDS


def should_log_traceback(streak: int, uptime_seconds: float | None) -> bool:
    """Full traceback on the first crash of a streak, and on any fresh crash."""
    return streak <= 1 or is_fresh_crash(uptime_seconds)
