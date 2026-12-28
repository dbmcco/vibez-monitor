#!/usr/bin/env python3
"""Publish the daily vibez report card to the Workbench.

One SQL read of the local vibez Postgres, rendered in the desk's report
shapes, kept by desk publish in Folio (tenant reports) where the Workbench
lists it on the Reports card. No model, no free text: the counts are the
card. If the last 24 hours are empty or the read fails, nothing is
published and the run fails loudly - never an empty or stale card.

See docs/workbench-report/essence.md for the card this build answers.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import psycopg

REPO_ROOT = Path(__file__).resolve().parents[1]
DESK_BIN = os.environ.get("DESK_BIN", str(Path.home() / "bin" / "desk"))
FROM_AGENT = os.environ.get("DESK_AGENT", "avery")

DAY_QUERIES = {
    "messages_24h": (
        "SELECT count(*) FROM messages WHERE created_at > now() - interval '24 hours'"
    ),
    "messages_prev_24h": (
        "SELECT count(*) FROM messages "
        "WHERE created_at > now() - interval '48 hours' "
        "AND created_at <= now() - interval '24 hours'"
    ),
    "rooms_24h": (
        "SELECT count(DISTINCT room_name) FROM messages "
        "WHERE created_at > now() - interval '24 hours'"
    ),
    "senders_24h": (
        "SELECT count(DISTINCT sender_name) FROM messages "
        "WHERE created_at > now() - interval '24 hours'"
    ),
    "links_24h": (
        "SELECT count(*) FROM links WHERE first_seen > now() - interval '24 hours'"
    ),
    "messages_7d": (
        "SELECT count(*) FROM messages WHERE created_at > now() - interval '7 days'"
    ),
}


def read_day(dsn: str) -> dict:
    from dotenv import load_dotenv

    load_dotenv()

    figures: dict[str, int] = {}
    rooms: list[tuple[str, int]] = []
    senders: list[tuple[str, int]] = []

    with psycopg.connect(dsn) as conn:
        for key, query in DAY_QUERIES.items():
            row = conn.execute(query).fetchone()
            figures[key] = int(row[0]) if row else 0
        rooms = [
            (str(name), int(count))
            for name, count in conn.execute(
                "SELECT room_name, count(*) FROM messages "
                "WHERE created_at > now() - interval '24 hours' "
                "GROUP BY room_name ORDER BY count(*) DESC, room_name LIMIT 8"
            ).fetchall()
        ]
        senders = [
            (str(name), int(count))
            for name, count in conn.execute(
                "SELECT sender_name, count(*) FROM messages "
                "WHERE created_at > now() - interval '24 hours' "
                "GROUP BY sender_name ORDER BY count(*) DESC, sender_name LIMIT 8"
            ).fetchall()
        ]
    return {"figures": figures, "rooms": rooms, "senders": senders}


def _fmt(count: int) -> str:
    return f"{count:,}"


def _delta_line(current: int, previous: int) -> str:
    if previous <= 0:
        return ""
    change = (current - previous) / previous * 100.0
    if abs(change) < 1.0:
        return " (flat vs the day before)"
    arrow = "up" if change > 0 else "down"
    return f" ({arrow} {abs(change):.0f}% vs the day before)"


def render(day: dict, when: datetime) -> str:
    figures = day["figures"]
    lines: list[str] = [
        f"- **{_fmt(figures['messages_24h'])}** messages in the last 24 hours"
        f"{_delta_line(figures['messages_24h'], figures['messages_prev_24h'])}",
        f"- **{_fmt(figures['rooms_24h'])}** rooms active",
        f"- **{_fmt(figures['senders_24h'])}** voices",
        f"- **{_fmt(figures['links_24h'])}** links shared",
        f"- **{_fmt(figures['messages_7d'])}** messages in the last 7 days",
        "",
        "## Fastest rooms - 24 hours",
    ]
    lines.extend(f"- {name} — {count}" for name, count in day["rooms"])
    lines.append("")
    lines.append("## Most-active voices - 24 hours")
    lines.extend(f"- {name} — {count}" for name, count in day["senders"])
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    dsn = os.environ.get(
        "VIBEZ_PGVECTOR_URL", "postgresql://braydon@localhost:5432/vibez_monitor"
    )
    when = datetime.now(timezone.utc).astimezone(
        __import__("zoneinfo").ZoneInfo("America/New_York")
    )

    try:
        day = read_day(dsn)
    except Exception as error:  # noqa: BLE001 - a failed read must never publish
        print(f"report read failed: {error}", file=sys.stderr)
        return 1

    if day["figures"]["messages_24h"] <= 0:
        print(
            "no messages in the last 24 hours; publishing nothing",
            file=sys.stderr,
        )
        return 1

    title = f"The vibez daily, {when.strftime('%-d %B')}"
    with tempfile.NamedTemporaryFile(
        "w", suffix=".md", delete=False
    ) as handle:
        handle.write(render(day, when))
        path = handle.name

    try:
        result = subprocess.run(
            [DESK_BIN, "publish", path, "--title", title, "--action", "read"],
            env={**os.environ, "DESK_AGENT": FROM_AGENT},
            capture_output=True,
            text=True,
            check=True,
        )
        print(result.stdout.strip())
    except FileNotFoundError:
        print(f"desk publish not found at {DESK_BIN}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        print(
            f"desk publish failed ({error.returncode}): "
            f"{(error.stdout or '').strip()} {(error.stderr or '').strip()}",
            file=sys.stderr,
        )
        return 1
    finally:
        Path(path).unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
