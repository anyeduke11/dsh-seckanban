// SecKanban tarball smoke test — runs against the EXTRACTED package, not the source tree.
// Checks: host bundle applies and registers the API route + 3 tools; client module loads and
// exposes an apply(); package metadata (version / files / exports / locale / detail docs) is valid.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const PKG = process.argv[2] || '/tmp/sk-pack-test/package'
const results = []
const ok = (name, detail = '') => { results.push(['PASS', name, detail]); }
const fail = (name, err) => { results.push(['FAIL', name, err && err.message ? err.message : String(err)]) }

// ---------------------------------------------------------------- package.json
try {
  const pkg = JSON.parse(fs.readFileSync(path.join(PKG, 'package.json'), 'utf8'))
  assert.equal(pkg.version, '0.0.1')
  assert.equal(pkg.name, '@local/seckanban')
  for (const f of ['index.js', 'client.js', 'icon.svg', 'cordis.patch.yml', 'locale/', 'sources/', 'docs/']) {
    assert.ok(pkg.files.includes(f), `files missing ${f}`)
  }
  assert.equal(pkg.exports['./icon'], './icon.svg')
  assert.ok(pkg.exports['./locale/*.json'])
  assert.equal(pkg.dsh.bundle.patch, './cordis.patch.yml')
  assert.ok(pkg.dsh.client.inject.includes('@deepseek-ai/dsh-client-ui-sidebar'))
  ok('package.json contract', `version=${pkg.version}, files=${pkg.files.length}, exports=${Object.keys(pkg.exports).length}`)
} catch (e) { fail('package.json contract', e) }

// ---------------------------------------------------------------- locale meta + detail docs
try {
  const en = JSON.parse(fs.readFileSync(path.join(PKG, 'locale/en.json'), 'utf8'))
  const zh = JSON.parse(fs.readFileSync(path.join(PKG, 'locale/zh.json'), 'utf8'))
  for (const [tag, m] of [['en', en.meta], ['zh', zh.meta]]) {
    assert.ok(m.title && m.description && m.detail, `${tag} meta incomplete`)
    assert.ok(m.description.length > 120, `${tag} description too short (${m.description.length})`)
    const doc = path.join(PKG, m.detail)
    assert.ok(fs.existsSync(doc), `${tag} detail doc missing: ${m.detail}`)
    const body = fs.readFileSync(doc, 'utf8').trim()
    assert.equal(body.split('\n').length, 1, `${tag} detail doc must be exactly one image line`)
    const img = body.match(/^!\[([^\]]*)\]\(([^)]+)\)$/)
    assert.ok(img, `${tag} detail doc is not a single markdown image line: ${body}`)
    const imgPath = path.join(path.dirname(doc), img[2])
    assert.ok(fs.existsSync(imgPath), `${tag} image missing: ${img[2]}`)
    const svg = fs.readFileSync(imgPath, 'utf8')
    assert.ok(svg.includes('width="640"') && svg.includes('height="300"'), `${tag} svg size attrs missing`)
    assert.ok(svg.includes('viewBox="0 0 640 300"'), `${tag} svg viewBox missing`)
    assert.ok(!/<script|<foreignObject|@font-face|https?:\/\/(?!www\.w3\.org)/i.test(svg), `${tag} svg has forbidden content`)
  }
  assert.notEqual(en.meta.detail, zh.meta.detail, 'en/zh must use separate detail docs')
  ok('locale meta + detail docs', `en=${en.meta.detail}, zh=${zh.meta.detail}`)
} catch (e) { fail('locale meta + detail docs', e) }

// ---------------------------------------------------------------- host bundle (index.js)
try {
  const host = await import(pathToFileURL(path.join(PKG, 'index.js')).href)
  assert.equal(host.name, 'seckanban')
  assert.deepEqual(host.inject, ['webServer', 'tools', 'schedule', 'sessionController'])

  const routes = []
  const tools = []
  const effects = []
  const ctx = {
    webServer: { register: (o) => { routes.push(o); return () => {} } },
    tools: { register: (d) => { tools.push(d); return () => {} } },
    schedule: { create: () => ({ id: 'x' }), list: async () => [], update: async () => {}, delete: async () => {} },
    sessionController: { create: async () => ({ sessionId: 's' }), rename: async () => {}, prompt: async () => {}, state: async () => ({ running: false }), wait: async () => ({ reason: 'idle' }) },
    effect: (fn) => { effects.push(fn) },
  }
  host.apply(ctx)
  assert.equal(routes.length, 1, 'expected exactly one webServer.register')
  assert.equal(routes[0].path, '/seckanban/api')
  assert.equal(typeof routes[0].handler, 'function')
  const names = tools.map((t) => t.name).sort()
  assert.deepEqual(names, ['seckanban_import', 'seckanban_refresh', 'seckanban_status'])
  for (const t of tools) assert.equal(typeof t.execute, 'function', `${t.name} has no execute()`)
  assert.ok(effects.length >= 1, 'no teardown effect registered')

  // exercise the router: GET /seckanban/api/status must answer 200 JSON
  const res = { statusCode: 0, headers: {}, body: '' }
  const setHeader = (k, v) => { res.headers[k.toLowerCase()] = v }
  res.setHeader = setHeader
  res.writeHead = (code) => { res.statusCode = code }
  res.end = (chunk) => { if (chunk) res.body += chunk }
  await routes[0].handler({ method: 'GET', url: '/seckanban/api/status', headers: {} }, res)
  assert.equal(res.statusCode, 200, `status route returned ${res.statusCode}: ${res.body}`)
  const parsed = JSON.parse(res.body)
  assert.ok(parsed && typeof parsed === 'object', 'status route did not return JSON')
  ok('host bundle apply()', `route=${routes[0].path}, tools=${names.join('/')}, status=${res.statusCode}`)
} catch (e) { fail('host bundle apply()', e) }

// ---------------------------------------------------------------- client module (client.js)
try {
  globalThis.window = {
    __ModuleLoader__: {
      load: (spec) => { globalThis.__skClientSpec = spec },
    },
  }
  const React = {
    createElement: (type, props, ...children) => ({ type, props: props || {}, children }),
    useState: (v) => [v, () => {}],
    useEffect: () => {},
    useMemo: () => ({}),
    useRef: () => ({ current: null }),
    useCallback: (f) => f,
    Fragment: 'Fragment',
    Component: class Component { constructor(p) { this.props = p || {}; this.state = {} } setState() {} render() { return null } },
    PureComponent: class PureComponent { constructor(p) { this.props = p || {}; this.state = {} } setState() {} render() { return null } },
  }
  const code = fs.readFileSync(path.join(PKG, 'client.js'), 'utf8')
  const mod = await import('data:text/javascript;base64,' + Buffer.from(code).toString('base64'))
  void mod
  const spec = globalThis.__skClientSpec
  assert.ok(spec, 'client.js did not call __ModuleLoader__.load()')
  assert.equal(spec.id, '@local/seckanban')
  const plugin = spec.factory(() => React)
  assert.equal(typeof plugin.apply, 'function', 'client plugin has no apply()')
  assert.deepEqual(plugin.inject, ['slots'])
  // slot registration
  const regs = []
  const clientCtx = { slots: { register: (r) => { regs.push(r); return () => {} }, inject: (_name, fn) => { fn() } } }
  plugin.apply(clientCtx)
  assert.ok(regs.length >= 2, 'client registered fewer than 2 slots')
  assert.ok(regs.some((r) => r.name === 'sidebar.panellist' && r.id === 'seckanban'), 'sidebar slot missing')
  assert.ok(regs.some((r) => r.name === 'main'), 'main slot missing')
  ok('client module load', `slots=${regs.map((r) => r.name).join('/')}`)
} catch (e) { fail('client module load', e) }

// ---------------------------------------------------------------- manifests
try {
  const dir = path.join(PKG, 'sources')
  const manifests = fs.readdirSync(dir).filter((f) => f.endsWith('.json'))
  assert.equal(manifests.length, 5, `expected 5 manifests, got ${manifests.length}`)
  for (const f of manifests) {
    const m = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'))
    assert.ok(m.id && m.label && m.views && m.views.length, `${f}: incomplete manifest`)
    const pf = m.refresh && m.refresh.promptFile
    if (pf) assert.ok(fs.existsSync(path.join(PKG, pf)), `${f}: promptFile missing ${pf}`)
  }
  ok('source manifests', `${manifests.join(', ')}`)
} catch (e) { fail('source manifests', e) }

// ---------------------------------------------------------------- summary
let failed = 0
for (const [s, n, d] of results) {
  if (s === 'FAIL') failed++
  console.log(`${s}  ${n}${d ? '  — ' + d : ''}`)
}
console.log(failed ? `\n${failed} check(s) FAILED` : '\nall checks passed')
process.exit(failed ? 1 : 0)
