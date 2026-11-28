/**
 * SecKanban host plugin.
 *
 * Source registry = `sources/*.json` manifests next to this file. Data is served
 * to the Client over same-origin webServer routes (JSON), because an un-built
 * local bundle cannot mount its own Remote namespace. The same code paths back
 * the agent tools and the refresh orchestration, so UI and agent drive one
 * implementation.
 *
 * Refresh model: every refresh (manual button, agent tool, or daily schedule)
 * drives a real DSH agent Session through the `sessionController` service, and
 * the daily automation is a `schedule` entry with timing kind 'daily'. The
 * session log stays the single source of truth; this plugin keeps only derived
 * run status in memory.
 *
 * No bare '@deepseek-ai/*' imports are allowed here: local-directory bundles
 * resolve specifiers in the profile scope, which does not contain cordis or
 * typert. Only runtime `ctx` services and node builtins are used.
 */

import { readFile, readdir, stat, mkdir, writeFile, rename, copyFile, rm, cp as fsCp } from 'node:fs/promises'
import { spawn } from 'node:child_process'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'seckanban'
export const inject = ['webServer', 'tools', 'schedule', 'sessionController']

const PKG_DIR = path.dirname(fileURLToPath(import.meta.url))
const SOURCES_DIR = path.join(PKG_DIR, 'sources')
const STATE_DIR = path.join(PKG_DIR, '.seckanban')
const PENDING_DIR = path.join(STATE_DIR, 'pending')
const IMPORTS_DIR = path.join(STATE_DIR, 'imports')
const SETTINGS_FILE = path.join(STATE_DIR, 'settings.json')
const API_PREFIX = '/seckanban/api'
const SCHEDULE_TITLE_PREFIX = 'SecKanban · '

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const nowIso = () => new Date().toISOString()
const sig = (ms = 30_000) => AbortSignal.timeout(ms)

/** live cordis ctx, captured in apply(); module helpers use it via this ref */
let ctxRef = null

/** Parse JSON with failure guard. */
async function readJson(file) {
  try {
    return JSON.parse(await readFile(file, 'utf8'))
  } catch (err) {
    if (err && err.code === 'ENOENT') return undefined
    throw err instanceof SyntaxError ? new Error(`invalid JSON in ${file}: ${err.message}`) : err
  }
}

/** Follow a dot path ("meta.date") through nested objects. */
function pointer(obj, dotted) {
  if (!dotted) return obj
  let cur = obj
  for (const seg of dotted.split('.')) {
    if (cur == null) return undefined
    cur = cur[seg]
  }
  return cur
}

/**
 * Load every enabled source manifest.
 * @returns array of {id, manifest, file} sorted by order.
 */
async function loadSources() {
  let names = []
  try {
    names = await readdir(SOURCES_DIR)
  } catch {
    return []
  }
  const dir = SOURCES_DIR
  const out = []
  for (const n of names.filter((x) => x.endsWith('.json'))) {
    const file = path.join(dir, n)
    let manifest
    try {
      manifest = await readJson(file)
    } catch (err) {
      out.push({ id: n.replace(/\.json$/, ''), error: String(err.message), file })
      continue
    }
    if (!manifest || manifest.enabled === false) continue
    if (!manifest.id || !manifest.data || !manifest.data.file) {
      out.push({ id: manifest ? manifest.id || n : n, error: 'manifest missing id/data.file', file })
      continue
    }
    out.push({ id: manifest.id, manifest, file })
  }
  out.sort((a, b) => (a.manifest?.order ?? 999) - (b.manifest?.order ?? 999))
  return out
}

/** Cached source data reads keyed by path+mtime+size. */
const dataCache = new Map()

async function loadSourceData(manifest) {
  const abs = path.resolve(manifest.data.file)
  let st
  try {
    st = await stat(abs)
  } catch {
    return { ok: false, error: 'missing', path: abs }
  }
  const key = `${abs}|${st.size}|${st.mtimeMs}`
  let hit = dataCache.get(key)
  if (!hit) {
    let raw
    try {
      raw = JSON.parse(await readFile(abs, 'utf8'))
    } catch (err) {
      return { ok: false, error: 'invalid', path: abs, detail: String(err.message || err) }
    }
    const records = pointer(raw, manifest.data.arrayPointer)
    hit = {
      ok: true,
      raw,
      records: Array.isArray(records) ? records : [],
      updatedAt: pointer(raw, manifest.data.updatedField) ?? new Date(st.mtimeMs).toISOString(),
      // Adapters (renderer builtin:*) may need the containing object and/or snapshot
      // history instead of a flat record array; declared, not inferred.
      object: manifest.data.objectPointer ? pointer(raw, manifest.data.objectPointer) : undefined,
      snapshots: manifest.data.snapshotsPointer ? pointer(raw, manifest.data.snapshotsPointer) : undefined,
      mtimeMs: st.mtimeMs,
      size: st.size,
    }
    while (dataCache.size >= 8) dataCache.delete(dataCache.keys().next().value)
    dataCache.set(key, hit)
  }
  return hit
}

/* ------------------------------------------------------------------ *
 * payload slimming
 *
 * Large sources (vul-ti carries 10 full snapshots of ~3.2k records) blow the
 * response up to >25 MB, which the tab refetches on every 5-minute silent sync.
 * Snapshot records only drive counts, severity mix and the product bars, so the
 * heavy narrative fields are dropped there; the live `records` array keeps them.
 * `?full=1` bypasses the trimming for debugging.
 * ------------------------------------------------------------------ */
const SLIM_DROP = ['desc', 'refs', 'summary', 'mitigation', 'impact', 'md', 'src']

function slimRecord(rec) {
  if (!rec || typeof rec !== 'object') return rec
  const out = {}
  for (const k of Object.keys(rec)) {
    if (!SLIM_DROP.includes(k)) out[k] = rec[k]
  }
  return out
}

function slimSnapshots(snaps) {
  if (!Array.isArray(snaps)) return snaps
  return snaps.map((s) => {
    if (!s || typeof s !== 'object') return s
    const snap = s.snapshot
    const next = { ...s }
    if (snap && typeof snap === 'object') {
      const trimmed = { ...snap }
      if (Array.isArray(snap.vulns)) trimmed.vulns = snap.vulns.map(slimRecord)
      if (Array.isArray(snap.ransom)) trimmed.ransom = snap.ransom.map(slimRecord)
      if (Array.isArray(snap.leaks)) trimmed.leaks = snap.leaks.map(slimRecord)
      if (Array.isArray(snap.kev)) trimmed.kev = snap.kev.map(slimRecord)
      next.snapshot = trimmed
    }
    return next
  })
}

/* ------------------------------------------------------------------ *
 * settings overlay (UI-persisted overrides, wins over manifest)
 * ------------------------------------------------------------------ */

async function loadSettings() {
  return (await readJson(SETTINGS_FILE)) || {}
}

/** effective refresh config for a manifest = manifest.refresh merged with settings overlay */
function effectiveRefresh(manifest, settings) {
  const base = manifest.refresh || null
  if (!base) return null
  const ov = (settings && settings[manifest.id]) || {}
  const auto = { ...(base.auto || {}), ...(ov.auto || {}) }
  return { ...base, auto, enabled: ov.enabled !== undefined ? ov.enabled : base.enabled !== false }
}

/* ------------------------------------------------------------------ *
 * run state (derived cache only; sessions are the source of truth)
 * ------------------------------------------------------------------ */

/** sourceId -> {status:'running'|'idle'|'error'|'blocked', sessionId, startedAt, finishedAt, lastError} */
const refreshRuns = new Map()
/** importId -> {status:'unpacking'|'analyzing'|'ready'|'failed', sourceId, sessionId, step, error, draft, startedAt, finishedAt, extractDir} */
const importRuns = new Map()

/* ------------------------------------------------------------------ *
 * agent session driver: prompt a fresh background session, wait to idle
 * ------------------------------------------------------------------ */

async function runAgentSession({ cwd, title, promptText, timeoutMs, onSession }) {
  const sc = ctxRef.sessionController
  const { sessionId } = await sc.create({ cwd })
  try {
    await sc.rename({ sessionId, title }, sig())
  } catch {}
  if (onSession) onSession(sessionId)
  const requestId = `seckanban-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  await sc.prompt({ requestId, sessionId, mode: 'queue', content: [{ type: 'text', text: promptText }] }, sig())
  const deadlineAt = Date.now() + timeoutMs
  // The turn may not have flipped `running` yet right after admission; poll briefly.
  let sawRun = false
  for (let i = 0; i < 20 && !sawRun; i++) {
    try {
      const st = await sc.state({ sessionId }, sig())
      sawRun = st.running === true || (Array.isArray(st.queue) && st.queue.length > 0) || st.cursor > 2
    } catch {
      break
    }
    if (!sawRun) await sleep(1000)
  }
  let lastOutput = null
  while (Date.now() < deadlineAt) {
    let w
    try {
      w = await sc.wait({ sessionId, timeoutMs: Math.max(5_000, Math.min(90_000, deadlineAt - Date.now())) }, sig(120_000))
    } catch (err) {
      return { ok: false, error: `session wait failed: ${err && err.message}`, sessionId }
    }
    lastOutput = w.output || lastOutput
    if (w.reason === 'input-required') {
      return { ok: false, blocked: true, error: '后台会话等待人工输入（审批或提问），请打开会话处理后重试', sessionId }
    }
    if (w.reason === 'idle') {
      let st
      try {
        st = await sc.state({ sessionId }, sig())
      } catch {
        st = { running: false }
      }
      if (!st.running) return { ok: true, sessionId, output: lastOutput }
    }
  }
  return { ok: false, timedOut: true, error: 'session exceeded time budget', sessionId }
}

/* ------------------------------------------------------------------ *
 * refresh: one source, one session
 * ------------------------------------------------------------------ */

async function resolveRefreshPrompt(manifest, options) {
  const today = new Date()
  const day = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`
  let text
  const pf = manifest.refresh && manifest.refresh.promptFile
  if (pf) {
    const abs = path.isAbsolute(pf) ? pf : path.join(PKG_DIR, pf)
    try {
      text = await readFile(abs, 'utf8')
    } catch (err) {
      return { error: `refresh promptFile unreadable (${abs}): ${err && err.code}` }
    }
  } else {
    text = (manifest.refresh && manifest.refresh.prompt) || ''
  }
  if (!text.trim()) return { error: 'manifest has no refresh prompt/promptFile' }
  const label = manifest.label ? manifest.label.zh || manifest.label.en || manifest.id : manifest.id
  const subst = {
    '{{sourceId}}': manifest.id,
    '{{label}}': label,
    '{{today}}': options && options.keepToday ? '今天（以运行当日的实际日期为准）' : day,
    '{{pkgDir}}': PKG_DIR,
    '{{workdir}}': (manifest.refresh && manifest.refresh.workdir) || path.dirname(path.resolve(manifest.data.file)),
    '{{dataFile}}': path.resolve(manifest.data.file),
  }
  for (const [k, v] of Object.entries(subst)) text = text.split(k).join(v)
  return { text }
}

async function startRefresh(sourceId) {
  const items = await loadSources()
  const item = items.find((x) => x.id === sourceId)
  if (!item) return { ok: false, code: 404, error: `unknown source "${sourceId}"` }
  if (item.error) return { ok: false, code: 400, error: `source manifest invalid: ${item.error}` }
  const settings = await loadSettings()
  const refresh = effectiveRefresh(item.manifest, settings)
  if (!refresh || refresh.enabled === false) return { ok: false, code: 400, error: 'refresh disabled for this source' }
  const run = refreshRuns.get(sourceId)
  if (run && run.status === 'running') return { ok: false, code: 409, error: 'refresh already running', sessionId: run.sessionId }
  const { text, error } = await resolveRefreshPrompt(item.manifest)
  if (error) return { ok: false, code: 400, error }
  const workdir = refresh.workdir || path.dirname(path.resolve(item.manifest.data.file))
  try {
    await mkdir(workdir, { recursive: true })
  } catch (err) {
    return { ok: false, code: 400, error: `refresh workdir unusable: ${workdir} (${err.message})` }
  }
  const label = item.manifest.label ? item.manifest.label.zh || item.manifest.label.en || sourceId : sourceId
  refreshRuns.set(sourceId, { status: 'running', startedAt: nowIso(), sessionId: null })
  const preamble =
    `你是 SecKanban 看板「${label}」的后台刷新执行器。今天日期 {{TODAY}}。严格按以下刷新手册执行增量采集与全部确定性后处理，` +
    `全程无需向用户提问；需要网络搜索时直接进行；所有产物按手册口径覆盖写入。完成后用一段话总结新增/更新数量与数据文件路径。\n\n---\n\n`
  const promptText = preamble.split('{{TODAY}}').join(new Date().toLocaleDateString('sv-SE')) + text
  // Fire and forget; status route reports progress.
  runAgentSession({
    cwd: workdir,
    title: `SecKanban 刷新 · ${label} · ${new Date().toLocaleDateString('sv-SE')}`,
    promptText,
    timeoutMs: 45 * 60_000,
    onSession: (sid) => refreshRuns.set(sourceId, { ...refreshRuns.get(sourceId), sessionId: sid }),
  })
    .then((r) => {
      const prev = refreshRuns.get(sourceId) || {}
      refreshRuns.set(sourceId, {
        ...prev,
        status: r.ok ? 'idle' : r.blocked ? 'blocked' : 'error',
        finishedAt: nowIso(),
        lastError: r.ok ? null : r.error,
        sessionId: r.sessionId || prev.sessionId,
      })
    })
    .catch((err) => {
      refreshRuns.set(sourceId, { status: 'error', finishedAt: nowIso(), lastError: String((err && err.message) || err) })
    })
  return { ok: true, code: 202, sessionId: refreshRuns.get(sourceId).sessionId }
}

/* ------------------------------------------------------------------ *
 * skill import: unpack -> analysis session -> draft manifest -> adopt
 * ------------------------------------------------------------------ */

function sanitizeId(raw) {
  let id = String(raw || '')
    .trim()
    .toLowerCase()
    .replace(/\s+/g, '-')
    .replace(/[^a-z0-9-]/g, '')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
  id = id.replace(/-v?\d+(\.\d+)*$/, '') // strip trailing version suffix
  if (!/^[a-z0-9][a-z0-9-]{1,30}$/.test(id)) return null
  return id
}

function unzipTo(zipPath, destDir) {
  return new Promise((resolve, reject) => {
    const child =
      process.platform === 'darwin'
        ? spawn('ditto', ['-x', '-k', zipPath, destDir])
        : spawn('unzip', ['-q', '-o', zipPath, '-d', destDir])
    let err = ''
    child.stderr.on('data', (d) => (err += d))
    child.on('error', reject)
    child.on('close', (code) => (code === 0 ? resolve() : reject(new Error(err.slice(0, 400) || `exit ${code}`))))
  })
}

/** locate the skill root (dir containing SKILL.md), descending at most 2 levels */
async function findSkillRoot(dir) {
  for (let depth = 0; depth < 3; depth++) {
    try {
      await stat(path.join(dir, 'SKILL.md'))
      return dir
    } catch {}
    const entries = (await readdir(dir, { withFileTypes: true })).filter((e) => e.isDirectory())
    if (entries.length !== 1) return null
    dir = path.join(dir, entries[0].name)
  }
  return null
}

function analysisPrompt(id, skillRoot) {
  const cookbook = path.join(PKG_DIR, 'docs', 'IMPORT-COOKBOOK.md')
  const draftFile = path.join(PENDING_DIR, `${id}.json`)
  return [
    `你是 SecKanban 的 skill 导入分析器。任务：把一个本地 skill 包转成 SecKanban 数据源草稿。`,
    ``,
    `1. 通读 cookbook：${cookbook}（manifest 与视图 DSL 的唯一权威说明）。`,
    `2. 通读待导入 skill：${skillRoot}/SKILL.md，并浏览其 scripts/、references/、assets/，找出它产出的**结构化数据文件**（JSON 优先）与字段口径。`,
    `3. 检查该数据文件是否真实存在；若存在，用 node/python 读取样本，逐字段确认真实取值形态（枚举中文还是英文、日期格式、数值字段是否混入字符串）。`,
    `4. 编写刷新手册：把 SKILL.md 的采集/后处理步骤压缩成可被无人值守 agent 会话直接执行的步骤清单，写入 ${path.join(PENDING_DIR, `prompt.${id}.md`)}。要求：增量优先、覆盖式写入数据文件、禁止产生逐日快照文件、用 {{today}}/{{workdir}}/{{dataFile}} 占位符、末尾列出"数据口径硬规则"。若 skill 无采集能力（纯处理型），手册只写重算步骤。`,
    `5. 生成 manifest 草稿写入 ${draftFile}（严格 JSON，字段遵循 cookbook；views 至少 1 个 kpi 或 table；refresh.promptFile 用相对包根路径 "sources/prompts/${id}.md" 先占位；refresh.workdir 指向数据文件所在真实目录；refresh.auto 默认 { enabled: true, time: "10:00", timeZone: "Asia/Shanghai" }）。`,
    `6. 最后仅回复一行 JSON：{"ok":true|false,"id":"${id}","dataFileExists":true|false,"notes":"一句话说明数据源不确定性"}`,
  ].join('\n')
}

async function startImport({ zipPath, dirPath, id }) {
  let src = zipPath || dirPath
  if (!src || typeof src !== 'string') return { ok: false, code: 400, error: 'import needs zipPath or dirPath' }
  src = path.resolve(src.replace(/^~/, process.env.HOME || '~'))
  let st
  try {
    st = await stat(src)
  } catch {
    return { ok: false, code: 400, error: `path not found: ${src}` }
  }
  const isZip = !st.isDirectory() && /\.zip$/i.test(src)
  if (!st.isDirectory() && !isZip) return { ok: false, code: 400, error: 'import path must be a .zip file or a directory' }
  const baseName = path.basename(src).replace(/\.zip$/i, '')
  const sourceId = sanitizeId(id || baseName)
  if (!sourceId) return { ok: false, code: 400, error: `cannot derive a valid source id from "${baseName}"; pass an explicit id (lowercase letters/digits/hyphen)` }
  if (importRuns.get(sourceId) && ['unpacking', 'analyzing'].includes(importRuns.get(sourceId).status))
    return { ok: false, code: 409, error: 'import already running for this id' }
  const existing = await loadSources()
  if (existing.some((x) => x.id === sourceId)) return { ok: false, code: 409, error: `source "${sourceId}" already exists` }

  await mkdir(PENDING_DIR, { recursive: true })
  await mkdir(IMPORTS_DIR, { recursive: true })
  const extractDir = path.join(IMPORTS_DIR, `${sourceId}-${Date.now()}`)
  importRuns.set(sourceId, { status: 'unpacking', startedAt: nowIso(), extractDir })

  ;(async () => {
    try {
      let skillRoot
      if (isZip) {
        await mkdir(extractDir, { recursive: true })
        await unzipTo(src, extractDir)
        skillRoot = await findSkillRoot(extractDir)
      } else {
        skillRoot = await findSkillRoot(src)
      }
      if (!skillRoot) throw new Error('SKILL.md not found in imported package')
      importRuns.set(sourceId, { ...importRuns.get(sourceId), status: 'analyzing', skillRoot })
      const r = await runAgentSession({
        cwd: PKG_DIR,
        title: `SecKanban 导入分析 · ${sourceId}`,
        promptText: analysisPrompt(sourceId, skillRoot),
        timeoutMs: 20 * 60_000,
        onSession: (sid) => importRuns.set(sourceId, { ...importRuns.get(sourceId), sessionId: sid }),
      })
      const draftFile = path.join(PENDING_DIR, `${sourceId}.json`)
      const promptDraft = path.join(PENDING_DIR, `prompt.${sourceId}.md`)
      const draft = await readJson(draftFile)
      if (!draft) throw new Error(r.ok ? 'analysis session produced no draft manifest' : `analysis session failed: ${r.error}`)
      if (draft.id !== sourceId) draft.id = sourceId
      importRuns.set(sourceId, {
        ...importRuns.get(sourceId),
        status: 'ready',
        finishedAt: nowIso(),
        draft,
        promptDraftExists: !!(await stat(promptDraft).catch(() => 0)),
        sessionNote: r.ok ? 'session idle' : r.error,
      })
    } catch (err) {
      importRuns.set(sourceId, { ...importRuns.get(sourceId), status: 'failed', finishedAt: nowIso(), error: String((err && err.message) || err) })
    }
  })()

  return { ok: true, code: 202, id: sourceId }
}

async function adoptImport(id) {
  const run = importRuns.get(id)
  const draftFile = path.join(PENDING_DIR, `${id}.json`)
  const promptDraft = path.join(PENDING_DIR, `prompt.${id}.md`)
  const draft = (run && run.draft) || (await readJson(draftFile))
  if (!draft) return { ok: false, code: 404, error: `no pending draft for "${id}"` }
  const problems = validateManifest(draft)
  if (problems.length) return { ok: false, code: 400, error: `draft invalid: ${problems.join('; ')}` }
  if (draft.id !== id) return { ok: false, code: 400, error: `draft id "${draft.id}" mismatches import id "${id}"` }
  await mkdir(SOURCES_DIR, { recursive: true })
  const manifestFile = path.join(SOURCES_DIR, `${id}.json`)
  await writeFile(manifestFile, JSON.stringify(draft, null, 2) + '\n')
  // The manifest points refresh.promptFile at sources/prompts/<id>.md; move the drafted playbook there.
  const pfRel = draft.refresh && draft.refresh.promptFile
  if (pfRel) {
    const pfAbs = path.isAbsolute(pfRel) ? pfRel : path.join(PKG_DIR, pfRel)
    if (path.resolve(pfAbs) !== path.resolve(promptDraft)) {
      await mkdir(path.dirname(pfAbs), { recursive: true })
      try {
        await fsCp(promptDraft, pfAbs)
        await rm(promptDraft, { force: true })
      } catch (err) {
        if ((err && err.code) !== 'ENOENT') return { ok: false, code: 500, error: `playbook move failed: ${err && err.message}` }
      }
    }
  }
  await rm(draftFile, { force: true })
  importRuns.set(id, { status: 'adopted', finishedAt: nowIso(), draft })
  syncSchedules().catch((e) => console.warn('[seckanban] schedule sync failed:', e && e.message))
  return { ok: true, file: manifestFile }
}

async function discardImport(id) {
  await rm(path.join(PENDING_DIR, `${id}.json`), { force: true })
  await rm(path.join(PENDING_DIR, `prompt.${id}.md`), { force: true })
  importRuns.delete(id)
  return { ok: true }
}

/** structural validation for manifests/drafts; returns list of problems (empty = ok) */
function validateManifest(m) {
  const problems = []
  if (!m || typeof m !== 'object') return ['not an object']
  if (!sanitizeId(m.id) || m.id !== sanitizeId(m.id)) problems.push('id must be lowercase [a-z0-9-] 2-31 chars')
  if (!m.label || (!m.label.zh && !m.label.en)) problems.push('label.{zh|en} required')
  if (m.renderer !== 'builtin:vul-ti' && (!m.data || typeof m.data.file !== 'string' || !m.data.arrayPointer))
    problems.push('data.file and data.arrayPointer required')
  if (!Array.isArray(m.views) || m.views.length === 0) problems.push('views[] must be non-empty')
  const seen = new Set()
  for (const v of m.views || []) {
    if (!v || !['kpi', 'table', 'bar', 'histogram', 'trend'].includes(v.type)) problems.push(`view "${v && v.id}": unknown type`)
    else if (!v.id || seen.has(v.id)) problems.push(`view id missing or duplicated: "${v && v.id}"`)
    else seen.add(v.id)
    if (v && v.title && !v.title.zh && !v.title.en) problems.push(`view "${v.id}": title needs zh/en`)
    if (v && v.type === 'table' && !Array.isArray(v.columns)) problems.push(`table view "${v.id}" needs columns[]`)
    if (v && (v.type === 'bar' || v.type === 'histogram' || v.type === 'trend') && !v.field && !v.dateField)
      problems.push(`view "${v.id}" needs field/dateField`)
  }
  if (m.refresh && m.refresh.promptFile && m.refresh.workdir) {
    /* ok */
  }
  return problems
}

/* ------------------------------------------------------------------ *
 * daily schedule sync (auto refresh)
 * ------------------------------------------------------------------ */

async function syncSchedules() {
  const schedule = ctxRef.schedule
  if (!schedule) return
  const items = await loadSources()
  const settings = await loadSettings()
  const wanted = new Map()
  for (const item of items) {
    if (item.error) continue
    const refresh = effectiveRefresh(item.manifest, settings)
    if (!refresh || !refresh.auto || refresh.auto.enabled === false) continue
    const { text, error } = await resolveRefreshPrompt(item.manifest, { keepToday: true })
    if (error) continue
    const label = item.manifest.label ? item.manifest.label.zh || item.manifest.label.en || item.id : item.id
    const workdir = refresh.workdir || path.dirname(path.resolve(item.manifest.data.file))
    const everyHours = Number(refresh.auto.everyHours) > 0 ? Number(refresh.auto.everyHours) : 0
    wanted.set(item.id, {
      everyHours,
      title: `${SCHEDULE_TITLE_PREFIX}${label}`,
      prompt:
        `【SecKanban 每日自动刷新】你是数据源「${label}」的自动刷新执行器。工作目录 ${workdir}。今天日期以运行当日的实际系统时间为准，手册中凡称"今天"即指该日。全程无需向用户提问。严格按以下刷新手册执行增量采集与全部确定性后处理，完成后用一段话总结新增/更新数量与数据文件路径。\n\n---\n\n` +
        text,
      time: refresh.auto.time || '10:00',
      timeZone: refresh.auto.timeZone || 'Asia/Shanghai',
      workdir,
    })
  }
  let entries = []
  try {
    const page = await schedule.list({ limit: 500 })
    entries = (page && page.items) || []
  } catch (err) {
    console.warn('[seckanban] schedule list failed:', err && err.message)
    return
  }
  const ours = entries.filter((e) => e && typeof e.title === 'string' && e.title.startsWith(SCHEDULE_TITLE_PREFIX))
  const byTitle = new Map(ours.map((e) => [e.title, e]))
  for (const [id, w] of wanted) {
    const existing = byTitle.get(w.title)
    if (!existing) {
      try {
        await mkdir(w.workdir, { recursive: true }).catch(() => {})
        await schedule.create(
          {
            title: w.title,
            prompt: w.prompt,
            timing: w.everyHours
              ? { kind: 'every', every_seconds: Math.round(w.everyHours * 3600) }
              : { kind: 'daily', daily: { time: w.time, time_zone: w.timeZone } },
            target: { kind: 'new', create: { cwd: w.workdir } },
          },
          undefined,
          sig(),
        )
      } catch (err) {
        console.warn(`[seckanban] schedule create failed for ${id}:`, err && err.message)
      }
      continue
    }
    const timeDrift = w.everyHours
      ? existing.kind !== 'every' || Number(existing.everySeconds || existing.every_seconds || 0) !== Math.round(w.everyHours * 3600)
      : existing.kind !== 'daily' || (existing.time && existing.time.slice(0, 5) !== w.time)
    const promptDrift = typeof existing.prompt === 'string' && existing.prompt !== w.prompt
    if (timeDrift || promptDrift) {
      try {
        await schedule.edit(
          {
            id: existing.id,
            action: 'update',
            patch: {
              ...(promptDrift ? { prompt: w.prompt } : {}),
              ...(timeDrift
                ? {
                    timing: w.everyHours
                      ? { kind: 'every', every_seconds: Math.round(w.everyHours * 3600) }
                      : { kind: 'daily', daily: { time: w.time, time_zone: w.timeZone } },
                  }
                : {}),
            },
            ...(existing.updatedAt ? { expectedUpdatedAt: existing.updatedAt } : {}),
          },
          undefined,
          sig(),
        )
      } catch (err) {
        console.warn(`[seckanban] schedule edit failed for ${id}:`, err && err.message)
      }
    }
    byTitle.delete(w.title)
  }
  // leftovers in byTitle = schedules whose source is gone/disabled -> delete
  for (const stale of byTitle.values()) {
    try {
      await schedule.edit({ id: stale.id, action: 'delete' }, undefined, sig())
    } catch (err) {
      console.warn(`[seckanban] schedule delete failed for ${stale.title}:`, err && err.message)
    }
  }
}

function sendJson(res, code, body, etag) {
  const text = JSON.stringify(body)
  const headers = {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-cache',
  }
  if (etag) headers.etag = etag
  res.writeHead(code, headers)
  res.end(text)
}

function sourceSummary(item) {
  const manifest = item.manifest
  const base = {
    id: item.id,
    label: (manifest && manifest.label) || { zh: item.id, en: item.id },
    order: manifest ? manifest.order : 999,
    renderer: (manifest && manifest.renderer) || 'builtin:generic',
    views: (manifest && manifest.views) || [],
    refresh: (manifest && manifest.refresh) || null,
    error: item.error,
  }
  if (item.error) return { ...base, status: 'error' }
  return { ...base, status: 'ok' }
}

function runSummary(sourceId) {
  const r = refreshRuns.get(sourceId)
  if (!r) return null
  return { status: r.status, sessionId: r.sessionId || null, startedAt: r.startedAt || null, finishedAt: r.finishedAt || null, lastError: r.lastError || null }
}

/** Read a manifest file directly by id (even if disabled), bypassing loadSources' enabled filter. */
async function readManifestRaw(id) {
  if (!/^[a-z0-9][a-z0-9-]{1,30}$/.test(String(id || ''))) return null
  const file = path.join(SOURCES_DIR, `${id}.json`)
  let manifest
  try {
    manifest = await readJson(file)
  } catch {
    return null
  }
  return manifest ? { id, file, manifest } : null
}

/**
 * Tab lifecycle: hide (enabled=false, manifest kept), restore, delete (manifest
 * file removed only; refresh manual, pipeline scripts and data stay on disk and
 * reappear if the source is re-imported/re-created).
 */
async function manageSource(id, action) {
  const found = await readManifestRaw(id)
  if (!found) return { ok: false, code: 404, error: `no manifest for "${id}"` }
  const run = refreshRuns.get(id)
  if (run && run.status === 'running') return { ok: false, code: 409, error: 'refresh in progress; wait for it to finish' }
  if (action === 'hide' || action === 'restore') {
    const m = found.manifest
    m.enabled = action === 'restore'
    try {
      await writeFile(found.file, JSON.stringify(m, null, 2) + '\n')
    } catch (err) {
      return { ok: false, code: 500, error: `manifest not writable: ${err.message}` }
    }
    syncSchedules().catch((e) => console.warn('[seckanban] schedule sync failed:', e && e.message))
    return { ok: true, id, action, enabled: m.enabled }
  }
  if (action === 'delete') {
    try {
      await rm(found.file, { force: true })
    } catch (err) {
      return { ok: false, code: 500, error: `manifest not removable: ${err.message}` }
    }
    refreshRuns.delete(id)
    importRuns.delete(id)
    const settings = await loadSettings()
    if (settings[id]) {
      delete settings[id]
      await mkdir(STATE_DIR, { recursive: true }).catch(() => {})
      await writeFile(SETTINGS_FILE, JSON.stringify(settings, null, 2) + '\n').catch(() => {})
    }
    syncSchedules().catch((e) => console.warn('[seckanban] schedule sync failed:', e && e.message))
    return { ok: true, id, action, note: 'manifest removed; refresh manual, pipeline and data files kept' }
  }
  return { ok: false, code: 400, error: 'unknown action' }
}

/**
 * Source CRUD (create / read / update / clone / delete).
 * Editing is limited to display + refresh metadata; data pointers and views are
 * validated before writing so the UI can never persist an unrenderable manifest.
 */
const EDITABLE_TOP = ['label', 'order', 'description', 'views', 'refresh', 'enabled', 'tags']
const RESERVED_IDS = new Set(['sources', 'source', 'import', 'imports', 'settings', 'status', 'hidden'])

function sanitizeManifestInput(body, existing) {
  const m = existing ? JSON.parse(JSON.stringify(existing)) : {}
  const warnings = []
  for (const k of EDITABLE_TOP) {
    if (body[k] === undefined) continue
    if (k === 'label') {
      const l = body.label
      if (l && typeof l === 'object' && (typeof l.zh === 'string' || typeof l.en === 'string')) m.label = { ...(m.label || {}), ...l }
      else warnings.push('label ignored: expected {zh?,en?}')
    } else if (k === 'order') {
      const n = Number(body.order)
      if (Number.isFinite(n)) m.order = Math.round(n)
      else warnings.push('order ignored: not a number')
    } else if (k === 'enabled') {
      m.enabled = body.enabled !== false
    } else if (k === 'views') {
      if (Array.isArray(body.views)) m.views = body.views
      else warnings.push('views ignored: expected array')
    } else {
      m[k] = body[k]
    }
  }
  return { m, warnings }
}

/** Write a manifest atomically (tmp + rename) so a crash never leaves half JSON. */
async function writeManifest(file, manifest) {
  await mkdir(path.dirname(file), { recursive: true })
  const tmp = `${file}.tmp-${process.pid}-${Date.now()}`
  await writeFile(tmp, JSON.stringify(manifest, null, 2) + '\n')
  await rename(tmp, file)
}

async function createSource(body) {
  const id = sanitizeId(String(body.id || ''))
  if (!id || id !== String(body.id || '')) return { ok: false, code: 400, error: 'id must be lowercase [a-z0-9-] 2-31 chars' }
  if (RESERVED_IDS.has(id)) return { ok: false, code: 400, error: `id "${id}" is reserved` }
  const file = path.join(SOURCES_DIR, `${id}.json`)
  if (await readJson(file).then((x) => x !== undefined).catch(() => false)) return { ok: false, code: 409, error: `source "${id}" already exists` }
  const { m, warnings } = sanitizeManifestInput(body, null)
  if (!m.label || (!m.label.zh && !m.label.en)) return { ok: false, code: 400, error: 'label.{zh|en} required' }
  m.id = id
  m.order = m.order ?? 99
  m.enabled = m.enabled !== false
  // A brand-new tab starts with one empty data file so it renders its empty state.
  if (!m.data || typeof m.data.file !== 'string' || !m.data.file) {
    const dataFile = path.join(STATE_DIR, 'data', `${id.replace(/-/g, '_')}.json`)
    await mkdir(path.dirname(dataFile), { recursive: true })
    if (!(await readJson(dataFile))) await writeFile(dataFile, JSON.stringify({ items: [], meta: { updated: nowIso(), count: 0 } }, null, 2) + '\n')
    m.data = { file: dataFile, arrayPointer: body.arrayPointer || 'items', updatedField: 'meta.updated', rawMeta: 'meta' }
  }
  if (!Array.isArray(m.views) || m.views.length === 0) {
    m.views = [
      { type: 'kpi', id: 'kpi-main', cards: [{ label: { zh: '总条数', en: 'Items' }, agg: 'count' }] },
      { type: 'table', id: 'table-main', title: { zh: '数据表', en: 'Records' }, columns: [{ field: 'title', label: { zh: '标题', en: 'Title' }, type: 'text' }], searchFields: ['title'] },
    ]
  }
  const problems = validateManifest(m)
  if (problems.length) return { ok: false, code: 422, error: problems.join('; '), problems }
  await writeManifest(file, m)
  syncSchedules().catch((e) => console.warn('[seckanban] schedule sync failed:', e && e.message))
  return { ok: true, id, file, warnings, manifest: m }
}

async function updateSource(id, body) {
  const found = await readManifestRaw(id)
  if (!found) return { ok: false, code: 404, error: `no manifest for "${id}"` }
  const run = refreshRuns.get(id)
  if (run && run.status === 'running') return { ok: false, code: 409, error: 'refresh in progress; wait for it to finish' }
  const { m, warnings } = sanitizeManifestInput(body, found.manifest)
  m.id = id
  if (typeof body.renderer === 'string' && body.renderer !== found.manifest.renderer) warnings.push('renderer is fixed after creation; use import to add a special renderer')
  const problems = validateManifest(m)
  if (problems.length) return { ok: false, code: 422, error: problems.join('; '), problems }
  await writeManifest(found.file, m)
  if (body.settings && typeof body.settings === 'object') {
    const settings = await loadSettings()
    settings[id] = { ...(settings[id] || {}), ...body.settings }
    await mkdir(STATE_DIR, { recursive: true })
    await writeFile(SETTINGS_FILE, JSON.stringify(settings, null, 2) + '\n')
  }
  syncSchedules().catch((e) => console.warn('[seckanban] schedule sync failed:', e && e.message))
  return { ok: true, id, warnings, manifest: m }
}

async function cloneSource(id, body) {
  const found = await readManifestRaw(id)
  if (!found) return { ok: false, code: 404, error: `no manifest for "${id}"` }
  const newId = sanitizeId(String(body.id || `${id}-copy`))
  if (!newId || RESERVED_IDS.has(newId)) return { ok: false, code: 400, error: `invalid id "${body.id || ''}"` }
  const file = path.join(SOURCES_DIR, `${newId}.json`)
  if (await readJson(file).then((x) => x !== undefined).catch(() => false)) return { ok: false, code: 409, error: `source "${newId}" already exists` }
  const m = JSON.parse(JSON.stringify(found.manifest))
  m.id = newId
  m.label = { zh: `${(m.label && (m.label.zh || m.label.en)) || id} 副本`, en: `${(m.label && (m.label.en || m.label.zh)) || id} copy` }
  m.enabled = true
  m.order = (Number(m.order) || 99) + 1
  // Copy the data file so the clone is independent of the original.
  if (m.data && typeof m.data.file === 'string') {
    const srcData = path.resolve(m.data.file)
    const dstData = path.join(STATE_DIR, 'data', `${newId.replace(/-/g, '_')}.json`)
    await mkdir(path.dirname(dstData), { recursive: true })
    try {
      await copyFile(srcData, dstData)
    } catch {
      await writeFile(dstData, JSON.stringify({ items: [], meta: { updated: nowIso(), count: 0 } }, null, 2) + '\n')
    }
    m.data = { ...m.data, file: dstData }
  }
  const problems = validateManifest(m)
  if (problems.length) return { ok: false, code: 422, error: problems.join('; '), problems }
  await writeManifest(file, m)
  syncSchedules().catch((e) => console.warn('[seckanban] schedule sync failed:', e && e.message))
  return { ok: true, id: newId, file, manifest: m }
}

async function readBody(req, limit = 2_000_000) {
  const chunks = []
  let size = 0
  for await (const c of req) {
    size += c.length
    if (size > limit) throw new Error('request body too large')
    chunks.push(c)
  }
  if (!chunks.length) return {}
  return JSON.parse(Buffer.concat(chunks).toString('utf8'))
}

export function apply(ctx) {
  ctxRef = ctx
  const webServer = ctx.webServer
  const router = async (req, res) => {
    const url = new URL(req.url, 'http://localhost')
    const p = url.pathname
    const seg = p.slice(API_PREFIX.length).replace(/^\//, '').split('/')
    try {
      if (req.method === 'GET' && seg[0] === 'sources' && seg.length === 1) {
        const items = await loadSources()
        const settings = await loadSettings()
        const out = []
        for (const item of items) {
          const s = sourceSummary(item)
          s.refreshRun = runSummary(item.id)
          s.settings = settings[item.id] || null
          if (!item.error) {
            const d = await loadSourceData(item.manifest)
            s.dataStatus = d.ok ? 'ready' : d.error
            s.updatedAt = d.ok ? d.updatedAt : null
            s.count = d.ok ? d.records.length : 0
          }
          out.push(s)
        }
        return sendJson(res, 200, { sources: out, generatedAt: nowIso() })
      }
      // ---- source CRUD -------------------------------------------------
      if (seg[0] === 'sources' && seg.length === 1 && req.method === 'POST') {
        const body = await readBody(req)
        const r = await createSource(body)
        return sendJson(res, r.ok ? 200 : r.code || 500, r)
      }
      if (seg[0] === 'sources' && seg[1] === 'all' && req.method === 'GET') {
        // every manifest on disk, enabled or not — the management view needs the full picture
        const names = (await readdir(SOURCES_DIR).catch(() => [])).filter((n) => n.endsWith('.json'))
        const out = []
        for (const n of names) {
          const file = path.join(SOURCES_DIR, n)
          let m = null
          let err = null
          try { m = await readJson(file) } catch (e) { err = String(e.message) }
          const id = (m && m.id) || n.replace(/\.json$/, '')
          let count = null
          let updatedAt = null
          if (m && m.data && m.data.file) {
            const d = await loadSourceData(m).catch(() => ({ ok: false }))
            if (d.ok) { count = d.records.length; updatedAt = d.updatedAt }
          }
          out.push({
            id,
            file: path.relative(PKG_DIR, file),
            order: (m && m.order) ?? 999,
            label: (m && m.label) || null,
            enabled: !m || m.enabled !== false,
            renderer: (m && m.renderer) || 'builtin:generic',
            views: (m && m.views) || [],
            dataFile: (m && m.data && path.relative(PKG_DIR, String(m.data.file))) || null,
            refresh: (m && m.refresh) || null,
            error: err,
            count,
            updatedAt,
            problems: m ? validateManifest({ ...m, id }) : ['unreadable'],
          })
        }
        out.sort((a, b) => a.order - b.order)
        return sendJson(res, 200, { sources: out })
      }
      if (seg[0] === 'sources' && seg[1] === 'reveal' && seg.length === 3 && req.method === 'POST') {
        const id = decodeURIComponent(seg[2])
        const found = await readManifestRaw(id)
        if (!found) return sendJson(res, 404, { error: `no manifest for "${id}"` })
        const dir = path.dirname(found.file)
        try {
          const { execFile } = await import('node:child_process')
          execFile('open', ['-R', found.file], () => {})
        } catch { /* headless: silently ignore */ }
        return sendJson(res, 200, { ok: true, dir, file: found.file })
      }
      if (seg[0] === 'source' && seg.length === 2) {
        const id = decodeURIComponent(seg[1])
        if (req.method === 'GET') {
          const found = await readManifestRaw(id)
          if (!found) return sendJson(res, 404, { error: `no manifest for "${id}"` })
          return sendJson(res, 200, { ok: true, id, manifest: found.manifest, file: path.relative(PKG_DIR, found.file), problems: validateManifest(found.manifest) })
        }
        if (req.method === 'PATCH' || req.method === 'PUT') {
          const body = await readBody(req)
          const r = await updateSource(id, body)
          return sendJson(res, r.ok ? 200 : r.code || 500, r)
        }
        if (req.method === 'DELETE') {
          const r = await manageSource(id, 'delete')
          return sendJson(res, r.ok ? 200 : r.code || 500, r)
        }
        if (req.method === 'POST') {
          const body = await readBody(req)
          if (body && body.action === 'clone') {
            const r = await cloneSource(id, body)
            return sendJson(res, r.ok ? 200 : r.code || 500, r)
          }
          return sendJson(res, 400, { error: 'POST /source/:id expects {action:"clone"}; use PATCH to update' })
        }
      }
      if (req.method === 'GET' && seg[0] === 'sources' && seg[1] === 'hidden') {
        const names = (await readdir(SOURCES_DIR).catch(() => [])).filter((n) => n.endsWith('.json'))
        const out = []
        for (const n of names) {
          let m = null
          try {
            m = await readJson(path.join(SOURCES_DIR, n))
          } catch { /* malformed hidden manifests stay invisible; recoverable via file edit */ }
          if (m && m.enabled === false) out.push({ id: m.id || n.replace(/\.json$/, ''), label: m.label || null, order: m.order ?? 999 })
        }
        out.sort((a, b) => a.order - b.order)
        return sendJson(res, 200, { sources: out })
      }
      if (req.method === 'GET' && seg[0] === 'imports') {
        const list = []
        for (const [id, r] of importRuns) {
          list.push({ id, status: r.status, step: r.status, sessionId: r.sessionId || null, error: r.error || null, draft: r.status === 'ready' ? r.draft : undefined, startedAt: r.startedAt, finishedAt: r.finishedAt })
        }
        return sendJson(res, 200, { imports: list })
      }
      if (seg[0] === 'import' && seg.length >= 2) {
        const id = decodeURIComponent(seg[1])
        if (req.method === 'GET' && seg.length === 2) {
          const r = importRuns.get(id)
          if (!r) return sendJson(res, 404, { error: `no import run "${id}"` })
          return sendJson(res, 200, { id, status: r.status, sessionId: r.sessionId || null, error: r.error || null, draft: r.draft, sessionNote: r.sessionNote || null, startedAt: r.startedAt, finishedAt: r.finishedAt || null })
        }
        if (req.method === 'POST' && seg.length === 3 && (seg[2] === 'adopt' || seg[2] === 'discard')) {
          const r = seg[2] === 'adopt' ? await adoptImport(id) : await discardImport(id)
          const code = r.ok ? 200 : r.code || 500
          return sendJson(res, code, r)
        }
      }
      if (req.method === 'POST' && seg[0] === 'import' && seg.length === 1) {
        const body = await readBody(req)
        const r = await startImport(body)
        return sendJson(res, r.code, r)
      }
      if (req.method === 'POST' && seg[0] === 'settings' && seg.length === 2) {
        const id = decodeURIComponent(seg[1])
        const body = await readBody(req)
        const settings = await loadSettings()
        const cur = settings[id] || {}
        const next = { ...cur }
        if (body.enabled !== undefined) next.enabled = !!body.enabled
        if (body.auto) next.auto = { ...(cur.auto || {}), ...body.auto }
        settings[id] = next
        await mkdir(STATE_DIR, { recursive: true })
        await writeFile(SETTINGS_FILE, JSON.stringify(settings, null, 2) + '\n')
        syncSchedules().catch((e) => console.warn('[seckanban] schedule sync failed:', e && e.message))
        return sendJson(res, 200, { ok: true, settings: next })
      }
      if (seg[0] === 'source' && seg.length === 3) {
        const id = decodeURIComponent(seg[1])
        const what = seg[2]
        if (req.method === 'POST' && what === 'manage') {
          const body = await readBody(req)
          const r = await manageSource(id, String(body.action || ''))
          return sendJson(res, r.ok ? 200 : r.code || 500, r)
        }
        const items = await loadSources()
        const item = items.find((x) => x.id === id)
        if (!item) return sendJson(res, 404, { error: `unknown source "${id}"` })
        if (req.method === 'GET' && what === 'data') {
          if (item.error) return sendJson(res, 500, { error: item.error })
          const d = await loadSourceData(item.manifest)
          if (!d.ok) {
            // Missing/corrupt data file is a *source state*, not a transport error:
            // answer 200 with an empty payload so the UI can show its empty state.
            return sendJson(res, 200, {
              source: sourceSummary(item),
              meta: { updatedAt: null, count: 0, file: d.path, missing: d.error === 'missing', invalid: d.error === 'invalid', detail: d.detail },
              records: [],
            })
          }
          const etag = `"${d.size}-${Math.round(d.mtimeMs)}"`
          if (req.headers['if-none-match'] === etag) {
            res.writeHead(304, { etag })
            return res.end()
          }
          const full = /(?:^|&)full=1/.test(String(req.url || '').split('?')[1] || '')
          return sendJson(res, 200, {
            source: sourceSummary(item),
            meta: { updatedAt: d.updatedAt, count: d.records.length, file: d.path || path.resolve(item.manifest.data.file) },
            records: d.records,
            object: d.object,
            snapshots: full ? d.snapshots : slimSnapshots(d.snapshots),
            rawMeta: item.manifest.data.rawMeta ? pointer(d.raw, item.manifest.data.rawMeta) : undefined,
          }, etag)
        }
        if (req.method === 'POST' && what === 'refresh') {
          const r = await startRefresh(id)
          return sendJson(res, r.code, r.ok ? { ok: true, sessionId: r.sessionId || null } : { ok: false, error: r.error })
        }
        if (req.method === 'GET' && what === 'refresh') {
          return sendJson(res, 200, { id, run: runSummary(id) })
        }
      }
      if (seg[0] === 'status' && req.method === 'GET') {
        const items = await loadSources()
        const sources = []
        for (const item of items) {
          const s = { id: item.id, label: sourceSummary(item).label, error: item.error, refreshRun: runSummary(item.id) }
          if (!item.error) {
            const d = await loadSourceData(item.manifest)
            s.count = d.ok ? d.records.length : 0
            s.updatedAt = d.ok ? d.updatedAt : null
          }
          sources.push(s)
        }
        return sendJson(res, 200, { ok: true, sources })
      }
      return sendJson(res, 404, { error: `no route for ${req.method} ${p}` })
    } catch (err) {
      return sendJson(res, 500, { error: String((err && err.stack) || err) })
    }
  }

  const unregister = webServer.register({ kind: 'prefix', path: API_PREFIX, handler: router })

  // Agent-visible tools (best-effort: registration shape verified at runtime).
  const unregisterTools = []
  const tryTool = (definition) => {
    try {
      const off = ctx.tools.register(definition)
      if (typeof off === 'function') unregisterTools.push(off)
    } catch (err) {
      console.warn(`[seckanban] tool ${definition.name} registration failed (continuing):`, err && err.message)
    }
  }
  tryTool({
    name: 'seckanban_status',
    description:
      'Report SecKanban intelligence sources: each source id, human label, record count, last data update time, in-flight refresh state, and manifest errors. Read-only snapshot of the kanban registry.',
    parameters: {},
    async execute() {
      const items = await loadSources()
      const sources = []
      for (const item of items) {
        const entry = { id: item.id, error: item.error || null, refreshRun: runSummary(item.id) }
        if (!item.error) {
          const d = await loadSourceData(item.manifest)
          entry.label = item.manifest.label
          entry.count = d.ok ? d.records.length : 0
          entry.updatedAt = d.ok ? d.updatedAt : null
        }
        sources.push(entry)
      }
      return { sources, checkedAt: nowIso() }
    },
  })
  tryTool({
    name: 'seckanban_refresh',
    description:
      'Start a SecKanban source refresh: launches a background agent session that follows the source refresh playbook (collection + deterministic post-processing). Returns immediately with the session id; poll seckanban_status for progress. No parameters = list sources that can refresh.',
    parameters: {
      sourceId: { type: 'string', description: 'Source id to refresh, e.g. "bid-news". Omit to list refreshable sources.' },
    },
    async execute(args) {
      if (!args || !args.sourceId) {
        const items = await loadSources()
        return {
          refreshable: items.filter((x) => !x.error && x.manifest.refresh).map((x) => ({ id: x.id, label: x.manifest.label, running: runSummary(x.id)?.status || 'idle' })),
        }
      }
      const r = await startRefresh(String(args.sourceId))
      return r.ok ? { ok: true, started: true, sessionId: r.sessionId || null } : { ok: false, error: r.error }
    },
  })
  tryTool({
    name: 'seckanban_import',
    description:
      'Import a local skill package into SecKanban: unpacks the zip (or uses a directory), runs an analysis agent session that drafts a dashboard manifest + refresh playbook into a pending area. Does NOT activate it; adoption is human-only via the SecKanban UI. Returns the import id to poll GET /seckanban/api/import/<id> or the status in this tool result on next call.',
    parameters: {
      zipPath: { type: 'string', description: 'Absolute path to the skill .zip (mutually exclusive with dirPath)' },
      dirPath: { type: 'string', description: 'Absolute path to an unpacked skill directory containing SKILL.md' },
      id: { type: 'string', description: 'Optional source id (lowercase [a-z0-9-]); derived from the file name when omitted' },
    },
    async execute(args) {
      const r = await startImport(args || {})
      return r.ok ? { ok: true, importId: r.id, status: 'analyzing' } : { ok: false, error: r.error }
    },
  })

  // Boot + periodic schedule reconciliation (source manifests may change on disk).
  let syncTimer
  const bootSync = () => syncSchedules().catch((e) => console.warn('[seckanban] boot schedule sync failed:', e && e.message))
  const t0 = setTimeout(bootSync, 4_000)
  syncTimer = setInterval(bootSync, 10 * 60_000)
  if (syncTimer.unref) syncTimer.unref()

  ctx.effect(() => () => {
    clearTimeout(t0)
    clearInterval(syncTimer)
    try { unregister() } catch {}
    for (const off of unregisterTools) { try { off() } catch {} }
  }, 'seckanban: web routes, tools and schedule-sync teardown')
}
