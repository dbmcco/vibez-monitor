# Retiring the vibez-monitor website - the plan

His ask, 28 Dec 2026: "I want a plan to retire the vibez-monitor website we have." Nothing below
happens until he approves the plan.

## What is live today

- The website: a Railway dashboard service at
  https://dashboard-production-8686.up.railway.app - a Next.js UI with the chat view, the daily
  briefing, contribution moves, and stats. Passcode-protected.
- A Railway Volume holding a copy of the vibez database, and an optional Railway Postgres for
  embeddings. The site is a serving replica only: the real database lives on his machine.
- A sync step that pushes local data up to Railway after each daily update.
- Locally (stays in every scenario): the launchd agents that read Beeper and Google Groups,
  classify and enrich, generate the briefing, and watch the watcher. Nothing on this side changes.

## What moves to the Workbench

- The daily report. The morning briefing - the executive view of the high-velocity communities -
  becomes a daily report card on the Workbench, generated from the same local artifacts the site
  serves now. This is the piece he named this morning: a new daily report should show up there.
- The front end. The Workbench card replaces the standing website as the place he opens. What the
  card does not cover on day one - the interactive chat view and the contribution-moves browsing -
  either folds in later as Workbench cards or stays a local-only page served from this machine.
  The plan's default: the daily report first, interactive pieces only if he misses them.

## What is taken down

- The Railway dashboard service and its public URL.
- The Railway Volume (the replica copy - the primary database on this machine is untouched).
- The optional Railway Postgres, if provisioned.
- The sync step and its script, removed from the daily update.
- The dashboard passcode and the push key, removed from the stores once nothing uses them.

## Order of operations

1. He approves this plan.
2. The Workbench daily report is built and lands first - the briefing keeps arriving daily
   without a gap.
3. One final sync is run so the replica is current, then the Railway service and volume are
   deleted from the project.
4. The repo is updated: the deploy section of the readme is marked retired, the sync script and
   its launchd wiring are removed, and the store entries for the passcode and push key are
   cleared.

## Rollback

The site is stateless and its data was always a copy. If he wants it back, the repo still carries
the deploy recipe: a single deploy command stands it up again from this machine. Retirement loses
no data and is reversible in an afternoon.

## Keep versus retire

Keep: the Railway usage line stays, the sync step keeps its daily maintenance, and a public
surface stays to be kept patched and passcode-fresh.
Retire: the usage line goes, the maintenance step goes, and the public surface closes - while the
briefing itself still arrives every morning, from the Workbench instead of a standing site.
