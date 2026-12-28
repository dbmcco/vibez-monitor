# vibez-monitor

## North Star

Every morning, one short executive view of the high-velocity communities that matter - what changed, why it matters, and the one or two moves worth making - read from his own Beeper history, so attention goes where it compounds instead of into scrolling. And the monitor is honest about itself: when the watcher is silent or crashing, the dashboard says so before a quiet day is mistaken for a quiet community.

AGI community briefing app for high-volume group chats.

It ingests Beeper Desktop messages, classifies relevance + contribution opportunities, generates a daily briefing, and serves an interactive dashboard with chat, briefing, contribution, and stats workflows.

Built for personal intelligence workflows, but structured so anyone can run it with their own profile, groups, and priorities.

## Live Screenshots (February 26, 2026)

| Chat Agent | Executive Briefing |
| --- | --- |
| ![Chat Agent](docs/screenshots/chat-agent.png) | ![Executive Briefing](docs/screenshots/daily-briefing.png) |

| Contribution Priorities | Stats + Trends |
| --- | --- |
| ![Contribution Priorities](docs/screenshots/contribution-priorities.png) | ![Stats and Trends](docs/screenshots/network-stats.png) |

| People Relationship Network | Settings |
| --- | --- |
| ![People Relationship Network](docs/screenshots/network-graph.png) | ![Settings](docs/screenshots/settings.png) |

## Why It Exists

- High-velocity communities produce too much signal for manual tracking.
- Important follow-ups get buried without explicit prioritization.
- Relationship context (who is central, who connects clusters, who to follow up with) is difficult to keep in working memory.
- Daily briefing quality improves when synthesis uses both lexical and semantic retrieval.

## Human Rationale (Why This Helps)

- Without a system like this, people either skim endlessly or disengage and miss high-value moments.
- The goal is not to read less for its own sake; it is to spend attention where it creates the most leverage.
- In practice, daily use shifts from reactive scrolling to intentional action.
- You get a short executive view of what changed and why it matters.
- You get concrete contribution moves instead of vague “stay engaged” pressure.
- You can ask focused chat questions and get grounded answers from your own history.
- You can see who is central in the network and where relationship effort is likely to compound.
- Over time, this creates continuity: fewer dropped threads, better follow-through, and clearer signal on what to do next.

## What It Does

- Ingests decrypted message metadata/content from Beeper Desktop API (`http://localhost:23373`)
- Stores normalized messages and classifications in local SQLite (`vibez.db`)
- Optionally mirrors message embeddings to Postgres + pgvector for hybrid semantic retrieval
- Flags hot alerts and contribution opportunities
- Produces structured daily briefings with:
  - daily memo
  - conversation arcs
  - contribution actions + draft messages
  - trend shifts and references
- Exposes a dashboard at `http://localhost:3100` with:
  - `Chat` agent over your message corpus
  - `Briefing` executive pulse + evidence
  - `Contribute` prioritization model
  - `Stats` trends, coverage, network views, and semantic arc clustering/drift checks
  - `Groups` monitor focused on Google Groups ingestion health with per-group drilldown
  - `Crashes` list read off the monitor's own launchd logs: what crashed, how many times,
    first and last seen, open or fixed (see [Crashes page](#crashes-page))
  - semantic boosts for Chat retrieval, Radar arc evidence, and Contribute opportunity density when pgvector is enabled

## Feature Highlights

- Chat agent over your local message corpus with source-grounded answers.
- Executive briefing with snapshot, daily memo, evidence, and radar arcs.
- Contribution opportunity model balancing urgency, need, leverage, aging risk, and blockers.
- Stats and trends with lifecycle analysis, co-occurrence, drilldowns, and people network graphing.
- Groups page for independent monitoring of Google Groups streams.
- Interactive people network with zoom/pan, filtering, and method transparency for relationship inference.
- Optional pgvector hybrid retrieval for semantic arcs, drift checks, and stronger evidence recall.

## Architecture At A Glance

1. `run_sync.py` (continuous) or `run_sync_once.py` (scheduled) ingests source data and normalizes messages into SQLite.
2. Classification enriches messages with relevance, topics, needs, and contribution signals.
3. Optional pgvector indexing mirrors embeddings for semantic retrieval and clustering.
4. Local analysis jobs refresh links, wisdom, and daily briefing artifacts in SQLite.
5. Next.js API routes read SQLite/pgvector-backed analytics and expose dashboard endpoints.
6. Dashboard UI provides Chat, Briefing, Contribute, Stats, and Settings workflows.

## Data and Privacy Model

- Everything runs locally by default.
- Beeper API access is local desktop-only and reflects what your current client can decrypt/render.
- `.env`, `vibez.db`, generated logs, and local artifacts should stay out of git.
- This repo is source-public friendly; runtime data remains user-private.

## Shared/Public Hosting Mode

If you want to host this for a group without personal "how you should contribute" guidance:

1. Start with a fresh database (do not upload your local `vibez.db`).
2. Set public-mode env vars in the hosted environment:

```bash
VIBEZ_PUBLIC_MODE=true
NEXT_PUBLIC_VIBEZ_PUBLIC_MODE=true
VIBEZ_CONTRIBUTION_INTEL_ENABLED=false
VIBEZ_PUBLIC_EXCLUDED_GROUPS=goodsense grocers
VIBEZ_SUBJECT_NAME=Community
VIBEZ_SELF_ALIASES=
```

What this changes:

- Hides the `Contribute` workflow from navigation and disables `/api/contributions`.
- Removes contribution sections from Briefing API responses.
- Disables contribution-intel persistence in backend classification/synthesis.
- Keeps Chat, Briefing, Stats, and Groups focused on shared signal instead of personal action prompts.

## Access Code Gate

To require an access code before anyone can see app pages or APIs:

```bash
VIBEZ_ACCESS_CODE=your-shared-code
VIBEZ_ACCESS_COOKIE_NAME=vibez_access_token
VIBEZ_ACCESS_COOKIE_TTL_SECONDS=1209600
VIBEZ_ACCESS_COOKIE_SECURE=true
```

Behavior:

- If `VIBEZ_ACCESS_CODE` is empty, gate is disabled.
- If set, users are redirected to `/access` until they enter the code.
- Unauthorized API requests return `401` (except `/api/access` and `/api/health`).

## Repo Layout

- `backend/`: ingestion, classification, synthesis, profile logic, tests
- `dashboard/`: Next.js UI and API routes
- `launchd/`: macOS launch agent templates
- `docs/screenshots/`: README screenshot assets

## Quick Start

1. Create env file:

```bash
cp .env.example .env
```

2. Backend setup:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cd ..
```

3. Dashboard setup:

```bash
cd dashboard
npm install
cd ..
```

4. Run sync + local analysis manually:

```bash
backend/.venv/bin/python backend/scripts/run_sync.py
backend/.venv/bin/python backend/scripts/run_sync_once.py
backend/.venv/bin/python backend/scripts/refresh_message_links.py --db vibez.db
backend/.venv/bin/python backend/scripts/run_wisdom.py vibez.db
backend/.venv/bin/python backend/scripts/run_synthesis.py
```

5. Run dashboard:

```bash
cd dashboard
npm run dev
```

Then open `http://localhost:3100`.

## Optional: pgvector Hybrid Retrieval

Enable this when you want semantic retrieval for chat questions and briefing-arc evidence.

1. Set these in `.env`:

```bash
VIBEZ_PGVECTOR_URL=postgresql://user:pass@localhost:5432/vibez
VIBEZ_PGVECTOR_TABLE=vibez_message_embeddings
VIBEZ_PGVECTOR_LINK_TABLE=vibez_link_embeddings
VIBEZ_PGVECTOR_DIM=256
VIBEZ_PGVECTOR_INDEX_ON_SYNC=true
```

2. Backfill existing SQLite history into pgvector:

```bash
backend/.venv/bin/python backend/scripts/pgvector_index.py --lookback-days 180
```

3. Keep embeddings current:

- `backend/scripts/run_sync.py` now auto-indexes newly synced/classified rows when `VIBEZ_PGVECTOR_URL` is set.
- Link vectors are mirrored from the same local SQLite `links` table, so message search and link search stay in the same embedding space.

Where pgvector materially improves output:

- Chat: better recall for concept-similar questions when exact keywords differ.
- Briefing: stronger arc detection, semantic evidence clustering, and drift risk checks.
- Contribute: improved opportunity density around semantically related contribution patterns.
- Stats: semantic coverage/orphan monitoring and arc trend diagnostics.

## Railway Deployment (Dashboard + Volume)

Supported topology: a **single `dashboard` service** backed by a **Railway Volume** for SQLite.

SQLite is a single-file database. It cannot be shared across multiple Railway containers, and this app now treats Railway as a serving replica only. All background sync and analysis run locally, then `scripts/local_sync_to_railway.sh` pushes the resulting raw and derived state into the Railway-hosted dashboard. See [Local -> Railway Sync](#local---railway-sync-beeper--google-groups) below.

What runs on Railway:

- `dashboard` web service — serves the Next.js UI + API routes.
- A Railway Volume mounted at `/data` — stores `vibez.db`.
- (Optional) Railway Postgres for pgvector embeddings.
- No background inference loops.

What runs locally:

- `run_sync.py` / `run_sync_once.py` — ingests from Beeper Desktop and/or Google Groups.
- `refresh_message_links.py` / `enrich_link_authors.py` — maintains local link metadata.
- `run_wisdom.py` — extracts and updates local wisdom tables.
- `run_synthesis.py` — generates local briefing artifacts.
- `local_sync_to_railway.sh` — pushes local data to Railway.

Key env vars for the Railway dashboard service:

```bash
VIBEZ_DB_PATH=/data/vibez.db
VIBEZ_PUSH_API_KEY=your-ingest-key
# Optional pgvector:
VIBEZ_PGVECTOR_URL=$DATABASE_URL
VIBEZ_PGVECTOR_LINK_TABLE=vibez_link_embeddings
VIBEZ_PGVECTOR_INDEX_ON_SYNC=true
```

Dashboard build/start commands:

- Build: `cd dashboard && npm ci && npm run build`
- Start: `cd dashboard && npm run start`

Deploy helper:

```bash
bash ./scripts/deploy.sh --check-only
bash ./scripts/deploy.sh --method auto
```

Useful options:

- `--method railway` to require `railway up`.
- `--method git` to force `git push` deployment.
- `--services dashboard` (default) to target the dashboard service.
- `--app-url https://your-domain` to run post-deploy health check.

## Optional: Google Groups Ingestion

Use this when you want a Google Group (for example `made-of-meat`) to feed the same Chat/Briefing/Stats pipeline.

1. In Google Groups, set delivery to send posts to your email address.
2. Create an app password for that mailbox account (if using Gmail/Workspace with 2FA).
3. Set env vars:

```bash
GOOGLE_GROUPS_IMAP_HOST=imap.gmail.com
GOOGLE_GROUPS_IMAP_PORT=993
GOOGLE_GROUPS_IMAP_USER=you@example.com
GOOGLE_GROUPS_IMAP_PASSWORD=your-app-password
GOOGLE_GROUPS_IMAP_MAILBOX=INBOX
GOOGLE_GROUPS_LIST_IDS=made-of-meat
GOOGLE_GROUPS_POLL_INTERVAL=60
GOOGLE_GROUPS_BOOTSTRAP_DAYS=14
GOOGLE_GROUPS_BOOTSTRAP_MAX_UIDS=2000
```

Notes:

- `GOOGLE_GROUPS_LIST_IDS` accepts comma-separated values and supports either group slug (`made-of-meat`) or full Google Groups address/list-id form.
- `run_sync.py` now supports multi-source ingestion; it can run Beeper + Google Groups together.
- On first run, the sync bootstraps recent posts from the last `GOOGLE_GROUPS_BOOTSTRAP_DAYS` days (capped by `GOOGLE_GROUPS_BOOTSTRAP_MAX_UIDS`) and then continues incrementally by UID cursor.

## Local -> Railway Sync (Beeper + Google Groups)

Use this when Railway is your shared/public app, but Beeper API access is local-only on your machine.

Required local `.env`:

```bash
VIBEZ_REMOTE_URL=https://dashboard-production-8686.up.railway.app
VIBEZ_ACCESS_CODE=your-access-code
VIBEZ_CAPTURE_API_KEY=your-capture-key
VIBEZ_PUSH_API_KEY=your-ingest-key
VIBEZ_CAPTURE_SPOOL_DIR=.vibez-spool/beeper
VIBEZ_ALLOWED_GROUPS=Show and Tell,The vibez (code code code),Off-topic,Agentic Weather Report,Intros <—- start here,Personal Agents 🦞🦀🛫😱,futures and scenarios AGI,Security,#ai-oss,Marketing and Content AGI,Personal workflows,Applied Business AGI,Presentation AGI,decentralized agi,audio intelligence,made-of-meat
```

Required Railway env (dashboard service):

```bash
VIBEZ_CAPTURE_API_KEY=your-capture-key
VIBEZ_PUSH_API_KEY=your-ingest-key
VIBEZ_ALLOWED_GROUPS=Show and Tell,The vibez (code code code),Off-topic,Agentic Weather Report,Intros <—- start here,Personal Agents 🦞🦀🛫😱,futures and scenarios AGI,Security,#ai-oss,Marketing and Content AGI,Personal workflows,Applied Business AGI,Presentation AGI,decentralized agi,audio intelligence,made-of-meat
VIBEZ_PGVECTOR_URL=$DATABASE_URL
VIBEZ_PGVECTOR_LINK_TABLE=vibez_link_embeddings
```

Optional local env for mirroring embeddings into Railway pgvector:

```bash
VIBEZ_REMOTE_PGVECTOR_URL=postgresql://user:pass@railway-host:5432/railway
VIBEZ_REMOTE_PGVECTOR_TABLE=vibez_message_embeddings
VIBEZ_REMOTE_PGVECTOR_LINK_TABLE=vibez_link_embeddings
VIBEZ_REMOTE_PGVECTOR_DIM=256
```

Run a normal push (new data, last 2 days):

```bash
./scripts/local_sync_to_railway.sh
```

Run a one-time historical backfill (about 1 year) then push:

```bash
./scripts/local_sync_to_railway.sh --backfill-year
```

Run a lightweight push-only sync when your local daemon is already ingesting:

```bash
./scripts/local_sync_to_railway.sh --push-only
```

What this does:

- Runs local one-shot sync (Beeper + Google Groups).
- Writes raw Beeper events to an append-only local spool before any network push.
- Pushes only raw/mechanical Beeper capture batches to Railway `/api/ingest/beeper/batch`.
- Marks a spool batch delivered only after Railway acknowledges persistence.
- Leaves undelivered spool files in place when Railway is offline.
- Disables local classification, local Atlas generation, and local pgvector indexing for this path.
- Leaves Railway responsible for links, stats, embeddings, classification, Atlas editions, and other enrichment.
- Applies `VIBEZ_ALLOWED_GROUPS` to both Beeper room titles and Google Group keys, so you can publish only the approved AGI rooms plus `made-of-meat`.

`--push-only` skips the local ingest step and only drains the existing local Beeper capture rows through the spool.
Use that mode for frequent background freshness when `run_sync.py` is already running continuously.
Keep links, wisdom, synthesis, embeddings, classification, and backlog repair jobs on Railway so the Mac remains a capture adapter.

## Profile Personalization

This repo is intentionally user-specific at runtime but user-agnostic in source.

Set these in `.env` for your own profile:

- `VIBEZ_SUBJECT_NAME`
- `VIBEZ_SELF_ALIASES`
- `VIBEZ_DOSSIER_PATH`
- `VIBEZ_EXCLUDED_GROUPS`

## launchd (macOS)

`launchd/*.plist` are templates.

Replace placeholders before loading:

- `__VIBEZ_ROOT__`
- `__LOG_DIR__`

For cloud sharing from local Beeper, load `com.vibez-monitor.push-railway.plist` to run
`scripts/local_sync_to_railway.sh --push-only` every 15 minutes.

See [launchd/README.md](launchd/README.md) for a complete setup command sequence.

## Crashes page

The `Crashes` page (`/crashes`) answers "what took the monitor down" from the monitor's
own logs instead of from memory. It reads the launchd log directory:

- `sync.log` — source crashes (`Beeper source crashed…`), sync-loop exceptions, room fetch failures
- `dashboard-stderr.log` — dashboard process exits (no timestamps in this log; counted file-wide)
- `healthcheck.log` — healthcheck FAIL lines, grouped by message shape

Each row is a signature actually found in a log: occurrences inside the selected window,
the root exception from the traceback, first/last seen, and state (`open` = seen in the last
24h, `fixed` = not). Zero observed crashes renders as zero with the window and the log bytes
it actually scanned — there are no placeholder rows.

Set `VIBEZ_LOG_DIR` if the logs live somewhere other than `~/Library/Logs/vibez-monitor`.
A hosted dashboard (Railway) has no access to those logs and says so rather than showing an
empty panel: crash evidence lives with the launchd jobs on the machine running sync.

If `healthcheck.log` itself goes quiet for more than two of its 30-minute runs, the page says
the watcher is down — on 2026-11-14 a hung notification wedged the healthcheck for 17 days,
and a quiet crash list then means missing evidence, not recovery.

## Testing

Backend:

```bash
backend/.venv/bin/python -m pytest backend/tests -q
```

Dashboard build:

```bash
cd dashboard
npm run build
```

## Notes

- Keep `.env`, `vibez.db`, logs, and local workflow artifacts out of git.
- Beeper Desktop API is local-only and reflects what your desktop client can decrypt/render.

## License

MIT (see [LICENSE](LICENSE)).
