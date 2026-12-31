# Essence: the Workbench daily report
PROVISIONAL

## Asked
- "I want a plan to retire the vibez-monitor website we have." - his ask, 28 Dec 2026.
- "approved but keep the databases updating locally." - his word on the plan, 28 Dec 11:16 ET.
- Plan step 2, approved as written: "The Workbench daily report is built and lands first - the briefing keeps arriving daily without a gap." The morning briefing - the executive view of the high-velocity communities - becomes a daily report card on the Workbench, generated from the same local artifacts the site serves now. He named this piece: a new daily report should show up there.

## Does
Every morning at 05:10 ET a report card of the vibez communities' last day lands on his Workbench Reports card, read live from the local vibez Postgres.

## Maths
- velocity: messages per community over fixed windows (24h and 7d), ranked by count; the ranking is arithmetic, not judgment.
- overnight: per-room summary of only the rooms active in the last night, 21:00 to 05:00 ET - message count, voices, first and last message time, top three voices; each figure a count, nothing inferred (his word, 31 Dec: some stats are fine, but some summary by room would be better, of just active rooms over night).
- chain: local Postgres -> one read script -> desk-shaped markdown -> desk publish -> Folio (tenant reports) -> the Workbench Reports card; every link exists except the read-and-render script.
- failure honesty: no fresh data that day means no card that day; the failure logs where the healthcheck looks, never an empty or stale card.

## Blocks
- have desk publish: the installed command at ~/bin/desk keeps a text document in Folio (tenant reports) and lists it on the Workbench Reports card.
- have local vibez Postgres: localhost:5432/vibez_monitor, the live local data, updating continuously by the sync daemon.
- have backend/vibez model router: resolves registry_route manifest entries (commit 242aa31; synthesis, wisdom and classifier load the same manifest through it)
- have scripts/workbench_daily_report.py: one read of the local Postgres, rendered as a desk report, published with desk publish (commit 9c720f5; the next local pipeline that owes him a daily desk card starts here)

## Decides
- code content: fixed windows, counted rankings; no model, no free text.
- person briefing prose: an LLM-written section exists only when he funds a model lane - the openrouter workspace lane is dead (budget exceeded) and that spend is his; the recommendation goes in the task record, not the card.
- code landing: launchd runs it at 05:10 ET daily.
- code wording: the desk's report shapes only - bold-number bullets, ranked lists, dated headings.

## Language
Rows come from one SQL read of the local Postgres - messages per community, top threads, top authors, links - over fixed windows. Rows are shaped as the desk's report markdown: a bullet of a bold number and its label; a ranked list whose lines end with an em dash and a count; a heading that starts with a date. The Workbench draws the card. Nothing changes a row; each day's card is new.

## Forbids
- no model-written prose until a lane he funds exists
- no card when the read fails or the window is empty
- nothing sent outside his machine
- no new secret stores
- no standing website stood back up

## Example
```
- **3,412** messages in the last 24 hours
- **11** communities read

Fastest rooms - 24 hours
- vibez-general — 412
- ai-landscape — 218

Most-read threads - 24 hours
- State of open models (vibez-general) — 96
```
