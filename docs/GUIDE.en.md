# SecKanban Guide

> This is the full manual. The plugin detail page (about) only carries one preview image plus a one-line description; everything else lives here.

## 1. Entry and layout

- The **SecKanban** sidebar icon (shield + grid) opens the board next to the conversation.
- The top row holds **source tabs** (Vuln Intel / Bid News / Sec News / Papers / AI Frontier); each tab is one skill-produced source.
- Toolbar, left to right: **refresh** (current source), **Import Skill** (+), **board settings** (gear), **show/hide tabs**, **full-width layout**.
- The body is a **view area**: KPI cards, trend lines, bar/histogram charts and searchable, sortable detail tables; every table can **Export CSV**.
- The board is **read-only**: the plugin never writes business data files - writes only happen inside background refresh sessions.

## 2. Refresh model

- **Manual**: press the refresh button or call `seckanban_refresh`; the plugin opens a background DSH session (cwd = the source's `refresh.workdir`) and follows that source's **refresh manual** (`sources/prompts/<id>.md`), running collection plus all deterministic post-processing. The tab shows "collecting..." and reloads automatically when done.
- **Daily**: the plugin reconciles one scheduled job per auto-refresh source (job titles start with `SecKanban · `). Daily sources use `refresh.auto.time` (10:00 Asia/Shanghai by default), high-frequency sources use `refresh.auto.everyHours`; schedule reconciliation happens within ~10 minutes of a manifest change.
- A missed trigger is replayed only once (the latest occurrence).
- **Agent tools**: `seckanban_status` (read-only snapshot: id/label/record count/last update/running state/manifest errors), `seckanban_refresh` (starts a background collection session, returns a sessionId, poll with status), `seckanban_import` (unpacks a skill and drafts a board). Tools and UI share the same host implementation; adopting an imported draft stays a human decision.

## 3. Adding a source (L0 import pipeline)

1. Press **Import Skill** and give the absolute path of a skill zip or directory.
2. The plugin unpacks it and starts an analysis session that reads `SKILL.md` and the scripts, verifies the real data-file shape, and produces a refresh manual plus a manifest draft following `docs/IMPORT-COOKBOOK.md`.
3. The dialog previews the draft (data file, view list). Press **Enable this source** to turn it into a tab, discard it, or edit `sources/<id>.json` directly and refresh.

Built-in generic views: KPI cards, detail tables (sort/search/paginate/CSV), category bars, numeric histograms and date trends. The `builtin:vul-ti` renderer adds the nine-tab vulnerability board with snapshot switching. Which views are shown, and their order, is persisted per source in the board settings (browser localStorage).

## 4. Payload slimming

Tabs read data through `GET /seckanban/api/source/<id>/data`. The vulnerability library holds 6231 records x 10 historical snapshots (`data.json` ~29MB); shipping all of it on every tab load visibly slows the UI, so the host trims the response:

- Snapshot records keep only display fields and drop `desc/refs/summary/mitigation/impact/md/src` (snapshots are only used for counts, severity mix and the product TOP10).
- The current `records` array keeps every field (the detail dialog and PoC links depend on it).
- Add `?full=1` to get the untrimmed payload while debugging.

## 5. Built-in sources

| Tab | order | Data file | Refresh | Notes |
|---|---|---|---|---|
| Vuln Intel | 5 | `vul-ti-work/漏洞情报/data.json` | daily 10:00 | vul-ti pipeline (official feeds first: NVD / KEV / Vulnrichment), nine-tab board + 10 snapshots |
| Bid News | 10 | `opc-drive/.../标讯跟踪/bids_latest.json` | daily 10:00 | financial-sector security tender pool, 9 views |
| Sec News | 15 | `.seckanban/data/sec_news.json` | daily 10:10 | RSS/API aggregation + agent classification |
| Papers | 25 | `.seckanban/data/arxiv.json` | daily 10:20 | arXiv, 9 topic lanes, 180-day window |
| AI Frontier | 30 | `.seckanban/data/ai_news.json` | **every 2 hours** | AI HOT (API) + Xiaohu (RSS) + AGI Hunter (HTML), 14-day window |

> The table lists packaged defaults; record counts change with every refresh (snapshot of 2026-11-28: 6231 / 343 / 920 / 791 / 1204).

The feed list for security news lives in `sources/feeds/sec-news.json`; edit it (add/remove entries, set `enabled:false`) and the next refresh picks it up.

## 6. Archive generation notes

`gen_archives.py` only accepts `--html --dir --update-time` (no `--data`): it extracts the data from the `const DATA` block embedded in the dashboard HTML, so it **must run after build_dashboard**, and `--update-time "YYYY-MM-DD HH:MM CST"` should match `updateTime` in data.json (otherwise the archive date drifts to "now"). Its bracket scanner only treats double quotes as delimiters, so stray single quotes inside DATA (e.g. `\'Z\'`) can mis-parse it - a historical bug.

## 7. Analyst workflow

One practitioner's view: **news -> intel -> action**. Hot items in the security-news tab carry "defend / detect / respond" badges (hover to read); in chat you can simply ask "what needs an emergency response lately" and the agent answers from the same data via `seckanban_status`.

## 8. Boundaries

- Host-side changes (`index.js`) need a DSH restart; front-end changes (`client.js`) only need a page refresh.
- The state directory `.seckanban/` (settings, import staging) and refresh session logs stay on this machine; the board only caches derived data.
- The plugin ships no credentials: data paths live in the manifests, and each skill reads its own secrets from environment variables.

## 9. Related documents

| Document | Content |
|---|---|
| `docs/DETAIL.md` / `docs/DETAIL.zh.md` | Plugin detail page (a single preview image) |
| `docs/GUIDE.md` / `docs/GUIDE.en.md` | This manual |
| `docs/MANIFEST_SPEC.md` | Source manifest field specification |
| `docs/IMPORT-COOKBOOK.md` | How to write a refresh manual and manifest for an imported skill |
| `docs/CRAWL4AI.md` | Browser-rendering notes for the collection pipeline |
| `DESIGN.md` | Overall plugin design |
