#!/usr/bin/env python3
"""One-off history backfill for newly added vibez channels.

Why this exists: the continuous sync initializes a cursor at the LATEST
message for any newly allowed group (beeper_sync.sync_loop), so a channel
added today has no history for Chat/Stats/Contribute until messages accrue.
This script backfills bounded history through the same Beeper API and the
same parse/save path (idempotent INSERT ... ON CONFLICT DO NOTHING), without
touching sync_state cursors — the forward sync continues unaffected.

Usage (from the repo root, with the backend venv):
  backend/.venv/bin/python backend/scripts/backfill_rooms.py \
      --rooms "p(doom),AGI,AI VC,Agendas/Actions" --days 14

Safety: --max-pages caps total pages per room (20 msgs/page). Re-running is
safe (dedupe by message id).
"""

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vibez.config import Config  # noqa: E402
from vibez.beeper_sync import (  # noqa: E402
    api_get,
    get_whatsapp_groups,
    parse_beeper_message,
    save_messages,
)

PAGE_SIZE = 20  # Beeper API returns 20 items/page


def _ts(msg: dict) -> datetime | None:
    raw = msg.get("timestamp")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def backfill_room(config: Config, room: dict, cutoff: datetime, max_pages: int) -> tuple[int, int]:
    """Backfill one room's history back to cutoff. Returns (fetched, inserted)."""
    import urllib.parse

    encoded = urllib.parse.quote(room["id"], safe="")
    fetched = inserted = 0
    cursor = None  # start from the latest page

    for _ in range(max_pages):
        params = {"direction": "before"}
        if cursor:
            params["cursor"] = cursor
        data = api_get(config.beeper_api_url, f"/v1/chats/{encoded}/messages", config.beeper_api_token, params)
        items = data.get("items", [])
        if not items:
            break

        # Determine page order (newest-first expected); next cursor = oldest end.
        stamped = [(m, _ts(m)) for m in items]
        oldest = min(stamped, key=lambda p: p[1] or cutoff)
        newest = max(stamped, key=lambda p: p[1] or cutoff)
        cursor = oldest[0].get("sortKey")

        keep = [m for m, ts in stamped if ts and ts >= cutoff]
        fetched += len(keep)
        parsed = [p for raw in keep if (p := parse_beeper_message(raw, room["title"])) is not None]
        if parsed:
            got = save_messages(None, parsed)
            inserted += len(got)

        # Stop when the page's newest message is older than cutoff (fully past it)
        # or the API reports no more history.
        newest_ts = newest[1]
        if (newest_ts and newest_ts < cutoff) or not data.get("hasMore"):
            break

    return fetched, inserted


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rooms", required=True, help="comma-separated chat titles to backfill")
    ap.add_argument("--days", type=int, default=14, help="how far back to backfill (default 14)")
    ap.add_argument("--max-pages", type=int, default=200, help="page cap per room (20 msgs/page)")
    args = ap.parse_args()

    config = Config.from_env()
    if not config.beeper_api_token:
        print("No Beeper token available (check BEEPER_DB_PATH / account.db).", file=sys.stderr)
        return 1

    wanted = {name.strip().casefold(): name.strip() for name in args.rooms.split(",") if name.strip()}
    groups = get_whatsapp_groups(
        config.beeper_api_url,
        config.beeper_api_token,
        allowed_groups=set(wanted.values()),
    )
    if not groups:
        print(f"No matching chats found for: {args.rooms}", file=sys.stderr)
        return 1

    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    print(f"Backfilling {len(groups)} room(s), {args.days}d window (cutoff {cutoff.isoformat()})")
    for room in groups:
        fetched, inserted = backfill_room(config, room, cutoff, args.max_pages)
        print(f"  {room['title']}: fetched {fetched}, inserted {inserted} (new)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
