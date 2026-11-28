/* SecKanban client: sidebar entry + main panel + generic view engine +
 * refresh orchestration + skill import wizard + per-source settings.
 * Plain JS (no build step): React.createElement only, same-origin fetch to the
 * host webServer routes. Colors limited to --dsw-alias-* tokens (auto light/dark).
 *
 * UI v4 redesign: one icon set, one button system, layered masthead +
 * context strip, record detail drawer, chart/table cross-filtering, unified
 * overlays and composed empty/loading states. All behaviors and storage keys
 * are backward compatible with v3.
 */
window.__ModuleLoader__.load({
  id: '@local/seckanban',
  factory(require) {
    const React = require('react')
    const h = React.createElement

    // ---------------------------------------------------------------- helpers
    const LANG = (navigator.language || 'zh-CN').toLowerCase().startsWith('zh') ? 'zh' : 'en'
    const pick = (x) => (x == null ? '' : typeof x === 'string' ? x : x[LANG] || x.zh || x.en || '')
    const T = {
      refresh: { zh: '刷新', en: 'Refresh' },
      refreshing: { zh: '采集中…', en: 'collecting…' },
      refreshStarted: { zh: '已启动后台采集会话，完成后自动更新', en: 'Background collection started; board updates when done' },
      refreshBlocked: { zh: '后台会话在等待人工输入，请到会话列表处理', en: 'Background session awaits human input — check the session list' },
      sessionHint: { zh: '后台会话', en: 'session' },
      copySid: { zh: '复制会话ID', en: 'copy session id' },
      copied: { zh: '已复制', en: 'copied' },
      importSkill: { zh: '导入 Skill', en: 'Import skill' },
      configure: { zh: '配置看板', en: 'Configure views' },
      manageSources: { zh: '管理数据源', en: 'Manage sources' },
      mgrTitle: { zh: '数据源管理', en: 'Source management' },
      mgrNew: { zh: '新建数据源', en: 'New source' },
      mgrEdit: { zh: '编辑', en: 'Edit' },
      mgrClone: { zh: '复制', en: 'Duplicate' },
      mgrDelete: { zh: '删除', en: 'Delete' },
      mgrSave: { zh: '保存', en: 'Save' },
      mgrCancel: { zh: '取消', en: 'Cancel' },
      mgrId: { zh: 'ID（小写字母/数字/连字符，创建后不可改）', en: 'ID (lowercase, fixed after creation)' },
      mgrLabelZh: { zh: '中文名称', en: 'Label (zh)' },
      mgrLabelEn: { zh: '英文名称', en: 'Label (en)' },
      mgrOrder: { zh: '排序（小的在前）', en: 'Order (ascending)' },
      mgrViews: { zh: '视图（JSON）', en: 'Views (JSON)' },
      mgrViewsHint: { zh: '直接编辑视图定义，保存时会校验类型与必填字段', en: 'Edit view definitions directly; types and required fields are validated on save' },
      mgrDataFile: { zh: '数据文件', en: 'Data file' },
      mgrNoProblems: { zh: '配置有效', en: 'Valid' },
      mgrConfirmDelete: { zh: '删除后该 Tab 消失，采集脚本与数据文件保留。确定删除？', en: 'The tab disappears; pipelines and data files stay on disk. Delete?' },
      mgrRefreshNow: { zh: '立即刷新', en: 'Refresh now' },
      mgrOpenFolder: { zh: '打开所在目录', en: 'Reveal in Finder' },
      mgrSaved: { zh: '已保存', en: 'Saved' },
      mgrEmpty: { zh: '还没有数据源，点「新建数据源」或「导入 Skill」开始', en: 'No sources yet — create one or import a skill' },
      mgrJsonError: { zh: '视图 JSON 解析失败', en: 'Views JSON is invalid' },
      mgrStatusOff: { zh: '已停用', en: 'hidden' },
      updated: { zh: '更新', en: 'Updated' },
      records: { zh: '条', en: 'records' },
      search: { zh: '搜索', en: 'Search' },
      csv: { zh: '导出CSV', en: 'Export CSV' },
      cols: { zh: '列', en: 'Columns' },
      colsAll: { zh: '全部列', en: 'All columns' },
      loading: { zh: '加载中…', en: 'Loading…' },
      noData: { zh: '数据文件缺失：等待该 skill 产出数据后点刷新。', en: 'Data file missing: run the source skill, then refresh.' },
      noSources: { zh: '还没有启用的源：点「导入 Skill」或放 manifest 到 sources/ 目录。', en: 'No enabled sources yet: use Import skill, or drop a manifest into sources/.' },
      emptyView: { zh: '该视图无匹配数据', en: 'No data for this view' },
      dateFrom: { zh: '起', en: 'From' },
      dateTo: { zh: '止', en: 'To' },
      clear: { zh: '清除筛选', en: 'Clear' },
      emptyFilter: { zh: '无匹配行，调整筛选或日期试试。', en: 'No matching rows — adjust filters or date range.' },
      pocOpen: { zh: '查看 PoC/EXP', en: 'View PoC/EXP' },
      pocTitle: { zh: 'PoC / EXP 详情', en: 'PoC / EXP details' },
      errorLoad: { zh: '该源加载失败', en: 'Source failed to load' },
      retry: { zh: '重试', en: 'Retry' },
      viewError: { zh: '该视图渲染出错', en: 'This view failed to render' },
      unsupportedView: { zh: '暂不支持的视图类型', en: 'Unsupported view type' },
      prev: { zh: '上一页', en: 'Prev' },
      next: { zh: '下一页', en: 'Next' },
      autoTitle: { zh: '自动刷新（每日）', en: 'Daily auto refresh' },
      autoOn: { zh: '启用', en: 'Enabled' },
      autoAt: { zh: '时间', en: 'At' },
      save: { zh: '保存', en: 'Save' },
      saved: { zh: '已保存并同步计划任务', en: 'Saved; schedule reconciled' },
      viewsNote: { zh: '视图选择存于本浏览器；自动刷新设置存于插件侧。', en: 'View selection lives in this browser; auto-refresh settings persist host-side.' },
      manageTitle: { zh: '源管理', en: 'Source management' },
      hideTab: { zh: '隐藏此 Tab', en: 'Hide this tab' },
      hiddenTitle: { zh: '已隐藏的源', en: 'Hidden sources' },
      noHidden: { zh: '无', en: 'None' },
      restore: { zh: '恢复', en: 'Restore' },
      remove: { zh: '删除', en: 'Delete' },
      confirmRemove: { zh: '确认删除配置？', en: 'Confirm delete?' },
      manageNote: { zh: '删除仅移除 manifest（每日任务同步退订）；刷新手册、管线脚本与数据文件保留。', en: 'Delete removes the manifest only (daily task unsubscribes); refresh manual, pipeline scripts and data files are kept.' },
      importTitle: { zh: '导入 Skill 到看板', en: 'Import a skill as a board source' },
      importPath: { zh: 'skill 包路径（.zip 绝对路径，或含 SKILL.md 的目录）', en: 'Skill package path (.zip file or a directory with SKILL.md)' },
      importId: { zh: '源 ID（可选，小写字母数字-）', en: 'Source id (optional, lowercase [a-z0-9-])' },
      importStart: { zh: '开始导入', en: 'Start import' },
      importUnpack: { zh: '解包中…', en: 'unpacking…' },
      importAnalyze: { zh: '后台分析会话进行中（读 SKILL.md → 生成看板草稿）…', en: 'Analysis session running (reads SKILL.md → drafts a dashboard)…' },
      importReady: { zh: '草稿已生成，检查后启用：', en: 'Draft ready. Review, then adopt:' },
      importFailed: { zh: '导入失败', en: 'Import failed' },
      importAdopt: { zh: '启用该源', en: 'Adopt source' },
      importDiscard: { zh: '丢弃草稿', en: 'Discard' },
      importDraftData: { zh: '数据文件', en: 'Data file' },
      importDraftExists: { zh: '存在', en: 'exists' },
      importDraftMissing: { zh: '不存在（可先跑一次刷新）', en: 'missing (run a refresh first)' },
      importDraftViews: { zh: '视图', en: 'views' },
      importClose: { zh: '关闭', en: 'Close' },
      open: { zh: '原文', en: 'Open' },
      peak: { zh: '峰值', en: 'peak' },
      severityMix: { zh: '漏洞级别分布', en: 'Severity mix' },
      snapshotLabel: { zh: '数据快照', en: 'Snapshot' },
      // v4 additions
      detailTitle: { zh: '记录详情', en: 'Record detail' },
      copyJson: { zh: '复制 JSON', en: 'Copy JSON' },
      copiedJson: { zh: '已复制到剪贴板', en: 'Copied to clipboard' },
      moreFields: { zh: '其他字段', en: 'Other fields' },
      justNow: { zh: '刚刚', en: 'just now' },
      minAgo: { zh: '分钟前', en: 'min ago' },
      hourAgo: { zh: '小时前', en: 'h ago' },
      dayAgo: { zh: '天前', en: 'd ago' },
      sevFilter: { zh: '级别', en: 'Severity' },
      prodFilter: { zh: '产品', en: 'Product' },
      openTabHint: { zh: '点击查看', en: 'Open tab' },
      emptyNoDataTitle: { zh: '暂无数据', en: 'No data yet' },
      emptyNoDataHint: { zh: '运行一次刷新后，该源的数据会出现在这里。', en: 'Run a refresh and the data will appear here.' },
      emptyFilterTitle: { zh: '没有匹配的记录', en: 'No matching records' },
      stepPath: { zh: '路径', en: 'Path' },
      stepAnalyze: { zh: '分析', en: 'Analyze' },
      stepReview: { zh: '确认', en: 'Review' },
    }
    const tt = (k) => pick(T[k])
    const DAY_MS = 86400000
    const fmtDate = (s) => {
      if (!s) return ''
      const str = String(s)
      const m = str.match(/^(\d{4})-(\d{2})-(\d{2})/)
      return m ? str.slice(0, 10) : str
    }
    const parseDay = (s) => {
      if (!s) return null
      const str = String(s)
      const m = str.match(/^(\d{4})-?(\d{2})-?(\d{2})(?!\d)/)
      if (m) return Date.UTC(+m[1], +m[2] - 1, +m[3])
      const t = Date.parse(str)
      return Number.isFinite(t) ? Math.floor(t / DAY_MS) * DAY_MS : null
    }
    const dayStr = (ms) => new Date(ms).toISOString().slice(0, 10)
    const num = (v) => {
      if (v == null || v === '') return null
      const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/,/g, ''))
      return Number.isFinite(n) ? n : null
    }
    const fmtNum = (v, digits) => (v == null ? '' : Number(v).toLocaleString(LANG === 'zh' ? 'zh-CN' : 'en-US', { maximumFractionDigits: digits == null ? 1 : digits }))
    const isBlank = (v) => v == null || v === ''
    /** "3 小时前" style relative time; falls back to the raw string. */
    function relTime(s) {
      if (!s) return ''
      const t = Date.parse(String(s).includes('T') ? s : String(s).replace(' ', 'T'))
      if (!Number.isFinite(t)) return fmtDate(s)
      const diff = Date.now() - t
      if (diff < 90 * 1000) return tt('justNow')
      const mins = Math.round(diff / 60000)
      if (mins < 60) return `${mins} ${tt('minAgo')}`
      const hours = Math.round(mins / 60)
      if (hours < 36) return `${hours} ${tt('hourAgo')}`
      const days = Math.round(hours / 24)
      if (days < 30) return `${days} ${tt('dayAgo')}`
      return fmtDate(s)
    }
    // Sort accessor by column type; anything unparseable sinks as blank (blanks always last).
    const sortKey = (col, rec) => {
      const v = rec[col.field]
      if (col.type === 'money') return num(v)
      if (col.type === 'date') return parseDay(v)
      return v
    }
    const cmpVal = (a, b, dir) => {
      const ab = a == null || a === '', bb = b == null || b === ''
      if (ab && bb) return 0
      if (ab) return 1
      if (bb) return -1
      let r
      if (typeof a === 'number' && typeof b === 'number') r = a - b
      else r = String(a).localeCompare(String(b), 'zh-Hans-CN')
      return dir === 'asc' ? r : -r
    }

    // ------------------------------------------------------------------ tokens
    const C = {
      base: 'var(--dsw-alias-bg-base)',
      layer1: 'var(--dsw-alias-bg-layer-1)',
      layer2: 'var(--dsw-alias-bg-layer-2)',
      overlay: 'var(--dsw-alias-bg-overlay)',
      border1: 'var(--dsw-alias-border-l1)',
      border2: 'var(--dsw-alias-border-l2)',
      brand: 'var(--dsw-alias-brand-primary)',
      text: 'var(--dsw-alias-label-primary)',
      text2: 'var(--dsw-alias-label-secondary)',
      error: 'var(--dsw-alias-state-error-primary)',
      success: 'var(--dsw-alias-state-success-primary)',
      warn: 'var(--dsw-alias-state-warn-primary)',
      idle: 'var(--dsw-alias-state-idle-primary)',
    }
    const mix = (pct, col, over = 'transparent') => `color-mix(in srgb, ${col} ${pct}%, ${over})`
    const card = { background: C.layer1, border: `1px solid ${C.border1}`, borderRadius: 8 }
    const mono = { fontVariantNumeric: 'tabular-nums' }

    // ------------------------------------------------------------ ui stylesheet
    // Injected once per page: keyframes, focus rings, scrollbar hiding, reduced motion.
    function useUiStyles() {
      React.useEffect(() => {
        if (document.getElementById('seckanban-ui')) return
        const st = document.createElement('style')
        st.id = 'seckanban-ui'
        st.textContent = [
          '@keyframes skpulse{0%,100%{opacity:.35}50%{opacity:1}}',
          '@keyframes skspin{to{transform:rotate(360deg)}}',
          '@keyframes skpop{from{opacity:0;transform:translateY(6px) scale(.985)}to{opacity:1;transform:none}}',
          '@keyframes skslide{from{transform:translateX(26px);opacity:0}to{transform:none;opacity:1}}',
          '@keyframes skshimmer{0%{opacity:.55}50%{opacity:1}100%{opacity:.55}}',
          '.sk-focus:focus-visible{outline:2px solid var(--dsw-alias-brand-primary);outline-offset:1px}',
          '.sk-noscroll{scrollbar-width:none;-ms-overflow-style:none}.sk-noscroll::-webkit-scrollbar{display:none}',
          '@media (prefers-reduced-motion: reduce){[class*="sk-"],.sk-anim *{animation:none!important;transition:none!important}}',
        ].join('\n')
        document.head.appendChild(st)
      }, [])
    }

    // ------------------------------------------------------------------- icons
    // One 24px stroke grid for every glyph in the panel; no text/emoji icons.
    const P = (d, extra) => Object.assign(h('path', { d }), extra || {})
    const IC = {
      shield: h('g', null, P('M12 2.8 4.8 5.4v6c0 4.5 3 8 7.2 9.7 4.2-1.7 7.2-5.2 7.2-9.7v-6Z')),
      shieldGrid: h('g', null,
        P('M12 2.8 4.8 5.4v6c0 4.5 3 8 7.2 9.7 4.2-1.7 7.2-5.2 7.2-9.7v-6Z'),
        P('M8.4 6.8h7.2'), P('M9.6 10.2v6.4'), P('M14.4 10.2v4.4')),
      refresh: h('g', null, P('M20.2 12a8.2 8.2 0 1 1-2.4-5.8'), P('M20.4 3.6v3.6h-3.6')),
      plus: h('g', null, P('M12 5.5v13'), P('M5.5 12h13')),
      sliders: h('g', null,
        P('M4 7h8'), P('M16.5 7H20'), P('M4 12h3'), P('M11.5 12H20'), P('M4 17h10'), P('M18.5 17H20'),
        h('circle', { cx: 14, cy: 7, r: 2 }), h('circle', { cx: 9, cy: 12, r: 2 }), h('circle', { cx: 16, cy: 17, r: 2 })),
      table: h('g', null, h('rect', { x: 3.5, y: 4.5, width: 17, height: 15, rx: 2 }), P('M3.5 9.5h17'), P('M9.5 9.5v10'), P('M9.5 14.5h11')),
      search: h('g', null, h('circle', { cx: 11, cy: 11, r: 6.5 }), P('m16 16 4.2 4.2')),
      x: h('g', null, P('M6.5 6.5l11 11'), P('M17.5 6.5l-11 11')),
      chevronDown: h('g', null, P('m6.5 9.5 5.5 5.5 5.5-5.5')),
      chevronUp: h('g', null, P('m6.5 14.5 5.5-5.5 5.5 5.5')),
      chevronLeft: h('g', null, P('m9.5 6.5-5.5 5.5 5.5 5.5')),
      chevronRight: h('g', null, P('m14.5 6.5 5.5 5.5-5.5 5.5')),
      external: h('g', null, P('M13.5 4.5H19.5V10.5'), P('M19.2 4.8 11.5 12.5'), P('M17.5 13.5v5a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 4.5 18.5v-10A1.5 1.5 0 0 1 6 7h5')),
      download: h('g', null, P('M12 4v10.5'), P('m7.5 11.5 4.5 4.5 4.5-4.5'), P('M4.5 19.5h15')),
      copy: h('g', null, h('rect', { x: 9, y: 9, width: 11, height: 11, rx: 2 }), P('M5.5 15H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v.5')),
      braces: h('g', null, P('M8.5 4c-2 0-3 1-3 3v2.2C5.5 10.7 4.6 11.6 3 12c1.6.4 2.5 1.3 2.5 2.8V17c0 2 1 3 3 3'), P('M15.5 4c2 0 3 1 3 3v2.2c0 1.5.9 2.4 2.5 2.8-1.6.4-2.5 1.3-2.5 2.8V17c0 2-1 3-3 3')),
      check: h('g', null, P('m5 12.5 4.5 4.5L19 7.5')),
      alert: h('g', null, P('M12 3.6 2.9 19.4h18.2Z'), P('M12 9.8v4'), P('M12 16.6h.01')),
      clock: h('g', null, h('circle', { cx: 12, cy: 12, r: 8.2 }), P('M12 7.4V12l2.8 1.8')),
      history: h('g', null, P('M3.5 12a8.5 8.5 0 1 1 2.6 6.1'), P('M3.5 12.2V8M3.5 12h4.2'), P('M12 8.2v4.2l2.8 1.7')),
      folder: h('g', null, P('M3.5 6.8a2 2 0 0 1 2-2h4.1l2 2.4h6.9a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2Z')),
      trash: h('g', null, P('M4.5 6.5h15'), P('M9.5 6.5V5.2A1.7 1.7 0 0 1 11.2 3.5h1.6a1.7 1.7 0 0 1 1.7 1.7v1.3'), P('M6.5 6.5 7.4 19a1.8 1.8 0 0 0 1.8 1.7h5.6A1.8 1.8 0 0 0 16.6 19l.9-12.5')),
      pencil: h('g', null, P('M4.5 19.5l.9-3.9L16.6 4.4a2 2 0 0 1 2.9 2.9L8.3 18.5l-3.8 1Z'), P('m14.2 6.8 2.9 2.9')),
      zap: h('g', null, P('M13.2 2.8 5 13.4h5.8L9.8 21.2 18.5 10.6h-5.6Z')),
      database: h('g', null, h('ellipse', { cx: 12, cy: 5.6, rx: 7.8, ry: 2.7 }), P('M4.2 5.6v12.8c0 1.5 3.5 2.7 7.8 2.7s7.8-1.2 7.8-2.7V5.6'), P('M4.2 12c0 1.5 3.5 2.7 7.8 2.7s7.8-1.2 7.8-2.7')),
      inbox: h('g', null, P('M4 13.2h4.1l1.8 2.8h4.2l1.8-2.8H20'), P('M5.2 5.5h13.6l1.7 7.7v4.8a2 2 0 0 1-2 2H5.5a2 2 0 0 1-2-2v-4.8Z')),
      file: h('g', null, P('M6.2 3.5h7.6l4 4v12a1.3 1.3 0 0 1-1.3 1.3H6.2a1.3 1.3 0 0 1-1.3-1.3V4.8a1.3 1.3 0 0 1 1.3-1.3Z'), P('M13.6 3.8v4h4')),
      activity: h('g', null, P('M3 12.5h3.6L9.6 5l4.6 14 3-6.5H21')),
      filter: h('g', null, P('M4 5.5h16l-6.3 7v5.7l-3.4 1.8v-7.5Z')),
      columns: h('g', null, h('rect', { x: 3.5, y: 4.5, width: 17, height: 15, rx: 2 }), P('M9.2 4.5v15'), P('M14.8 4.5v15')),
      key: h('g', null, h('circle', { cx: 7.8, cy: 15.8, r: 4.1 }), P('m10.8 12.8 8-8'), P('m15 8.6 3.2 3.2')),
      globe: h('g', null, h('circle', { cx: 12, cy: 12, r: 8.4 }), P('M3.6 12h16.8'), P('M12 3.6c2.6 2.3 3.9 5.1 3.9 8.4s-1.3 6.1-3.9 8.4c-2.6-2.3-3.9-5.1-3.9-8.4s1.3-6.1 3.9-8.4Z')),
      hash: h('g', null, P('M5 9.2h14'), P('M5 14.8h14'), P('M9.8 4.2 7.9 19.8'), P('M16.1 4.2l-1.9 15.6')),
      mail: h('g', null, h('rect', { x: 3.5, y: 5, width: 17, height: 14, rx: 2 }), P('m4.5 6.8 7.5 5.7 7.5-5.7')),
      lock: h('g', null, h('rect', { x: 5, y: 10.5, width: 14, height: 9.5, rx: 2 }), P('M8.2 10.5V8.2a3.8 3.8 0 0 1 7.6 0v2.3')),
      chat: h('g', null, P('M20.5 11.6a8.4 8.4 0 0 1-12.2 7.5L3.8 20.2l1-4.3a8.4 8.4 0 1 1 15.7-4.3Z')),
      eye: h('g', null, P('M2.6 12S6.2 5.8 12 5.8 21.4 12 21.4 12 17.8 18.2 12 18.2 2.6 12 2.6 12Z'), h('circle', { cx: 12, cy: 12, r: 2.9 })),
      eyeOff: h('g', null, P('M4 4.5 19.5 20'), P('M9.6 6.2A9.4 9.4 0 0 1 12 5.8c5.8 0 9.4 6.2 9.4 6.2a17 17 0 0 1-3.3 4.1'), P('M6.5 7.7C4.2 9.4 2.6 12 2.6 12s3.6 6.2 9.4 6.2c1 0 2-.2 2.9-.5'), P('M10.2 10.4a2.9 2.9 0 0 0 3.9 3.9')),
      arrowUp: h('g', null, P('M12 19V5'), P('m6.5 10.5 5.5-5.5 5.5 5.5')),
      arrowDown: h('g', null, P('M12 5v14'), P('m6.5 13.5 5.5 5.5 5.5-5.5')),
      arrowRight: h('g', null, P('M4.5 12h14.5'), P('m13.5 6.5 5.5 5.5-5.5 5.5')),
      sortDesc: h('g', null, P('M8 5.5v13'), P('m4.5 15 3.5 3.5 3.5-3.5'), P('M16 6.5h4'), P('M16 10.5h3'), P('M16 14.5h2')),
      sortAsc: h('g', null, P('M8 18.5v-13'), P('m4.5 9 3.5-3.5L11.5 9'), P('M16 6.5h4'), P('M16 10.5h3'), P('M16 14.5h2')),
    }
    function Icon({ name, size = 15, stroke = 1.7, style }) {
      const body = IC[name]
      if (!body) return null
      return h('svg', {
        width: size, height: size, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
        strokeWidth: stroke, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true, style,
      }, body)
    }

    // ---------------------------------------------------------------- controls
    // Unified button: kind ghost | soft | primary | danger | icon.
    function Btn({ kind = 'ghost', icon, children, title, onClick, disabled, busy, active, style, square }) {
      const [hov, setHov] = React.useState(false)
      const [press, setPress] = React.useState(false)
      const base = {
        display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 5,
        borderRadius: square ? 7 : 6, fontSize: FS.md, fontFamily: 'inherit',
        cursor: disabled ? 'not-allowed' : 'pointer', border: '1px solid transparent',
        background: 'transparent', color: C.text2, padding: kind === 'icon' ? 4 : '3px 10px',
        transition: 'background .14s, color .14s, border-color .14s, transform .1s',
        transform: press && !disabled ? 'scale(.97)' : 'none',
        whiteSpace: 'nowrap', userSelect: 'none', lineHeight: '18px', minWidth: 0,
      }
      if (kind === 'soft') Object.assign(base, { background: C.layer2, color: C.text, borderColor: C.border1 })
      if (kind === 'primary') Object.assign(base, { background: C.brand, borderColor: C.brand, color: C.base, fontWeight: 600 })
      if (kind === 'danger') Object.assign(base, { color: C.error, borderColor: mix(30, C.error) })
      if (kind === 'icon') Object.assign(base, { color: C.text2, width: 26, height: 26, padding: 0 })
      if (active && kind !== 'primary') Object.assign(base, { color: C.brand, borderColor: mix(40, C.brand), background: mix(9, C.brand) })
      if (!disabled && hov) {
        if (kind === 'ghost' || kind === 'icon') base.background = C.layer2
        else if (kind === 'soft') base.borderColor = C.border2
        else if (kind === 'primary') base.opacity = 0.9
        else if (kind === 'danger') base.background = mix(10, C.error)
      }
      if (disabled) Object.assign(base, { opacity: 0.45 })
      return h('button', {
        type: 'button', className: 'sk-focus', title, 'aria-label': title, disabled: !!disabled,
        onClick: disabled || busy ? undefined : onClick,
        onMouseEnter: () => setHov(true), onMouseLeave: () => { setHov(false); setPress(false) },
        onMouseDown: () => setPress(true), onMouseUp: () => setPress(false),
        style: { ...base, ...style },
      },
        icon ? h(Icon, { name: icon, size: kind === 'icon' ? 15 : 14, style: busy ? { animation: 'skspin .9s linear infinite' } : undefined }) : null,
        children || null)
    }
    /** Accessible switch (role="switch") used for settings toggles. */
    function Switch({ checked, onChange, disabled, label }) {
      const [hov, setHov] = React.useState(false)
      const w = 30
      return h('button', {
        type: 'button', role: 'switch', 'aria-checked': !!checked, 'aria-label': label, className: 'sk-focus',
        disabled: !!disabled, onClick: () => !disabled && onChange(!checked),
        onMouseEnter: () => setHov(true), onMouseLeave: () => setHov(false),
        style: {
          width: w, height: 17, borderRadius: 9, position: 'relative', flexShrink: 0, cursor: disabled ? 'not-allowed' : 'pointer', padding: 0,
          border: `1px solid ${checked ? C.brand : C.border2}`, background: checked ? C.brand : C.layer2,
          transition: 'background .15s, border-color .15s', opacity: disabled ? 0.45 : hov && !checked ? 0.85 : 1,
        },
      },
        h('span', { style: { position: 'absolute', top: 2, left: checked ? w - 13 : 2, width: 11, height: 11, borderRadius: '50%', background: checked ? C.layer1 : C.text2, transition: 'left .15s ease' } }))
    }

    // Compact segmented control (source tabs, page tabs, filter groups, snapshot picker).
    function Seg({ items, value, onChange, size }) {
      const fs = size === 'sm' ? FS.xs : FS.md
      return h('div', {
        className: 'sk-noscroll',
        style: {
          display: 'inline-flex', gap: 2, padding: 2, background: C.layer2, border: `1px solid ${C.border1}`,
          borderRadius: 8, maxWidth: '100%', overflowX: 'auto', flexShrink: 1, minWidth: 0,
        },
      },
        ...items.map((it) => {
          const on = it.value === value
          return h('button', {
            key: String(it.value), type: 'button', className: 'sk-focus', title: it.title || undefined,
            onClick: () => onChange(it.value),
            style: {
              display: 'inline-flex', alignItems: 'center', gap: 4, border: 'none', borderRadius: 6, padding: size === 'sm' ? '2px 8px' : '3px 10px',
              fontSize: fs, fontFamily: 'inherit', cursor: 'pointer', background: on ? C.layer1 : 'transparent',
              color: on ? (it.tone || C.text) : C.text2, fontWeight: on ? 600 : 400,
              whiteSpace: 'nowrap', boxShadow: on ? `inset 0 0 0 1px ${it.tone ? mix(34, it.tone) : C.border2}` : 'none',
              transition: 'background .12s, color .12s', flexShrink: 0,
            },
          },
            it.icon ? h(Icon, { name: it.icon, size: fs + 1 }) : null,
            it.label,
            it.count != null ? h('span', { style: { ...mono, marginLeft: 1, color: on ? C.text2 : 'inherit', opacity: 0.75 } }, String(it.count)) : null,
            it.error ? h(Icon, { name: 'alert', size: 12, style: { color: C.error } }) : null)
        }))
    }

    // Section card: uniform header (title + hint + right/tools) and body.
    function Section({ title, hint, icon, right, tools, children, pad, style }) {
      return h('section', {
        style: { background: C.layer1, border: `1px solid ${C.border1}`, borderRadius: 8, display: 'flex', flexDirection: 'column', minWidth: 0, ...style },
      },
        title ? h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, padding: '8px 12px', borderBottom: `1px solid ${C.border1}`, minHeight: 36, flexWrap: 'wrap' } },
          icon ? h(Icon, { name: icon, size: 14, style: { color: C.text2, flexShrink: 0 } }) : null,
          h('span', { style: F.title }, title),
          hint ? h('span', { style: F.sub }, hint) : null,
          h('span', { style: { flex: 1 } }),
          right || null,
          tools || null) : null,
        h('div', { style: { padding: pad == null ? '10px 12px' : pad, minWidth: 0, flex: 1 } }, children))
    }

    // Semantic colors only; unknown values get null → neutral token pill (never hardcoded hues).
    const badgeColor = (type, value) => {
      const v = String(value || '')
      if (type === 'sev') {
        if (/严重|critical/i.test(v)) return C.error
        if (/高|high/i.test(v)) return C.warn
        if (/中|medium/i.test(v)) return C.brand
        if (/低|low/i.test(v)) return C.idle
        return null
      }
      if (type === 'lifecycle') {
        if (v === 'active') return C.success
        if (v === 'closed_pending') return C.warn
        if (v === 'stale' || v === 'archived') return C.idle
        return null
      }
      if (type === 'status') {
        if (v.startsWith('已截止') || v.startsWith('流标') || v.startsWith('废标') || v.startsWith('终止')) return C.idle
        if (v.includes('中标') || v.includes('成交') || v.includes('入围') || v.includes('中选') || v.includes('公示')) return C.success
        if (v.includes('征集') || v.includes('招标中')) return C.brand
        if (v.includes('评审') || v.includes('候选')) return C.warn
        return null
      }
      if (type === 'verify') {
        if (v.startsWith('✅')) return C.success
        if (v.startsWith('❌')) return C.error
        return C.warn
      }
      return null
    }
    const stripMark = (v) => String(v).replace(/^[✅❌⏱]/u, '').trim()

    // ------------------------------------------------------------- small parts
    function Badge({ type, value, tone }) {
      if (isBlank(value)) return null
      const col = tone || badgeColor(type, value)
      const label = type === 'verify' ? stripMark(value) : String(value)
      return h('span', {
        style: {
          display: 'inline-block', padding: '0 6px', borderRadius: 5, fontSize: FS.xs, lineHeight: '16px',
          color: col || C.text2, background: col ? mix(10, col) : C.layer2,
          border: `1px solid ${col ? mix(34, col) : C.border1}`,
          whiteSpace: 'nowrap', fontWeight: 500,
        },
      }, label)
    }
    function Text({ children, title }) {
      return h('span', { style: { display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }, title: title || String(children || '') }, children)
    }
    function Cell({ col, rec, onPoc }) {
      const v = rec[col.field]
      switch (col.type) {
        case 'url':
          return v ? h('a', {
            href: String(v), target: '_blank', rel: 'noreferrer noopener', title: String(v),
            style: { display: 'inline-flex', alignItems: 'center', gap: 3, color: C.brand, fontSize: FS.xs, textDecoration: 'none', border: `1px solid ${mix(28, C.brand)}`, borderRadius: 5, padding: '0 6px', lineHeight: '16px', fontWeight: 500 },
          }, tt('open'), h(Icon, { name: 'external', size: 10, stroke: 2 })) : dash()
        case 'date': return isBlank(v) ? dash() : h('span', { style: { ...mono, fontSize: FS.md, color: C.text2, whiteSpace: 'nowrap' } }, fmtDate(v))
        case 'money': {
          const n = num(v)
          if (n != null) return h('span', { style: { ...mono, fontSize: FS.md } }, fmtNum(n))
          return isBlank(v) ? null : h(Text, { children: String(v), title: String(v) }) // "未公开" etc. as plain text
        }
        case 'badge': case 'status': case 'lifecycle': case 'sev': case 'verify': return h(Badge, { type: col.type, value: v })
        case 'tags': {
          const arr = Array.isArray(v) ? v : (v == null || v === '' ? [] : [String(v)])
          if (!arr.length) return h('span', { style: { color: C.text2 } }, '—')
          return h('span', { style: { display: 'inline-flex', gap: 3, flexWrap: 'nowrap', overflow: 'hidden' }, title: arr.join(' · ') },
            arr.slice(0, 2).map((x) => h(Badge, { key: String(x), type: 'badge', value: String(x) })),
            arr.length > 2 ? h('span', { style: { fontSize: FS.xs, color: C.text2, ...mono } }, `+${arr.length - 2}`) : null)
        }
        case 'heat': {
          const n = Number(v) || 0
          if (!n) return dash('·')
          return h('span', { title: (LANG === 'zh' ? '热度 ' : 'heat ') + n + '/5', style: { display: 'inline-flex', gap: 2, alignItems: 'center' } },
            ...[1, 2, 3, 4, 5].map((i) => h('span', { key: i, style: { width: 5, height: 5, borderRadius: 3, background: i <= n ? (n >= 4 ? C.error : n >= 3 ? C.warn : C.idle) : C.border1 } })))
        }
        case 'advice': {
          if (!v || typeof v !== 'object') return h('span', { style: { color: C.text2 } }, '—')
          const parts = [['防', 'protect'], ['检', 'detect'], ['应', 'respond']].filter(([, k]) => v[k])
          if (!parts.length) return h('span', { style: { color: C.text2 } }, '—')
          const tip = parts.map(([zh, k]) => `${zh}: ${v[k]}`).join('\n')
          return h('span', { title: tip, style: { display: 'inline-flex', gap: 4 } },
            parts.map(([zh, k]) => h('span', { key: k, title: zh, style: { fontSize: FS.tiny, lineHeight: '16px', fontWeight: 600, color: C.text, background: C.layer2, border: `1px solid ${C.border1}`, borderRadius: 4, padding: '0 4px', whiteSpace: 'nowrap' } }, k)))
        }
        case 'kev': return v ? h(Badge, { value: 'KEV', tone: C.error }) : dash()
        case 'exploits': {
          const arr = (Array.isArray(v) ? v : []).filter((e) => e && (e.url || e.source))
          if (!arr.length) return null
          return h('button', {
            type: 'button', className: 'sk-focus',
            onClick: (e) => { e.stopPropagation(); onPoc && onPoc(arr) },
            title: tt('pocOpen'),
            style: {
              ...mono, display: 'inline-flex', alignItems: 'center', gap: 3, color: C.error, fontSize: FS.xs, fontWeight: 600,
              background: mix(9, C.error), border: `1px solid ${mix(30, C.error)}`, borderRadius: 5, padding: '0 6px',
              cursor: 'pointer', lineHeight: '16px', fontFamily: 'inherit',
            },
          }, h(Icon, { name: 'zap', size: 11, stroke: 2 }), String(arr.length))
        }
        default: return h(Text, { children: v == null ? '' : String(v) })
      }
    }
    const dash = (s) => h('span', { style: { color: C.text2, opacity: 0.6 } }, s == null ? '—' : s)

    // One view crashes ≠ whole panel crashes.
    class ViewBoundary extends React.Component {
      constructor(p) { super(p); this.state = { err: null } }
      static getDerivedStateFromError(e) { return { err: String((e && e.message) || e) } }
      render() {
        if (this.state.err) {
          return h('div', { style: { background: C.layer1, border: `1px solid ${mix(34, C.warn)}`, borderRadius: 8, padding: '10px 12px', color: C.warn, fontSize: FS.sm, display: 'flex', alignItems: 'center', gap: 8 } },
            h(Icon, { name: 'alert', size: 14 }),
            h('span', null, `${tt('viewError')}: ${this.state.err}`))
        }
        return this.props.children
      }
    }

    // ---------------------------------------------------------- shared shells
    // Escape-to-close for overlays.
    function useEscape(onClose, guard) {
      React.useEffect(() => {
        if (guard === false) return
        const onKey = (e) => { if (e.key === 'Escape') onClose() }
        window.addEventListener('keydown', onKey)
        return () => window.removeEventListener('keydown', onKey)
      })
    }
    // Centered modal shell (PoC list, import wizard, source manager).
    function Modal({ width = 640, title, subtitle, onClose, children, footer, zIndex = 80 }) {
      const ref = React.useRef(null)
      React.useEffect(() => { if (ref.current) ref.current.focus() }, [])
      useEscape(onClose)
      return h('div', {
        onClick: onClose,
        style: { position: 'fixed', inset: 0, background: C.overlay, zIndex, display: 'flex', alignItems: 'flex-start', justifyContent: 'center', padding: '7vh 16px 16px' },
      },
        h('div', {
          ref, role: 'dialog', 'aria-modal': 'true', tabIndex: -1, className: 'sk-focus', onClick: (e) => e.stopPropagation(),
          style: { background: C.layer1, border: `1px solid ${C.border2}`, borderRadius: 10, boxShadow: '0 18px 48px rgba(0,0,0,.28)', width: `min(${width}px, 94vw)`, maxHeight: '82vh', display: 'flex', flexDirection: 'column', outline: 'none', animation: 'skpop .16s ease-out' },
        },
          h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, padding: '10px 14px', borderBottom: `1px solid ${C.border1}` } },
            h('span', { style: F.title }, title),
            subtitle ? h('span', { style: F.sub }, subtitle) : null,
            h('span', { style: { flex: 1 } }),
            h(Btn, { kind: 'icon', icon: 'x', title: tt('importClose'), onClick: onClose })),
          h('div', { style: { overflow: 'auto', padding: 14 } }, children),
          footer ? h('div', { style: { padding: '9px 14px', borderTop: `1px solid ${C.border1}`, display: 'flex', gap: 8, alignItems: 'center' } }, footer) : null))
    }
    // Right-side record detail drawer.
    function DetailDrawer({ record, columns, onClose, zIndex = 70 }) {
      const ref = React.useRef(null)
      React.useEffect(() => { if (ref.current) ref.current.focus() }, [])
      useEscape(onClose)
      const [copied, setCopied] = React.useState(false)
      const colDefs = columns || []
      const seen = new Set(colDefs.map((c) => c.field))
      const extras = Object.keys(record || {}).filter((k) => !seen.has(k) && k !== 'id' && k !== 'cve')
      const titleField = ['id', 'cve', 'title', 'ttl', 'name', 'subject', 'project', 'ip', 'label'].find((k) => !isBlank(record && record[k]))
      const rowsOf = []
      for (const c of colDefs) {
        const v = record ? record[c.field] : undefined
        if (isBlank(v) && c.type !== 'kev' && c.type !== 'exploits') continue
        rowsOf.push({ label: pick(c.label) || c.field, node: h(Cell, { col: c, rec: record || {} }) })
      }
      const advice = record && record.advice && typeof record.advice === 'object'
        ? [['防', 'protect'], ['检', 'detect'], ['应', 'respond']].filter(([, k]) => record.advice[k])
        : null
      return h('div', { onClick: onClose, style: { position: 'fixed', inset: 0, zIndex, background: C.overlay } },
        h('div', {
          ref, role: 'dialog', 'aria-modal': 'true', tabIndex: -1, className: 'sk-focus', 'aria-label': tt('detailTitle'),
          onClick: (e) => e.stopPropagation(),
          style: {
            position: 'absolute', top: 0, right: 0, bottom: 0, width: 'min(460px, 94vw)',
            background: C.layer1, borderLeft: `1px solid ${C.border2}`, boxShadow: '-16px 0 44px rgba(0,0,0,.22)',
            display: 'flex', flexDirection: 'column', outline: 'none', animation: 'skslide .18s ease-out',
          },
        },
          h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, padding: '10px 14px', borderBottom: `1px solid ${C.border1}` } },
            h('span', { style: { fontWeight: 650, fontSize: 13, color: C.text, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } }, titleField ? String(record[titleField]) : tt('detailTitle')),
            h('span', { style: { flex: 1 } }),
            h(Btn, { kind: 'icon', icon: 'copy', title: tt('copyJson'), onClick: () => { try { navigator.clipboard.writeText(JSON.stringify(record, null, 2)); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch {} } }),
            h(Btn, { kind: 'icon', icon: 'x', title: tt('importClose'), onClick: onClose })),
          h('div', { style: { overflow: 'auto', padding: '10px 14px 16px', display: 'flex', flexDirection: 'column', gap: 0 } },
            rowsOf.map((r, i) => h('div', { key: i, style: { display: 'grid', gridTemplateColumns: '76px 1fr', gap: 8, padding: '7px 0', borderBottom: `1px solid ${C.border1}`, alignItems: 'baseline' } },
              h('span', { style: { fontSize: FS.xs, color: C.text2 } }, r.label),
              h('div', { style: { fontSize: FS.md, color: C.text, lineHeight: 1.55, minWidth: 0, wordBreak: 'break-word' } }, r.node))),
            advice ? h('div', { style: { marginTop: 10, display: 'flex', flexDirection: 'column', gap: 6 } },
              h('div', { style: { ...F.sub } }, LANG === 'zh' ? '处置建议' : 'Response advice'),
              advice.map(([zh, k]) => h('div', { key: k, style: { display: 'flex', gap: 8, padding: 8, background: C.layer2, borderRadius: 7 } },
                h('span', { style: { fontSize: FS.xs, fontWeight: 650, color: C.brand, flexShrink: 0, marginTop: 1 } }, zh),
                h('span', { style: { fontSize: FS.xs, color: C.text, lineHeight: 1.5 } }, String(record.advice[k]))))) : null,
            extras.length ? h('div', { style: { marginTop: 10 } },
              h('div', { style: { ...F.sub, marginBottom: 2 } }, tt('moreFields')),
              extras.map((k) => {
                const v = record[k]
                let node
                if (typeof v === 'string' && /^https?:\/\//.test(v)) node = h('a', { href: v, target: '_blank', rel: 'noreferrer noopener', style: { color: C.brand, textDecoration: 'none', wordBreak: 'break-all' } }, v)
                else if (Array.isArray(v)) node = h('span', null, v.map((x) => (x && typeof x === 'object' ? JSON.stringify(x) : String(x))).join(' · '))
                else if (v && typeof v === 'object') node = h('span', { style: { ...mono, fontSize: FS.xs, color: C.text2, wordBreak: 'break-all' } }, JSON.stringify(v))
                else node = h('span', null, v == null ? '' : String(v))
                return h('div', { key: k, style: { display: 'grid', gridTemplateColumns: '76px 1fr', gap: 8, padding: '7px 0', borderBottom: `1px solid ${C.border1}`, alignItems: 'baseline' } },
                  h('span', { style: { fontSize: FS.xs, color: C.text2 } }, k),
                  h('div', { style: { fontSize: FS.md, color: C.text, lineHeight: 1.55, minWidth: 0 } }, node))
              })) : null)))
    }
    // Composed empty state: icon + title + hint + optional action.
    function EmptyState({ icon = 'inbox', title, hint, action, compact }) {
      return h('div', {
        style: {
          display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 6,
          padding: compact ? '18px 12px' : '42px 16px', textAlign: 'center', color: C.text2,
        },
      },
        h('div', { style: { width: 38, height: 38, borderRadius: 10, background: C.layer2, display: 'flex', alignItems: 'center', justifyContent: 'center', color: C.text2, marginBottom: 2 } },
          h(Icon, { name: icon, size: 19 })),
        h('div', { style: { fontSize: FS.sm, fontWeight: 600, color: C.text } }, title),
        hint ? h('div', { style: { fontSize: FS.xs, color: C.text2, lineHeight: 1.5, maxWidth: 320 } }, hint) : null,
        action || null)
    }
    // Shimmer placeholder rows shown while a source loads for the first time.
    function SkeletonRows({ n = 6 }) {
      return h('div', { style: { display: 'flex', flexDirection: 'column', gap: 10, padding: '4px 2px' } },
        ...Array.from({ length: n }, (_, i) => h('div', {
          key: i, style: { height: 12, borderRadius: 6, background: C.layer2, animation: 'skshimmer 1.4s ease-in-out infinite', animationDelay: `${i * 0.12}s`, width: `${88 - (i % 3) * 14}%` },
        })))
    }

    // ----------------------------------------------------------- view: KPI row
    const matchWhere = (r, where) => !where || !where.field || (where.in || []).includes(String(r[where.field]))
    function KpiView({ view, records }) {
      const val = (c) => {
        if (c.agg === 'count') return records.length
        if (c.agg === 'countWhere') return records.filter((r) => (c.in || []).includes(String(r[c.field]))).length
        if (c.agg === 'countToday') { const t = dayStr(Math.floor(Date.now() / DAY_MS) * DAY_MS); return records.filter((r) => String(r[c.field] || '') === t).length }
        if (c.agg === 'countStarts') return records.filter((r) => String(r[c.field] == null ? '' : r[c.field]).startsWith(c.prefix || '')).length
        if (c.agg === 'countContains') return records.filter((r) => { const x = r[c.field]; return (Array.isArray(x) ? x.join(',') : String(x == null ? '' : x)).includes(c.contains || '') }).length
        if (c.agg === 'countSoon') {
          const days = c.days == null ? 3 : c.days
          return records.filter((r) => {
            if (!matchWhere(r, c.where)) return false
            const d = parseDay(r[c.field])
            return d != null && d >= today && d <= today + days * DAY_MS
          }).length
        }
        if (c.agg === 'sum') return records.reduce((a, r) => a + (num(r[c.field]) || 0), 0)
        if (c.agg === 'sumWhere') return records.filter((r) => matchWhere(r, c.where)).reduce((a, r) => a + (num(r[c.field]) || 0), 0)
        return null
      }
      return h('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(132px, 1fr))', gap: 8 } },
        ...(view.cards || []).map((c, i) => {
          const v = val(c)
          const tone = c.highlight === 'warn' && v > 0 ? C.warn : null
          return h('div', {
            key: i,
            style: {
              background: C.layer1, border: `1px solid ${tone ? mix(26, tone) : C.border1}`, borderRadius: 8,
              padding: '8px 11px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: 1,
              transition: 'border-color .15s, box-shadow .15s',
            },
            onMouseEnter: (e) => { e.currentTarget.style.borderColor = tone ? mix(40, tone) : C.border2; e.currentTarget.style.boxShadow = '0 2px 10px rgba(0,0,0,.06)' },
            onMouseLeave: (e) => { e.currentTarget.style.borderColor = tone ? mix(26, tone) : C.border1; e.currentTarget.style.boxShadow = 'none' },
          },
            h('div', { style: { fontSize: FS.xs, color: C.text2, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }, title: pick(c.label) }, pick(c.label)),
            h('div', { style: { ...mono, fontSize: 20, lineHeight: '25px', fontWeight: 650, color: tone || (v ? C.text : C.text2) } }, fmtNum(v, 0)))
        }))
    }

    // --------------------------------------------------------- view: detail table
    const PRESETS = [
      { days: 7, label: { zh: '7天', en: '7d' } },
      { days: 30, label: { zh: '30天', en: '30d' } },
      { days: 90, label: { zh: '90天', en: '90d' } },
    ]
    function TableView({ view, records, sourceId, hidden, onToggleHidden }) {
      const allCols = view.columns || []
      const columns = hidden && hidden.size ? allCols.filter((c) => !hidden.has(c.field)) : allCols
      const [pocList, setPocList] = React.useState(null)
      const [detail, setDetail] = React.useState(null)
      const [sort, setSort] = React.useState(view.defaultSort || null)
      const [q, setQ] = React.useState('')
      const [page, setPage] = React.useState(0)
      const [pf, setPf] = React.useState({})
      const [dfrom, setDfrom] = React.useState('')
      const [dto, setDto] = React.useState('')
      const pageSize = view.pageSize || 30
      const dateField = view.dateField || (columns.find((c) => c.type === 'date') || {}).field || null
      const filterCols = React.useMemo(() => {
        const out = []
        for (const c of columns) {
          if (c.filter === false || c.type === 'url' || c.type === 'money' || c.type === 'date' || c.type === 'advice' || c.type === 'exploits') continue
          let arrish = false
          const uniq = new Set()
          for (const r of records) {
            const v = r[c.field]
            if (Array.isArray(v)) { arrish = true; break }
            if (v == null || v === '') continue
            uniq.add(String(v))
            if (uniq.size > 40) break
          }
          if (arrish || uniq.size < 2 || uniq.size > 40) continue
          out.push({ field: c.field, label: pick(c.label) || c.field, options: [...uniq].sort((a, b) => a.localeCompare(b, 'zh')) })
        }
        return out
      }, [records, columns])
      const filtered = React.useMemo(() => {
        let rs = records
        for (const fc of filterCols) {
          const fv = pf[fc.field]
          if (fv) rs = rs.filter((r) => String(r[fc.field] == null ? '' : r[fc.field]) === fv)
        }
        if (dateField && (dfrom || dto)) {
          const lo = parseDay(dfrom), hi = parseDay(dto)
          rs = rs.filter((r) => { const d = parseDay(r[dateField]); return d != null && (lo == null || d >= lo) && (hi == null || d <= hi) })
        }
        if (q.trim()) {
          const needle = q.trim().toLowerCase()
          const fields = view.searchFields || columns.map((c) => c.field)
          rs = rs.filter((r) => fields.some((f) => String(r[f] == null ? '' : r[f]).toLowerCase().includes(needle)))
        }
        if (sort) {
          const col = columns.find((c) => c.field === sort.field) || { field: sort.field, type: 'text' }
          const tie = view.tieField ? { field: view.tieField, type: 'date' } : null
          rs = [...rs].sort((a, b) => cmpVal(sortKey(col, a), sortKey(col, b), sort.dir)
            || (tie ? cmpVal(parseDay(a[tie.field]), parseDay(b[tie.field]), 'desc') : 0))
        }
        return rs
      }, [records, q, sort, pf, dfrom, dto, filterCols, dateField, columns])
      const pages = Math.max(1, Math.ceil(filtered.length / pageSize))
      const cur = Math.min(page, pages - 1)
      const rows = filtered.slice(cur * pageSize, (cur + 1) * pageSize)
      const onSort = (field) => {
        setPage(0)
        setSort((s) => (s && s.field === field ? { field, dir: s.dir === 'desc' ? 'asc' : 'desc' } : { field, dir: 'desc' }))
      }
      const applyPreset = (days) => {
        setPage(0)
        const today = dayStr(Math.floor(Date.now() / DAY_MS) * DAY_MS)
        const from = dayStr(Math.floor(Date.now() / DAY_MS) * DAY_MS - (days - 1) * DAY_MS)
        setDfrom(from); setDto(today)
      }
      const exportCsv = () => {
        const esc = (x) => {
          let s = x == null ? '' : String(x)
          if (/^[=+\-@\t\r]/.test(s)) s = `'${s}` // formula-injection guard
          return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
        }
        const lines = [columns.map((c) => esc(pick(c.label))).join(',')]
        for (const r of filtered) lines.push(columns.map((c) => esc(r[c.field])).join(','))
        const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' })
        const a = document.createElement('a')
        a.href = URL.createObjectURL(blob)
        a.download = `${sourceId || 'seckanban'}-${view.id}-${dayStr(Date.now())}.csv`
        a.click()
        setTimeout(() => URL.revokeObjectURL(a.href), 30000)
      }
      const headRow = columns.map((c) => {
        const on = sort && sort.field === c.field
        return h('th', {
          key: c.field,
          tabIndex: 0,
          className: 'sk-focus',
          role: 'columnheader',
          'aria-sort': on ? (sort.dir === 'desc' ? 'descending' : 'ascending') : 'none',
          onClick: () => onSort(c.field),
          onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSort(c.field) } },
          style: {
            textAlign: c.align || 'left', padding: '5px 8px', fontSize: FS.xs, fontWeight: 600, letterSpacing: 0.2,
            color: on ? C.brand : C.text2, borderBottom: `1px solid ${C.border2}`, whiteSpace: 'nowrap',
            cursor: 'pointer', position: 'sticky', top: 0, zIndex: 1, background: C.layer2, width: c.width, outline: 'none',
            userSelect: 'none',
          },
        },
          pick(c.label),
          h('span', { style: { marginLeft: 2, opacity: on ? 0.95 : 0.35, display: 'inline-flex', verticalAlign: '-2px' } },
            h(Icon, { name: on && sort.dir === 'asc' ? 'sortAsc' : 'sortDesc', size: 12 })))
      })
      const bodyRows = rows.map((r, i) => h('tr', {
        key: i,
        tabIndex: 0,
        className: 'sk-focus',
        style: { background: 'transparent', cursor: 'pointer' },
        'aria-label': tt('detailTitle'),
        onClick: () => setDetail(r),
        onKeyDown: (e) => { if (e.key === 'Enter') { e.preventDefault(); setDetail(r) } },
        onMouseEnter: (e) => { e.currentTarget.style.background = C.layer2 },
        onMouseLeave: (e) => { e.currentTarget.style.background = 'transparent' },
      },
        ...columns.map((c) => h('td', {
          key: c.field,
          style: { padding: '4px 8px', fontSize: FS.md, lineHeight: '18px', borderBottom: `1px solid ${C.border1}`, verticalAlign: 'middle', maxWidth: c.type === 'text' ? 380 : 180 },
        },
          h(Cell, { col: c, rec: r, onPoc: (list) => setPocList({ list, cve: r.id || r.cve || '' }) })))))
      const pager = h('div', { style: { display: 'flex', gap: 6, padding: '6px 12px', alignItems: 'center', justifyContent: 'flex-end', borderTop: `1px solid ${C.border1}`, fontSize: FS.xs, color: C.text2 } },
        h('span', { style: mono }, `${cur * pageSize + (rows.length ? 1 : 0)}-${cur * pageSize + rows.length} / ${filtered.length}`),
        pages > 1 ? h('span', { style: { width: 8 } }) : null,
        pages > 1 ? h(Btn, { kind: 'ghost', icon: 'chevronLeft', title: tt('prev'), disabled: cur === 0, onClick: () => setPage(cur - 1), style: { padding: '2px 6px', fontSize: FS.xs } }, tt('prev')) : null,
        pages > 1 ? h('span', { style: { ...mono, color: C.text } }, `${cur + 1}/${pages}`) : null,
        pages > 1 ? h(Btn, { kind: 'ghost', title: tt('next'), disabled: cur >= pages - 1, onClick: () => setPage(cur + 1), style: { padding: '2px 6px', fontSize: FS.xs } }, tt('next'), h(Icon, { name: 'chevronRight', size: 12 })) : null)
      const anyActive = !!q || Object.values(pf).some(Boolean) || !!dfrom || !!dto
      const clearAll = () => { setQ(''); setPf({}); setDfrom(''); setDto(''); setPage(0) }
      const sel = { ...inlineInput, maxWidth: 168, fontSize: FS.xs, padding: '2px 5px', cursor: 'pointer' }
      const fchip = (fc) => {
        const on = !!pf[fc.field]
        return h('select', {
          key: fc.field, 'aria-label': fc.label, value: pf[fc.field] || '', title: fc.label, className: 'sk-focus',
          onChange: (e) => { const nv = e.target.value; setPage(0); setPf((p) => { const n = { ...p }; if (nv) n[fc.field] = nv; else delete n[fc.field]; return n }) },
          style: { ...sel, color: on ? C.brand : C.text2, borderColor: on ? mix(40, C.brand) : C.border2, background: on ? mix(8, C.brand) : C.base },
        }, h('option', { value: '' }, fc.label), ...fc.options.map((o) => h('option', { key: o, value: o }, o.length > 22 ? o.slice(0, 22) + '…' : o)))
      }
      const presetOn = (days) => {
        if (!dfrom || !dto) return false
        const lo = parseDay(dfrom), hi = parseDay(dto)
        const wantHi = Math.floor(Date.now() / DAY_MS) * DAY_MS
        return lo === wantHi - (days - 1) * DAY_MS && hi === wantHi
      }
      return h('div', { style: { background: C.layer1, border: `1px solid ${C.border1}`, borderRadius: 8, overflow: 'hidden', minWidth: 0 } },
        h('div', { style: { display: 'flex', gap: 6, padding: '7px 10px', borderBottom: `1px solid ${C.border1}`, alignItems: 'center', flexWrap: 'wrap' } },
          h('span', { key: 'sic', style: { position: 'relative', display: 'inline-flex', alignItems: 'center' } },
            h('span', { style: { position: 'absolute', left: 7, color: C.text2, display: 'inline-flex', pointerEvents: 'none' } }, h(Icon, { name: 'search', size: 12 })),
            h('input', {
              'aria-label': tt('search'), placeholder: `${tt('search')} · ${(view.searchFields || []).slice(0, 3).join(' / ')}${(view.searchFields || []).length > 3 ? ' …' : ''}`,
              value: q, className: 'sk-focus',
              onChange: (e) => { setQ(e.target.value); setPage(0) },
              style: { ...inlineInput, width: 218, paddingLeft: 24, padding: '3px 8px 3px 24px', fontSize: FS.md },
            })),
          filterCols.map(fchip),
          dateField ? h('span', { key: 'presets', style: { display: 'inline-flex', gap: 2, alignItems: 'center' } },
            ...PRESETS.map((p) => h(Btn, {
              key: p.days, kind: presetOn(p.days) ? 'soft' : 'ghost', active: presetOn(p.days),
              onClick: () => applyPreset(p.days), style: { padding: '2px 7px', fontSize: FS.xs },
            }, pick(p.label)))) : null,
          dateField ? h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: 3 } },
            h('input', { type: 'date', 'aria-label': tt('dateFrom'), value: dfrom, className: 'sk-focus', onChange: (e) => { setDfrom(e.target.value); setPage(0) }, style: { ...sel, width: 128 } }),
            h('span', { style: { color: C.text2, fontSize: FS.xs } }, '~'),
            h('input', { type: 'date', 'aria-label': tt('dateTo'), value: dto, className: 'sk-focus', onChange: (e) => { setDto(e.target.value); setPage(0) }, style: { ...sel, width: 128 } })) : null,
          anyActive ? h(Btn, { key: 'clr', kind: 'ghost', icon: 'x', onClick: clearAll, style: { color: C.brand, padding: '2px 7px', fontSize: FS.xs } }, tt('clear')) : null,
          h('span', { style: { flex: 1 } }),
          h('span', { style: { ...mono, fontSize: FS.xs, color: C.text2 } }, `${fmtNum(filtered.length, 0)}`),
          onToggleHidden ? h('label', {
            title: tt('cols'), style: { display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: FS.xs, color: C.text2, cursor: 'pointer', border: `1px solid ${C.border2}`, borderRadius: 6, padding: '2px 7px', userSelect: 'none' },
          },
            h(Icon, { name: 'columns', size: 12 }),
            h('select', {
              'aria-label': tt('cols'), value: '', className: 'sk-focus', style: { border: 'none', background: 'transparent', padding: 0, fontSize: FS.xs, color: C.text, cursor: 'pointer', maxWidth: 96, outline: 'none' },
              onChange: (e) => { if (e.target.value) { onToggleHidden(e.target.value); e.target.selectedIndex = 0 } },
            },
              h('option', { value: '' }, `${tt('cols')} ${allCols.length - hidden.size}/${allCols.length}`),
              ...allCols.map((c) => h('option', { key: c.field, value: c.field, disabled: !hidden.has(c.field) }, `+ ${pick(c.label) || c.field}`))),
            hidden.size ? h('button', { type: 'button', className: 'sk-focus', onClick: () => allCols.forEach((c) => { if (hidden.has(c.field)) onToggleHidden(c.field) }), title: tt('colsAll'), style: { border: 'none', background: 'transparent', padding: '0 3px', display: 'inline-flex', alignItems: 'center', color: C.text2, cursor: 'pointer' } }, h(Icon, { name: 'refresh', size: 11 })) : null) : null,
          h(Btn, { key: 'csv', kind: 'ghost', icon: 'download', onClick: exportCsv, title: tt('csv'), style: { padding: '2px 8px', fontSize: FS.xs } }, tt('csv'))),
        h('div', { style: { overflow: 'auto', maxHeight: '68vh' } },
          h('table', { style: { borderCollapse: 'separate', borderSpacing: 0, width: '100%', fontSize: FS.md } },
            h('thead', null, h('tr', null, ...headRow)),
            rows.length
              ? h('tbody', null, ...bodyRows)
              : h('tbody', null, h('tr', null, h('td', { colSpan: Math.max(1, columns.length) },
                records.length
                  ? h(EmptyState, { icon: 'filter', title: tt('emptyFilterTitle'), hint: tt('emptyFilter'), compact: true })
                  : h(EmptyState, { icon: 'inbox', title: tt('emptyNoDataTitle'), hint: tt('emptyNoDataHint'), compact: true })))))),
        detail ? h(DetailDrawer, { record: detail, columns: allCols, onClose: () => setDetail(null) }) : null,
        pocList ? h(PocModal, { list: pocList.list, cve: pocList.cve, onClose: () => setPocList(null) }) : null)
    }

    // ------------------------------------------------------------- POC/EXP modal
    const KIND = { poc: { zh: 'PoC', en: 'PoC' }, exp: { zh: 'EXP', en: 'EXP' }, exploit: { zh: 'EXP', en: 'EXP' }, nuclei: { zh: 'PoC', en: 'PoC' } }
    function PocModal({ list, cve, onClose }) {
      return h(Modal, { width: 760, title: tt('pocTitle'), subtitle: cve || null, onClose },
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 } },
          h(Badge, { value: String(list.length), tone: C.text2 }),
          h('span', { style: F.sub }, LANG === 'zh' ? '公开来源的利用证据，仅作线索参考' : 'Public exploit references, for triage only')),
        h('div', null,
          list.map((e, i) => {
            const k = KIND[String(e.kind || e.type || '').toLowerCase()] || { zh: '关联', en: 'Ref' }
            const title = e.title || e.name || e.desc || e.url || ''
            return h('div', { key: i, style: { padding: '9px 0', borderBottom: i < list.length - 1 ? `1px solid ${C.border1}` : 'none' } },
              h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
                h(Badge, { value: pick(k), tone: C.success }),
                e.source ? h('span', { style: F.sub }, String(e.source)) : null,
                e.url ? h('a', { href: e.url, target: '_blank', rel: 'noreferrer noopener', title: e.url, style: { fontSize: FS.md, color: C.brand, textDecoration: 'none', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '100%' } }, title) : h('span', { style: { fontSize: FS.md, color: C.text } }, title),
                e.url ? h('a', {
                  href: e.url, target: '_blank', rel: 'noreferrer noopener', className: 'sk-focus',
                  style: { display: 'inline-flex', alignItems: 'center', gap: 3, fontSize: FS.xs, color: C.text2, textDecoration: 'none', border: `1px solid ${C.border2}`, borderRadius: 5, padding: '0 6px', flexShrink: 0, lineHeight: '17px' },
                }, tt('pocOpen'), h(Icon, { name: 'external', size: 10, stroke: 2 })) : null),
              e.detail ? h('div', { style: { fontSize: FS.tiny, color: C.text2, marginTop: 2, wordBreak: 'break-all', lineHeight: '15px' } }, String(e.detail)) : null)
          })))
    }

    // ---------------------------------------------------------------- view: bar
    // Categorical palette derived from the theme's brand token (stays dark/light aware).
    let _pal = null, _palKey = ''
    function resolveColor(str) {
      try {
        const cv = resolveColor._c || (resolveColor._c = document.createElement('canvas').getContext('2d'))
        cv.fillStyle = '#000'
        cv.fillStyle = str
        const v = cv.fillStyle
        if (typeof v === 'string' && v[0] === '#') return v
        const m = /rgba?\(([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/.exec(v)
        if (m) return '#' + [1, 2, 3].map((i) => Math.round(+m[i]).toString(16).padStart(2, '0')).join('')
      } catch {}
      return null
    }
    function catPalette(n) {
      const brand = getComputedStyle(document.documentElement).getPropertyValue('--dsw-alias-brand-primary').trim()
      const bg = getComputedStyle(document.documentElement).getPropertyValue('--dsw-alias-bg-base').trim()
      const key = brand + '|' + bg
      if (!_pal || _palKey !== key) {
        _palKey = key
        const hex = resolveColor(brand) || resolveColor(bg) || '#4f7cff'
        const r = parseInt(hex.slice(1, 3), 16) / 255, g = parseInt(hex.slice(3, 5), 16) / 255, b = parseInt(hex.slice(5, 7), 16) / 255
        const mx = Math.max(r, g, b), mn = Math.min(r, g, b), l0 = (mx + mn) / 2
        let h0 = 0
        if (mx !== mn) {
          const d = mx - mn
          h0 = mx === r ? ((g - b) / d + (g < b ? 6 : 0)) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4
          h0 *= 60
        }
        const dark = l0 < 0.5
        _pal = { h: h0, s: dark ? 72 : 62, l: dark ? 62 : 47 }
      }
      const offs = [0, 42, 88, 145, 196, 242, 288, 322, 22, 118, 168, 212]
      return Array.from({ length: n }, (_, i) => `hsl(${(_pal.h + offs[i % offs.length]) % 360} ${_pal.s}% ${_pal.l}%)`)
    }
    // columns=2 packs the series into two balanced columns for a shorter card.
    function Bars({ entries, max, color, labelWidth, columns, onBarClick, selected }) {
      const pal = color === false ? null : (color || catPalette(entries.length))
      const total = entries.reduce((a, e) => a + (Number(e[1]) || 0), 0) || 1
      const cols = Math.max(1, Math.min(2, columns || 1))
      const render = (slice, offset) => slice.map(([label, n], j) => {
        const i = offset + j
        const pct = max ? (n / max) * 100 : 0
        const share = (100 * (Number(n) || 0)) / total
        const on = selected === label
        const row = h('div', {
          key: String(label) + i,
          title: `${label} · ${fmtNum(n, 0)} (${share.toFixed(0)}%)`,
          onClick: onBarClick ? () => onBarClick(String(label)) : undefined,
          style: {
            display: 'flex', alignItems: 'center', gap: 6, height: 18, borderRadius: 4, minWidth: 0,
            cursor: onBarClick ? 'pointer' : 'default',
            background: on ? mix(9, C.brand) : 'transparent', padding: on ? '0 4px' : 0,
            transition: 'background .12s',
          },
          onMouseEnter: (e) => { if (!on) e.currentTarget.style.background = C.layer2 },
          onMouseLeave: (e) => { if (!on) e.currentTarget.style.background = 'transparent' },
        },
          h('div', { style: { flex: `0 0 ${labelWidth || 104}px`, textAlign: 'right', fontSize: FS.xs, color: on ? C.brand : C.text2, fontWeight: on ? 600 : 400, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', paddingLeft: 4 } }, String(label)),
          h('div', { style: { flex: 1, minWidth: 24, height: 8, background: C.layer2, borderRadius: 4, overflow: 'hidden', boxShadow: `inset 0 0 0 1px ${C.border1}` } },
            h('div', { style: { width: `${pct}%`, minWidth: n ? 3 : 0, height: '100%', borderRadius: 4, background: pal ? pal[i % pal.length] : C.brand, transition: 'width .3s' } })),
          h('div', { style: { ...mono, flex: '0 0 32px', textAlign: 'right', fontSize: FS.xs, color: C.text, fontWeight: 500 } }, fmtNum(n, 0)))
        return onBarClick ? h('div', { key: 'w' + i, style: { minWidth: 0, borderRadius: 4 } }, row) : row
      })
      if (cols === 1) return h('div', { style: { display: 'flex', flexDirection: 'column', gap: 3 } }, ...render(entries, 0))
      const half = Math.ceil(entries.length / 2)
      const column = (slice, offset) => h('div', { style: { display: 'flex', flexDirection: 'column', gap: 3, minWidth: 0 } }, ...render(slice, offset))
      return h('div', { style: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: `3px ${SP.lg}px`, alignItems: 'start' } },
        column(entries.slice(0, half), 0),
        column(entries.slice(half), half))
    }
    function BarView({ view, records }) {
      if (!view.field) return h('div', { style: { color: C.text2, fontSize: FS.sm } }, tt('unsupportedView'))
      const counts = new Map()
      for (const r of records) {
        const v = r[view.field]
        const arr = Array.isArray(v) ? v : (v == null || isBlank(v) ? [] : (view.split ? String(v).split(view.split) : [v]))
        for (const x of arr) {
          const v2 = typeof x === 'string' ? x.trim() : x
          if (v2 == null || v2 === '') continue
          counts.set(String(v2), (counts.get(String(v2)) || 0) + 1)
        }
      }
      const top = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, view.top || 10)
      if (top.length === 0) return h(EmptyState, { icon: 'inbox', title: tt('emptyView'), compact: true })
      // auto-fit the label column to the longest label so long Chinese names are not clipped
      const longest = top.reduce((m, e) => Math.max(m, String(e[0]).length), 0)
      return h(Bars, { entries: top, max: top[0] ? top[0][1] : 1, labelWidth: view.labelWidth || Math.min(132, Math.max(72, longest * 12 + 8)) })
    }

    function HistogramView({ view, records }) {
      const bins = (view.bins || []).map((b) => ({ ...b, n: 0 }))
      if (!view.field || bins.length === 0) return h('div', { style: { color: C.text2, fontSize: FS.sm } }, tt('unsupportedView'))
      for (const r of records) {
        const v = num(r[view.field])
        if (v == null) continue
        for (const b of bins) {
          if ((b.min == null || v >= b.min) && (b.max == null || v < b.max)) { b.n++; break }
        }
      }
      const entries = bins.map((b) => [pick(b.label) || b.label, b.n])
      const max = Math.max(1, ...bins.map((b) => b.n))
      return h(Bars, { entries, max, color: false })
    }

    // -------------------------------------------------------------- view: trend
    function TrendView({ view, records }) {
      const [hover, setHover] = React.useState(null)
      if (!view.dateField) return h('div', { style: { color: C.text2, fontSize: FS.sm } }, tt('unsupportedView'))
      const days = view.days || 90
      const start = Math.floor(Date.now() / DAY_MS) * DAY_MS - (days - 1) * DAY_MS
      const buckets = new Map()
      for (let i = 0; i < days; i++) buckets.set(start + i * DAY_MS, 0)
      for (const r of records) {
        if (view.filter) {
          const f = view.filter
          const v = r[f.field]
          if (f.equals !== undefined ? v !== f.equals : !String(v || '').includes(f.contains || '\u0000')) continue
        }
        const d = parseDay(r[view.dateField])
        if (d == null) continue
        if (buckets.has(d)) buckets.set(d, buckets.get(d) + 1)
      }
      const pts = [...buckets.entries()]
      const max = Math.max(1, ...pts.map((p) => p[1]))
      const W = 640, H = 150, PAD = 8, PB = 14
      const step = (W - PAD * 2) / (pts.length - 1 || 1)
      const xy = pts.map((p, i) => [PAD + i * step, H - PB - (p[1] / max) * (H - PB - PAD)])
      const line = xy.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('')
      const area = `${line}L${xy[xy.length - 1][0].toFixed(1)},${H - PB}L${PAD},${H - PB}Z`
      const marks = pts.filter((p, i) => i % Math.ceil(days / 6) === 0)
      const peaks = pts.map((p, i) => ({ p, i })).filter(({ p, i }) => p[1] > 0 && p[1] >= (pts[i - 1] ? pts[i - 1][1] : 0) && p[1] >= (pts[i + 1] ? pts[i + 1][1] : 0) && (i === 0 || p[1] > pts[i - 1][1]) && (i === pts.length - 1 || p[1] >= pts[i + 1][1]))
        .sort((a, b) => b.p[1] - a.p[1]).slice(0, 3).sort((a, b) => a.i - b.i)
      const hov = hover != null && hover >= 0 && hover < pts.length ? { x: xy[hover][0], y: xy[hover][1], d: pts[hover][0], n: pts[hover][1] } : null
      return h('div', { style: { position: 'relative', minWidth: 0 } },
        h('div', { style: { display: 'flex', justifyContent: 'space-between', fontSize: FS.xs, color: C.text2, ...mono, marginBottom: 2 } },
          h('span', null, `${dayStr(start)} ~ ${dayStr(start + (days - 1) * DAY_MS)}`),
          h('span', null, h('span', { style: { opacity: 0.7 } }, `${tt('peak')} `), String(max))),
        h('svg', {
          viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', style: { width: '100%', height: 150, display: 'block', marginTop: 4 },
          onMouseMove: (e) => { const rc = e.currentTarget.getBoundingClientRect(); const vx = (e.clientX - rc.left) / rc.width * W; setHover(Math.max(0, Math.min(pts.length - 1, Math.round((vx - PAD) / step)))) },
          onMouseLeave: () => setHover(null),
        },
          ...[0, 0.25, 0.5, 0.75].map((f, gi) => h('line', { key: 'g' + gi, x1: PAD, x2: W - PAD, y1: PAD + (H - PB - PAD) * f, y2: PAD + (H - PB - PAD) * f, stroke: C.border1, strokeWidth: 1, vectorEffect: 'non-scaling-stroke', strokeDasharray: '2 4' })),
          h('path', { d: area, fill: mix(10, C.brand) }),
          h('path', { d: line, fill: 'none', stroke: C.brand, strokeWidth: 1.6, vectorEffect: 'non-scaling-stroke' }),
          ...peaks.map(({ p, i }) => h('g', { key: `k${i}` },
            h('circle', { cx: xy[i][0], cy: xy[i][1], r: 2.4, fill: C.brand, vectorEffect: 'non-scaling-stroke' }),
            h('text', { x: xy[i][0], y: Math.max(9, xy[i][1] - 5), fontSize: 10, fill: 'currentColor', style: { color: C.text }, textAnchor: 'middle' }, String(p[1])))),
          ...marks.map((m, i) => h('text', { key: i, x: PAD + (m[0] - start) / DAY_MS * step, y: H - 3, fontSize: 9, fill: 'currentColor', style: { color: C.text2 } }, dayStr(m[0]).slice(5))),
          hov ? h('line', { x1: hov.x, x2: hov.x, y1: PAD, y2: H - PB, stroke: C.border2, strokeWidth: 1, vectorEffect: 'non-scaling-stroke' }) : null,
          hov ? h('circle', { cx: hov.x, cy: hov.y, r: 3.5, fill: C.brand, stroke: C.layer1, strokeWidth: 1.5, vectorEffect: 'non-scaling-stroke' }) : null),
        hov ? h('div', { style: { position: 'absolute', left: `${Math.min(86, Math.max(6, (hov.x / W) * 100))}%`, top: `${Math.max(4, (hov.y / H) * 150 + 8)}px`, transform: 'translate(-50%, -100%)', pointerEvents: 'none', background: C.layer1, border: `1px solid ${C.border2}`, borderRadius: 6, padding: '2px 7px', fontSize: FS.xs, color: C.text, boxShadow: '0 4px 12px rgba(0,0,0,.18)', ...mono, whiteSpace: 'nowrap', zIndex: 3 } }, `${dayStr(hov.d)}  ${hov.n}`) : null)
    }

    function ViewBlock({ view, records, sourceId }) {
      const [hidden, setHidden] = React.useState(() => loadHiddenCols(sourceId, view.id, view.columns))
      const toggleCol = (field) => setHidden((h0) => {
        const n = new Set(h0)
        if (n.has(field)) n.delete(field); else n.add(field)
        try { localStorage.setItem(LS_COLS(sourceId, view.id), JSON.stringify([...n])) } catch {}
        return n
      })
      let body
      switch (view.type) {
        case 'kpi': body = h(KpiView, { view, records }); break
        case 'table': body = h(TableView, { view, records, sourceId, hidden, onToggleHidden: toggleCol }); break
        case 'bar': body = h(BarView, { view, records }); break
        case 'histogram': body = h(HistogramView, { view, records }); break
        case 'trend': body = h(TrendView, { view, records }); break
        default: body = h('div', { style: { color: C.text2, fontSize: FS.sm } }, `${tt('unsupportedView')}: ${view.type}`)
      }
      // KPI and table bring their own frame; charts get a titled section card.
      if (view.type === 'kpi' || view.type === 'table') {
        return h('div', { key: view.id, 'data-view': view.id, style: { minWidth: 0 } }, h(ViewBoundary, { key: `b-${view.id}` }, body))
      }
      return h('div', { key: view.id, 'data-view': view.id, style: { minWidth: 0 } },
        h(Section, { title: pick(view.title), hint: view.hint ? pick(view.hint) : null },
          h(ViewBoundary, { key: `b-${view.id}` }, body)))
    }

    // ------------------------------------------------------------- settings bits
    const LS_VIEWS = (id) => `seckanban.views.${id}`
    const LS_COLS = (id, viewId) => `seckanban.cols.${id}.${viewId}`
    function loadHiddenCols(sourceId, viewId, columns) {
      let raw = null
      try { raw = localStorage.getItem(LS_COLS(sourceId, viewId)) } catch {}
      if (!raw) return new Set((columns || []).map((c) => c.optional).filter(Boolean))
      try {
        const arr = JSON.parse(raw)
        return new Set(Array.isArray(arr) ? arr : [])
      } catch { return new Set() }
    }
    function loadEnabled(id, pool) {
      let raw = null
      try { raw = localStorage.getItem(LS_VIEWS(id)) } catch {}
      if (raw == null) return pool.map((v) => v.id)
      try {
        const arr = JSON.parse(raw)
        if (!Array.isArray(arr)) return pool.map((v) => v.id)
        return pool.filter((p) => arr.includes(p.id)).map((p) => p.id) // [] is a valid choice
      } catch {
        return pool.map((v) => v.id)
      }
    }
    // Measure a container to adapt dense layouts (e.g. two-column bars) to the panel width.
    function useElWidth() {
      const ref = React.useRef(null)
      const [w, setW] = React.useState(0)
      React.useEffect(() => {
        const el = ref.current
        if (!el || typeof ResizeObserver === 'undefined') return
        const ro = new ResizeObserver((es) => { for (const e of es) setW(Math.round(e.contentRect.width)) })
        ro.observe(el)
        setW(Math.round(el.getBoundingClientRect().width))
        return () => ro.disconnect()
      }, [])
      return [ref, w]
    }

    // --------------------------------------------------- design system tokens
    // Dense, theme-token-only primitives. Spacing scale: 4/6/8/12. Type: 10.5-14.
    const SP = { xs: 4, sm: 6, md: 8, lg: 12 }
    const FS = { tiny: 10.5, xs: 11, sm: 11.5, md: 12, xl: 13, h: 14 }
    const F = { title: { fontSize: FS.h, fontWeight: 650, letterSpacing: 0.1 }, sub: { fontSize: FS.xs, color: C.text2 } }
    const inlineInput = {
      border: `1px solid ${C.border2}`, background: C.base, color: C.text, borderRadius: 6,
      padding: '3px 7px', fontSize: FS.md, lineHeight: '16px', outline: 'none', minWidth: 0, fontFamily: 'inherit',
    }

    // --------------------------------------------------- L2 adapter: vul-ti board
    const VT_TABS = [
      { key: 'vulns', zh: '漏洞情报', en: 'Vulnerabilities', icon: 'shield', dkey: 'vulns', cols: [
        { field: 'id', label: { zh: 'CVE', en: 'CVE' }, type: 'text', width: '12%' },
        { field: 'name', label: { zh: '名称', en: 'Name' }, type: 'text', width: '30%' },
        { field: 'prod', label: { zh: '产品', en: 'Product' }, type: 'text', width: '16%' },
        { field: 'sev', label: { zh: '级别', en: 'Severity' }, type: 'sev', width: '7%' },
        { field: 'cvss', label: { zh: 'CVSS', en: 'CVSS' }, type: 'money', width: '6%' },
        { field: 'published', label: { zh: '发布日期', en: 'Published' }, type: 'date', width: '10%' },
        { field: 'kev', label: { zh: 'KEV', en: 'KEV' }, type: 'kev', width: '5%' },
        { field: 'exploits', label: { zh: 'PoC/EXP', en: 'PoC/EXP' }, type: 'exploits', width: '7%' },
        { field: 'src', label: { zh: '来源', en: 'Source' }, type: 'url', width: '6%' }],
        search: ['id', 'name', 'prod'], sort: { field: 'published', dir: 'desc' } },
      { key: 'ransom', zh: '勒索·APT', en: 'Ransom · APT', icon: 'lock', dkey: 'ransom', dfield: null, filterGroups: [{ zh: '勒索软件动态', en: 'Ransomware', test: (r) => String(r.cls || r.tag || '') === '勒索' }, { zh: 'APT·高级威胁', en: 'APT', test: (r) => String(r.cls || r.tag || '') !== '勒索' }], cols: [
        { field: 'tag', label: { zh: '类别', en: 'Tag' }, type: 'badge', width: '8%' },
        { field: 'ttl', label: { zh: '标题', en: 'Title' }, type: 'text', width: '44%' },
        { field: 'dsc', label: { zh: '摘要', en: 'Summary' }, type: 'text', width: '34%' },
        { field: 'src', label: { zh: '来源', en: 'Source' }, type: 'url', width: '6%' }],
        search: ['ttl', 'dsc', 'tag'], sort: { field: 'date', dir: 'desc' } },
      { key: 'leaks', zh: '数据泄露', en: 'Leaks', icon: 'database', dkey: 'leaks', cols: [
        { field: 'sz', label: { zh: '规模', en: 'Size' }, type: 'text', width: '12%' },
        { field: 'ttl', label: { zh: '事件', en: 'Event' }, type: 'text', width: '40%' },
        { field: 'dsc', label: { zh: '描述', en: 'Description' }, type: 'text', width: '36%' },
        { field: 'src', label: { zh: '来源', en: 'Source' }, type: 'url', width: '6%' }],
        search: ['ttl', 'dsc'], sort: null },
      { key: 'kev', zh: 'CISA KEV', en: 'CISA KEV', icon: 'key', dkey: 'kev', cols: [
        { field: 'cve', label: { zh: 'CVE', en: 'CVE' }, type: 'text', width: '14%' },
        { field: 'prod', label: { zh: '产品', en: 'Product' }, type: 'text', width: '28%' },
        { field: 'sev', label: { zh: '级别', en: 'Severity' }, type: 'sev', width: '8%' },
        { field: 'days', label: { zh: '整改期限(天)', en: 'Due days' }, type: 'money', width: '10%' },
        { field: 'note', label: { zh: '备注', en: 'Note' }, type: 'text', width: '32%' },
        { field: 'src', label: { zh: '来源', en: 'Source' }, type: 'url', width: '6%' }],
        search: ['cve', 'prod', 'note'], sort: { field: 'days', dir: 'asc' } },
      { key: 'ipList', zh: '恶意IP', en: 'Malicious IPs', icon: 'globe', dkey: 'ipList', dfield: 'last', cols: [
        { field: 'ip', label: { zh: 'IP', en: 'IP' }, type: 'text', width: '16%' },
        { field: 'type', label: { zh: '类型', en: 'Type' }, type: 'badge', width: '12%' },
        { field: 'geo', label: { zh: '归属', en: 'Geo' }, type: 'text', width: '14%' },
        { field: 'sev', label: { zh: '级别', en: 'Severity' }, type: 'sev', width: '8%' },
        { field: 'first', label: { zh: '首次', en: 'First' }, type: 'date', width: '10%' },
        { field: 'last', label: { zh: '最近', en: 'Last' }, type: 'date', width: '10%' },
        { field: 'rel', label: { zh: '关联', en: 'Related' }, type: 'text', width: '16%' },
        { field: 'src', label: { zh: '来源', en: 'Source' }, type: 'url', width: '6%' }],
        search: ['ip', 'geo', 'type', 'rel'], sort: { field: 'last', dir: 'desc' } },
      { key: 'phishing', zh: '钓鱼社工', en: 'Phishing', icon: 'mail', dkey: 'phishing', dfield: 'time', cols: [
        { field: 'subject', label: { zh: '主题/品牌', en: 'Subject' }, type: 'text', width: '24%' },
        { field: 'file', label: { zh: '载荷', en: 'File' }, type: 'text', width: '18%' },
        { field: 'md5', label: { zh: 'MD5', en: 'MD5' }, type: 'text', width: '18%' },
        { field: 'mail', label: { zh: '发件人', en: 'Sender' }, type: 'text', width: '14%' },
        { field: 'time', label: { zh: '时间', en: 'Time' }, type: 'date', width: '10%' },
        { field: 'status', label: { zh: '状态', en: 'Status' }, type: 'badge', width: '8%' },
        { field: 'src', label: { zh: '来源', en: 'Source' }, type: 'url', width: '6%' }],
        search: ['subject', 'file', 'md5', 'mail'], sort: { field: 'time', dir: 'desc' } },
      { key: 'hashLib', zh: '恶意哈希', en: 'Hashes', icon: 'hash', dkey: 'hashLib', cols: [
        { field: 'name', label: { zh: '家族/文件', en: 'Family / File' }, type: 'text', width: '60%' },
        { field: 'md5', label: { zh: 'MD5', en: 'MD5' }, type: 'text', width: '40%' }],
        search: ['name', 'md5'], sort: null },
      { key: 'wechat', zh: '公众号情报', en: 'WeChat Intel', icon: 'chat', dkey: 'wechat', dfield: 'date', filterGroups: [{ zh: '全部', en: 'All', test: () => true }, { zh: '厂商SRC', en: 'Vendor SRC', test: (r) => r.src_category === '厂商SRC' }, { zh: '云厂商SRC', en: 'Cloud SRC', test: (r) => r.src_category === '云厂商SRC' }, { zh: '安全媒体', en: 'Media', test: (r) => r.src_category === '安全媒体' }, { zh: '情报机构', en: 'Intel Org', test: (r) => r.src_category === '情报机构' }], cols: [
        { field: 'date', label: { zh: '日期', en: 'Date' }, type: 'date', width: '10%' },
        { field: 'src_category', label: { zh: '类别', en: 'Category' }, type: 'badge', width: '10%' },
        { field: 'title', label: { zh: '标题', en: 'Title' }, type: 'text', width: '38%' },
        { field: 'source', label: { zh: '公众号', en: 'Account' }, type: 'text', width: '14%' },
        { field: 'summary', label: { zh: '摘要', en: 'Summary' }, type: 'text', width: '22%' },
        { field: 'url', label: { zh: '原文', en: 'Link' }, type: 'url', width: '6%' }],
        search: ['title', 'summary', 'source'], sort: { field: 'date', dir: 'desc' } },
      { key: 'sources', zh: '情报来源', en: 'Sources', icon: 'activity', dkey: 'sourceRecords', dfield: 'lastDate', cols: [
        { field: 'label', label: { zh: '来源', en: 'Label' }, type: 'text', width: '34%' },
        { field: 'type', label: { zh: '类型', en: 'Type' }, type: 'badge', width: '14%' },
        { field: 'count', label: { zh: '条数', en: 'Count' }, type: 'money', width: '8%' },
        { field: 'firstDate', label: { zh: '首次', en: 'First' }, type: 'date', width: '12%' },
        { field: 'lastDate', label: { zh: '最近', en: 'Last' }, type: 'date', width: '12%' },
        { field: 'sampleUrl', label: { zh: '示例', en: 'Sample' }, type: 'url', width: '6%' }],
        search: ['label', 'type'], sort: { field: 'lastDate', dir: 'desc' } },
    ]

    // ---- vul-ti overview widgets: severity donut + daily trend line (pure SVG, theme-token colors)
    // Clicking a segment/legend row (onSelect) cross-filters the vuln table.
    function Donut({ entries, total, size = 128, thickness = 15, onSelect, selected }) {
      const R = size / 2
      const r = R - thickness
      const Cc = 2 * Math.PI * r
      const [hover, setHover] = React.useState(null)
      const selEntry = selected ? entries.find((e) => e[0] === selected) : null
      const active = hover || (selEntry ? { label: selEntry[0], n: selEntry[1], color: selEntry[2] } : null)
      let acc = 0
      const track = h('circle', { cx: R, cy: R, r, fill: 'none', stroke: C.border1, strokeWidth: thickness })
      const arcs = []
      for (const [label, n, color] of entries) {
        if (!(n > 0)) continue
        const frac = total ? n / total : 0
        const on = active != null && active.label === label
        arcs.push(h('circle', {
          key: label, cx: R, cy: R, r, fill: 'none', stroke: color,
          strokeWidth: on ? thickness + 4 : thickness,
          strokeDasharray: `${Math.max(0.5, frac * Cc - 1.2)} ${Cc}`, strokeDashoffset: -acc * Cc,
          transform: `rotate(-90 ${R} ${R})`,
          style: { transition: 'stroke-width .15s ease, opacity .15s', cursor: onSelect ? 'pointer' : 'default', opacity: active && !on ? 0.4 : 1 },
          onMouseEnter: () => setHover({ label, n, color }),
          onMouseLeave: () => setHover(null),
          onClick: onSelect ? () => onSelect(label) : undefined,
        }))
        acc += frac
      }
      const legendRows = entries.map(([label, n, color]) => {
        const on = active != null && active.label === label
        return h('div', {
          key: label, onMouseEnter: () => setHover({ label, n, color }), onMouseLeave: () => setHover(null),
          onClick: onSelect ? () => onSelect(label) : undefined,
          style: {
            display: 'flex', alignItems: 'center', gap: 6, fontSize: FS.xs, color: on ? C.text : C.text2,
            cursor: onSelect ? 'pointer' : 'default', padding: '2px 5px', borderRadius: 5,
            background: on ? C.layer2 : 'transparent', transition: 'background .12s',
          },
        },
          h('span', { style: { width: 7, height: 7, borderRadius: 2, background: color, flexShrink: 0 } }),
          h('span', { style: { flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: on ? 600 : 400 } }, label),
          h('span', { style: { ...mono, color: C.text, fontWeight: 500 } }, fmtNum(n, 0)),
          h('span', { style: { ...mono, fontSize: FS.tiny, opacity: 0.75, minWidth: 30, textAlign: 'right' } }, total ? Math.round((n / total) * 100) + '%' : '—'))
      })
      const centerNum = active ? active.n : total
      const centerLabel = active ? active.label : (LANG === 'zh' ? '全部漏洞' : 'All')
      const donut = h('div', { style: { position: 'relative', width: size, height: size, flexShrink: 0 } },
        h('svg', { width: size, height: size, role: 'img', 'aria-label': tt('severityMix') }, track, ...arcs),
        h('div', { style: { position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', pointerEvents: 'none' } },
          h('span', { style: { ...mono, fontSize: 18, lineHeight: '22px', fontWeight: 650, color: active ? active.color : C.text } }, fmtNum(centerNum, 0)),
          h('span', { style: { fontSize: FS.tiny, color: C.text2, maxWidth: size - thickness * 2 - 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } }, centerLabel)))
      return h('div', { style: { display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap' } },
        donut,
        h('div', { style: { display: 'flex', flexDirection: 'column', gap: 1, flex: '1 1 108px', minWidth: 96 } }, ...legendRows))
    }

    function Sparkline({ points, height }) {
      const H = height || 104
      const [hover, setHover] = React.useState(null)
      const n = points.length
      const max = Math.max(1, ...points.map((p) => p[1]))
      const W = 300
      const padT = 12, padB = 16, padR = 4
      const xs = (i) => (n <= 1 ? 0 : (i * (W - padR)) / (n - 1))
      const ys = (v) => padT + (1 - v / max) * (H - padT - padB)
      const line = points.map((p, i) => `${i ? 'L' : 'M'}${xs(i).toFixed(1)},${ys(p[1]).toFixed(1)}`).join(' ')
      const area = `${line} L${xs(n - 1).toFixed(1)},${ys(0)} L0,${ys(0)} Z`
      const peak = points.reduce((best, p, i) => (p[1] > (points[best] || [0, -1])[1] ? i : best), 0)
      return h('div', { style: { position: 'relative', width: '100%' } },
        h('svg', { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', style: { width: '100%', height: H, display: 'block', overflow: 'visible' } },
          [0.25, 0.5, 0.75].map((f) => h('line', { key: f, x1: 0, x2: W, y1: padT + (1 - f) * (H - padT - padB), y2: padT + (1 - f) * (H - padT - padB), stroke: C.border1, strokeWidth: 1, strokeDasharray: '3 3', vectorEffect: 'non-scaling-stroke' })),
          h('path', { d: area, fill: mix(13, C.brand), stroke: 'none' }),
          h('path', { d: line, fill: 'none', stroke: C.brand, strokeWidth: 1.6, strokeLinejoin: 'round', strokeLinecap: 'round', vectorEffect: 'non-scaling-stroke' }),
          n ? h('circle', { cx: xs(peak), cy: ys(points[peak][1]), r: 2.6, fill: C.brand, stroke: C.layer1, strokeWidth: 1.2, vectorEffect: 'non-scaling-stroke' }) : null,
          n ? points.map((p, i) => h('rect', {
            key: i, x: xs(i) - (W / Math.max(1, n)) / 2, y: 0, width: Math.max(2, W / Math.max(1, n)), height: H, fill: 'transparent',
            onMouseEnter: () => setHover(i), onMouseLeave: () => setHover(null),
          })) : null),
        hover != null && points[hover] ? h('div', {
          style: {
            position: 'absolute', top: 0, left: `${(hover / Math.max(1, n - 1)) * 100}%`, transform: 'translate(-50%,-100%)',
            background: C.layer1, border: `1px solid ${C.border2}`, borderRadius: 5, padding: '1px 5px', fontSize: FS.tiny,
            color: C.text, boxShadow: '0 4px 12px rgba(0,0,0,.18)', whiteSpace: 'nowrap', pointerEvents: 'none', ...mono,
          },
        }, `${points[hover][0]} · ${points[hover][1]}`) : null,
        h('div', { style: { display: 'flex', justifyContent: 'space-between', fontSize: FS.tiny, color: C.text2, marginTop: -4 } },
          h('span', null, n ? points[0][0] : ''),
          h('span', null, n ? points[n - 1][0] : '')))
    }

    function dailySeries(rows, days, field) {
      const today = Math.floor(Date.now() / DAY_MS) * DAY_MS
      const buckets = new Map()
      for (let i = days - 1; i >= 0; i--) {
        const d = today - i * DAY_MS
        buckets.set(d, 0)
      }
      let outside = 0
      for (const r of rows) {
        const d = parseDay(r[field || 'published'])
        if (d == null) { outside++; continue }
        if (buckets.has(d)) buckets.set(d, buckets.get(d) + 1)
      }
      const fmt = (d) => {
        const x = new Date(d)
        return `${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`
      }
      return { points: Array.from(buckets.entries()).map(([d, v]) => [fmt(d), v]), outside }
    }

    // VulTi KPI card: clickable shortcut into the related domain tab.
    function KpiCard({ label, n, tone, onClick, hint }) {
      const [hov, setHov] = React.useState(false)
      const interactive = !!onClick
      const style = {
        background: C.layer1, border: `1px solid ${tone && n > 0 ? mix(28, tone) : C.border1}`, borderRadius: 8,
        padding: '7px 11px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: 1,
        cursor: interactive ? 'pointer' : 'default', transition: 'border-color .15s, box-shadow .15s, transform .15s',
        boxShadow: hov ? '0 3px 12px rgba(0,0,0,.08)' : 'none',
        transform: hov && interactive ? 'translateY(-1px)' : 'none',
      }
      return h('div', {
        style, onClick, title: hint || undefined,
        onMouseEnter: () => setHov(true), onMouseLeave: () => setHov(false),
      },
        h('div', { style: { fontSize: FS.xs, color: C.text2, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', display: 'flex', alignItems: 'center', gap: 4 } },
          tone && n > 0 ? h('span', { style: { width: 6, height: 6, borderRadius: 3, background: tone, flexShrink: 0 } }) : null,
          h('span', { style: { overflow: 'hidden', textOverflow: 'ellipsis' } }, label),
          interactive ? h(Icon, { name: 'chevronRight', size: 11, style: { marginLeft: 'auto', opacity: hov ? 0.9 : 0.4, flexShrink: 0 } }) : null),
        h('div', { style: { ...mono, fontSize: 20, lineHeight: '25px', fontWeight: 650, color: n ? (tone || C.text) : C.text2 } }, fmtNum(n, 0)))
    }

    function VulTiBoard({ payload }) {
      const snaps = Array.isArray(payload.snapshots) ? payload.snapshots : []
      const [vtHidden, setVtHidden] = React.useState(() => loadHiddenCols('vul-ti', 'vt-all', null))
      const toggleVtCol = (field) => setVtHidden((h0) => {
        const n = new Set(h0)
        if (n.has(field)) n.delete(field); else n.add(field)
        try { localStorage.setItem(LS_COLS('vul-ti', 'vt-all'), JSON.stringify([...n])) } catch {}
        return n
      })
      const [snapIdx, setSnapIdx] = React.useState(-1)
      const [tab, setTab] = React.useState('vulns')
      const [group, setGroup] = React.useState(0)
      const [span, setSpan] = React.useState(30)
      const [sevF, setSevF] = React.useState(null)
      const [prodF, setProdF] = React.useState(null)
      const [topRef, topW] = useElWidth()
      const [kpiRef, kpiW] = useElWidth()
      const D = (snapIdx < 0 ? payload.object : snaps[snapIdx] && snaps[snapIdx].snapshot) || payload.object || { vulns: payload.records || [] }
      const tdef = VT_TABS.find((t) => t.key === tab) || VT_TABS[0]
      const rows = (Array.isArray(D[tdef.dkey]) ? D[tdef.dkey] : []).filter((r) => r && typeof r === 'object')
      const groups = tdef.filterGroups ? tdef.filterGroups.filter((g) => rows.some((r) => g.test(r)) || g.test(rows[0] || {})) : null
      const gIdx = groups && groups.length > 1 ? Math.min(group, groups.length - 1) : 0
      const crossFiltered = tab === 'vulns' && !!(sevF || prodF)
      const baseShown = groups && groups.length > 1 ? rows.filter(groups[gIdx].test) : rows
      const shown = crossFiltered
        ? baseShown.filter((r) => (!sevF || String(r.sev || '').trim() === sevF) && (!prodF || String(r.prod || '') === prodF))
        : baseShown
      const cur = (D.vulns || [])
      const since7 = Math.floor(Date.now() / DAY_MS) * DAY_MS - 7 * DAY_MS
      const kpi = [
        { n: cur.length, l: { zh: '漏洞总数', en: 'Total vulns' }, tab: 'vulns' },
        { n: cur.filter((v) => { const d = parseDay(v.published); return d != null && d >= since7 }).length, l: { zh: '7日新增', en: 'New 7d' }, tab: 'vulns' },
        { n: cur.filter((v) => v.kev).length, l: { zh: '在野利用 KEV', en: 'KEV' }, tone: C.error, tab: 'kev' },
        { n: cur.filter((v) => Array.isArray(v.exploits) && v.exploits.length).length, l: { zh: '关联 PoC/EXP', en: 'PoC/EXP' }, tone: C.warn, tab: 'vulns' },
        { n: (D.ransom || []).length, l: { zh: '勒索·APT', en: 'Ransom/APT' }, tab: 'ransom' },
        { n: (D.leaks || []).length, l: { zh: '数据泄露', en: 'Leaks' }, tab: 'leaks' },
      ]
      const top10 = (D.productTop10 || []).slice(0, 10).map((p) => [String(p.name || p.label || '?'), p.count || 0])
      const sevOrder = ['严重', '高危', '中危', '低危', '信息']
      const sevColor = { '严重': C.error, '高危': C.warn, '中危': C.brand, '低危': C.success, '信息': C.idle }
      const sevCount = {}
      for (const v of cur) { const k = String(v.sev || '').trim() || '未定级'; sevCount[k] = (sevCount[k] || 0) + 1 }
      const sevEn = { '严重': 'Critical', '高危': 'High', '中危': 'Medium', '低危': 'Low', '信息': 'Info', '未定级': 'Unrated' }
      const sevEntries = Object.keys(sevCount)
        .sort((a, b) => { const ia = sevOrder.indexOf(a), ib = sevOrder.indexOf(b); return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) })
        .map((k) => [LANG === 'zh' ? k : (sevEn[k] || k), sevCount[k], sevColor[k] || C.text2])
      const sevByLabel = {}
      for (const k of Object.keys(sevCount)) sevByLabel[LANG === 'zh' ? k : (sevEn[k] || k)] = k
      const series = dailySeries(cur, span, 'published')
      const spanItems = [{ value: 7, label: '7d' }, { value: 14, label: '14d' }, { value: 30, label: '30d' }, { value: 90, label: '90d' }]
      const tabItems = VT_TABS.map((t) => ({ value: t.key, label: LANG === 'zh' ? t.zh : t.en, icon: t.icon, count: Array.isArray(D[t.dkey]) ? D[t.dkey].length : 0 }))
      const snapItems = [{ value: -1, label: LANG === 'zh' ? '当前' : 'current', icon: 'clock' }].concat(
        snaps.map((x, i) => ({ value: i, label: String(x.label || x.date || i).slice(5, 16), title: x.label || x.date })))
      const clearFilters = () => { setSevF(null); setProdF(null) }
      const cardPad = '8px 10px'
      const filterChips = []
      if (crossFiltered) {
        if (sevF) filterChips.push({ key: 'sev', text: `${tt('sevFilter')}: ${sevF}`, clear: () => setSevF(null) })
        if (prodF) filterChips.push({ key: 'prod', text: `${tt('prodFilter')}: ${prodF}`, clear: () => setProdF(null) })
      }
      return h('div', { style: { display: 'flex', flexDirection: 'column', gap: 8, minWidth: 0 } },
        // row 1: KPI strip (cards jump to their domain tab); 6/3/2 columns by measured width
        h('div', { ref: kpiRef, style: { display: 'grid', gridTemplateColumns: `repeat(${kpiW >= 700 ? 6 : kpiW >= 340 ? 3 : 2}, 1fr)`, gap: 7 } },
          ...kpi.map((k, i) => h(KpiCard, {
            key: i, label: pick(k.l), n: k.n, tone: k.tone,
            onClick: k.tab && k.tab !== tab ? () => { setTab(k.tab); setGroup(0); clearFilters() } : k.tab ? () => clearFilters() : undefined,
            hint: k.tab ? `${tt('openTabHint')}: ${LANG === 'zh' ? (VT_TABS.find((t) => t.key === k.tab) || {}).zh : (VT_TABS.find((t) => t.key === k.tab) || {}).en}` : null,
          }))),
        // row 2: three insight cards — severity mix, daily trend, product TOP10
        h('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(244px, 1fr))', gap: 8, alignItems: 'stretch' } },
          h(Section, {
            title: tt('severityMix'), icon: 'shield', pad: cardPad,
            hint: LANG === 'zh' ? '点击图例联动下方表格' : 'click legend to filter',
          },
            h('div', { ref: topRef },
              h(Donut, {
                entries: sevEntries, total: cur.length, size: 124, thickness: 14,
                selected: sevF ? (LANG === 'zh' ? sevF : sevEn[sevF] || sevF) : null,
                onSelect: (label) => { const raw = sevByLabel[label]; setSevF(raw === sevF ? null : raw); setTab('vulns'); setGroup(0) },
              }))),
          h(Section, {
            title: LANG === 'zh' ? '漏洞情报趋势' : 'Vuln trend', icon: 'activity', pad: cardPad,
            right: h(Seg, { items: spanItems, value: span, onChange: setSpan, size: 'sm' }),
          },
            h(Sparkline, { points: series.points, height: 104 }),
            series.outside ? h('div', { style: { fontSize: FS.tiny, color: C.text2, marginTop: 2 } }, (LANG === 'zh' ? `窗口外 ${series.outside} 条未计入` : `${series.outside} outside window`)) : null),
          h(Section, {
            title: LANG === 'zh' ? '产品 TOP10' : 'Top 10 products', icon: 'database', pad: cardPad,
            hint: LANG === 'zh' ? '点击条目筛选漏洞表' : 'click a bar to filter',
            right: h('span', { style: { fontSize: FS.tiny, color: C.text2, ...mono } }, `${top10.reduce((a, x) => a + x[1], 0)}`),
          },
            top10.length ? h(Bars, {
              entries: top10, max: top10[0] ? top10[0][1] : 1, labelWidth: 84,
              columns: topW >= 560 ? 2 : 1,
              selected: prodF,
              onBarClick: (label) => { setProdF(label === prodF ? null : label); setTab('vulns'); setGroup(0) },
            })
              : h(EmptyState, { icon: 'inbox', title: tt('emptyView'), compact: true }))),
        // row 3: domain tabs + snapshot picker
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
          h(Seg, { items: tabItems, value: tab, onChange: (k) => { setTab(k); setGroup(0); clearFilters() } }),
          h('span', { style: { flex: 1 } }),
          snaps.length ? h(Seg, { items: snapItems, value: snapIdx, onChange: (v) => setSnapIdx(Number(v)), size: 'sm' }) : null),
        // cross-filter chips (donut / top10 → table)
        filterChips.length ? h('div', { style: { display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' } },
          h(Icon, { name: 'filter', size: 13, style: { color: C.brand } }),
          ...filterChips.map((c) => h('span', {
            key: c.key,
            style: { display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: FS.xs, color: C.brand, background: mix(9, C.brand), border: `1px solid ${mix(32, C.brand)}`, borderRadius: 6, padding: '2px 4px 2px 8px' },
          },
            c.text,
            h('button', {
              type: 'button', className: 'sk-focus', onClick: c.clear, 'aria-label': tt('clear'),
              style: { border: 'none', background: 'transparent', color: C.brand, cursor: 'pointer', padding: 2, display: 'inline-flex', borderRadius: 4 },
            }, h(Icon, { name: 'x', size: 11, stroke: 2 })))),
          h(Btn, { kind: 'ghost', onClick: clearFilters, style: { padding: '2px 7px', fontSize: FS.xs, color: C.text2 } }, tt('clear'))) : null,
        groups && groups.length > 1 ? h(Seg, {
          items: groups.map((g, i) => ({ value: i, label: LANG === 'zh' ? g.zh : g.en, count: rows.filter(g.test).length })),
          value: gIdx, onChange: setGroup, size: 'sm',
        }) : null,
        rows.length === 0
          ? h(EmptyState, { icon: 'inbox', title: tt('emptyNoDataTitle'), hint: tt('emptyNoDataHint') })
          : h(ViewBoundary, { key: `${tab}:${snapIdx}:${gIdx}` },
              h(TableView, {
                view: { id: `vt-${tab}`, columns: tdef.cols, searchFields: tdef.search, defaultSort: tdef.sort, pageSize: 25, dateField: tdef.dfield || null },
                records: shown, sourceId: 'vul-ti', hidden: vtHidden, onToggleHidden: toggleVtCol })))
    }

    // ----------------------------------------------------------------- masthead
    function SourceTabs({ sources, active, onSelect, onConfigure, onRefresh, onImport, onManage }) {
      const cur = sources.find((s) => s.id === active) || null
      const run = (cur && cur.refreshRun) || null
      const running = run && run.status === 'running'
      const canRefresh = cur && cur.status !== 'error' && cur.refresh && cur.refresh.manual !== false && !running
      return h('div', {
        style: {
          display: 'flex', alignItems: 'center', gap: 10, padding: '7px 14px', borderBottom: `1px solid ${C.border1}`,
          background: C.layer1, position: 'sticky', top: 0, zIndex: 30, flexWrap: 'nowrap', minWidth: 0,
        },
      },
        h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: 7, flexShrink: 0, marginRight: 2 } },
          h('span', { style: { width: 24, height: 24, borderRadius: 7, background: mix(12, C.brand), color: C.brand, display: 'inline-flex', alignItems: 'center', justifyContent: 'center' } },
            h(Icon, { name: 'shieldGrid', size: 15 })),
          h('span', { style: { fontSize: 13.5, fontWeight: 700, letterSpacing: 0.2, color: C.text } }, 'SecKanban')),
        h(Seg, {
          items: sources.map((s) => ({
            value: s.id,
            label: pick(s.label) || s.id,
            count: s.count == null ? null : s.count,
            error: s.status === 'error',
            title: s.status === 'error' ? s.error : `${pick(s.label) || s.id}${s.updatedAt ? ' · ' + relTime(s.updatedAt) : ''}`,
          })),
          value: active, onChange: onSelect,
        }),
        h('span', { style: { flex: 1 } }),
        h(Btn, { kind: 'icon', icon: 'refresh', title: running ? tt('refreshing') : tt('refresh'), busy: !!running, disabled: !canRefresh && !running, onClick: () => canRefresh && onRefresh(cur), style: canRefresh && !running ? { color: C.brand, background: mix(8, C.brand) } : undefined }),
        h(Btn, { kind: 'icon', icon: 'plus', title: tt('importSkill'), onClick: onImport }),
        h(Btn, { kind: 'icon', icon: 'sliders', title: tt('configure'), onClick: onConfigure }),
        h(Btn, { kind: 'icon', icon: 'table', title: tt('manageSources'), onClick: onManage }))
    }

    // One dense strip: what am I looking at, how fresh is it, is anything running.
    function ContextStrip({ source, meta, st, run, refreshMsg, onRetry, onClearMsg, copied, onCopySid }) {
      const chip = (txt, tone, title) => h('span', { title: title || undefined, style: { fontSize: FS.xs, color: tone || C.text2, ...mono, whiteSpace: 'nowrap' } }, txt)
      const sep = h('span', { style: { width: 1, height: 10, background: C.border2, flexShrink: 0 } })
      const metaBits = []
      if (meta && meta.count != null) metaBits.push(chip(`${fmtNum(meta.count, 0)} ${tt('records')}`, C.text))
      if (meta && meta.updatedAt) metaBits.push(chip(`${tt('updated')} ${relTime(meta.updatedAt)}`, null, meta.updatedAt))
      if (meta && meta.file) metaBits.push(chip(String(meta.file).split('/').pop(), null, String(meta.file)))
      const auto = source && source.refresh && source.refresh.auto
      if (auto && auto.enabled) metaBits.push(h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: 3, fontSize: FS.xs, color: C.idle, ...mono, whiteSpace: 'nowrap' } },
        h(Icon, { name: 'clock', size: 11 }),
        auto.everyHours ? `/${auto.everyHours}h` : (auto.time || '')))
      const dot = source && source.dataStatus === 'missing' ? C.warn : st && st.error ? C.error : C.success
      return h('div', {
        'aria-live': 'polite',
        style: { display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', padding: '5px 14px', fontSize: FS.xs, color: C.text2, borderBottom: `1px solid ${C.border1}`, background: C.base, minHeight: 28, minWidth: 0 },
      },
        source && source.label ? h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: FS.md, fontWeight: 600, color: C.text } },
          h('span', { title: st && st.error ? st.error : source.dataStatus === 'missing' ? tt('noData') : tt('mgrNoProblems'), style: { width: 6, height: 6, borderRadius: 3, background: dot, flexShrink: 0 } }),
          pick(source.label)) : null,
        metaBits.length ? h('span', { style: { display: 'inline-flex', gap: 10, alignItems: 'center' } },
          ...metaBits.reduce((acc, x, i) => (i ? acc.push(sep, x) : acc.push(x), acc), [])) : null,
        source && source.dataStatus === 'missing' ? h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: 4, color: C.warn } },
          h(Icon, { name: 'alert', size: 12 }), tt('noData')) : null,
        st && st.error ? h('span', { style: { display: 'inline-flex', gap: 6, alignItems: 'center', color: C.error } },
          h(Icon, { name: 'alert', size: 12 }),
          h('span', { style: { maxWidth: 320, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }, title: st.error }, `${tt('errorLoad')}: ${st.error}`),
          h(Btn, { kind: 'ghost', icon: 'refresh', onClick: onRetry, style: { color: C.brand, padding: '1px 6px', fontSize: FS.xs } }, tt('retry'))) : null,
        refreshMsg ? h('span', { style: { display: 'inline-flex', gap: 6, alignItems: 'center', color: refreshMsg.kind === 'error' ? C.error : refreshMsg.kind === 'warn' ? C.warn : C.success } },
          h(Icon, { name: refreshMsg.kind === 'error' ? 'alert' : 'check', size: 12 }),
          h('span', { style: { maxWidth: 240, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } }, refreshMsg.text),
          h(Btn, { kind: 'icon', icon: 'x', title: tt('importClose'), onClick: onClearMsg, style: { width: 20, height: 20 } })) : null,
        h('span', { style: { flex: 1 } }),
        run && run.sessionId ? h('span', { style: { display: 'inline-flex', gap: 6, alignItems: 'center' } },
          run.status === 'running' ? h('span', { style: { display: 'inline-flex', gap: 5, alignItems: 'center', color: C.brand } },
            h('span', { style: { width: 6, height: 6, borderRadius: 3, background: C.brand, animation: 'skpulse 1.2s ease-in-out infinite' } }), tt('refreshing')) : null,
          run.status === 'blocked' ? h('span', { style: { display: 'inline-flex', gap: 4, alignItems: 'center', color: C.warn } },
            h(Icon, { name: 'alert', size: 12 }), tt('refreshBlocked')) : null,
          run.status === 'error' ? h('span', { style: { display: 'inline-flex', gap: 4, alignItems: 'center', color: C.error }, title: run.lastError },
            h(Icon, { name: 'alert', size: 12 }), (run.lastError || 'error').slice(0, 48)) : null,
          h('code', { title: tt('sessionHint'), style: { ...mono, fontSize: FS.tiny, color: C.text2, background: C.layer2, border: `1px solid ${C.border1}`, borderRadius: 4, padding: '0 4px' } }, String(run.sessionId).slice(0, 8)),
          h(Btn, { kind: 'icon', icon: copied ? 'check' : 'copy', title: copied ? tt('copied') : tt('copySid'), onClick: onCopySid, style: { width: 20, height: 20, color: copied ? C.success : C.text2 } })) : null)
    }

    // ------------------------------------------------------------ configure panel
    function ConfigurePopover({ source, enabled, onChange, close, refetchSources }) {
      useEscape(close)
      const manifestAuto = (source.refresh && source.refresh.auto) || null
      const eff = source.settings && source.settings.auto ? source.settings.auto : manifestAuto
      const [autoOn, setAutoOn] = React.useState(!!(eff && eff.enabled))
      const [autoTime, setAutoTime] = React.useState((eff && eff.time) || '10:00')
      const [autoBusy, setAutoBusy] = React.useState(false)
      const [autoMsg, setAutoMsg] = React.useState(null)
      const saveAuto = async () => {
        setAutoBusy(true); setAutoMsg(null)
        try {
          const r = await fetch(`/seckanban/api/settings/${encodeURIComponent(source.id)}`, {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ auto: { enabled: autoOn, time: /^\d{2}:\d{2}$/.test(autoTime) ? autoTime : '10:00', timeZone: (eff && eff.timeZone) || 'Asia/Shanghai' } }),
          })
          const j = await r.json()
          setAutoMsg(j && j.ok ? tt('saved') : `HTTP ${r.status}`)
          if (j && j.ok && refetchSources) refetchSources()
        } catch (e) { setAutoMsg(String((e && e.message) || e)) }
        setAutoBusy(false)
      }
      const [hiddenList, setHiddenList] = React.useState([])
      const [manageBusy, setManageBusy] = React.useState(false)
      const [confirmDel, setConfirmDel] = React.useState(null)
      React.useEffect(() => {
        let dead = false
        fetch('/seckanban/api/sources/hidden').then((r) => r.ok ? r.json() : { sources: [] })
          .then((j) => { if (!dead) setHiddenList((j && j.sources) || []) })
          .catch(() => {})
        return () => { dead = true }
      }, [])
      const postManage = async (id, action) => {
        setManageBusy(true)
        try {
          const r = await fetch(`/seckanban/api/source/${encodeURIComponent(id)}/manage`, {
            method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ action }),
          })
          const j = await r.json()
          if (j && j.ok) {
            if (action === 'hide') setHiddenList((l) => [{ id, label: source.label, order: source.order ?? 999 }, ...l.filter((x) => x.id !== id)])
            else setHiddenList((l) => l.filter((x) => x.id !== id))
            setConfirmDel(null)
            if (refetchSources) refetchSources()
            if (action === 'hide') close()
          } else {
            setAutoMsg((j && j.error) || `HTTP ${r.status}`)
          }
        } catch (e) { setAutoMsg(String((e && e.message) || e)) }
        setManageBusy(false)
      }
      const move = (vid, d) => {
        const arr = [...enabled]
        const i = arr.indexOf(vid)
        const j = i + d
        if (i < 0 || j < 0 || j >= arr.length) return
        ;[arr[i], arr[j]] = [arr[j], arr[i]]
        onChange(arr)
      }
      const toggle = (vid) => onChange(enabled.includes(vid) ? enabled.filter((x) => x !== vid) : [...enabled, vid])
      const pool = source.views || []
      const ordered = [...enabled.map((id) => pool.find((v) => v.id === id)).filter(Boolean),
        ...pool.filter((v) => !enabled.includes(v.id))]
      const input = { ...inlineInput, minWidth: 60, fontSize: FS.xs, textAlign: 'center' }
      const groupTitle = { display: 'flex', alignItems: 'center', gap: 6, fontSize: FS.xs, fontWeight: 650, color: C.text2, letterSpacing: 0.4, marginBottom: 6 }
      return h('div', { style: { position: 'fixed', inset: 0, zIndex: 86 }, onClick: close },
        h('div', {
          role: 'dialog', 'aria-modal': true, 'aria-label': tt('configure'), onClick: (e) => e.stopPropagation(),
          style: {
            background: C.layer1, border: `1px solid ${C.border2}`, borderRadius: 10, boxShadow: '0 12px 32px rgba(0,0,0,.22)',
            position: 'absolute', right: 16, top: 56, width: 400, maxHeight: '76vh', overflow: 'auto',
            animation: 'skpop .16s ease-out',
          },
        },
          h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, padding: '10px 14px', borderBottom: `1px solid ${C.border1}`, position: 'sticky', top: 0, background: C.layer1, zIndex: 1 } },
            h(Icon, { name: 'sliders', size: 14, style: { color: C.text2 } }),
            h('span', { style: F.title }, tt('configure')),
            h('span', { style: F.sub }, pick(source.label)),
            h('span', { style: { flex: 1 } }),
            h(Btn, { kind: 'icon', icon: 'x', title: tt('importClose'), onClick: close })),
          h('div', { style: { padding: '12px 14px 14px', display: 'flex', flexDirection: 'column', gap: 12 } },
            // auto refresh
            h('div', null,
              h('div', { style: groupTitle }, tt('autoTitle')),
              h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' } },
                h(Switch, { checked: autoOn, onChange: setAutoOn, label: tt('autoOn') }),
                h('span', { style: { fontSize: FS.md, color: autoOn ? C.text : C.text2 } }, tt('autoOn')),
                autoOn ? h('span', { style: { display: 'inline-flex', alignItems: 'center', gap: 4, color: C.text2 } },
                  tt('autoAt'),
                  h('input', { value: autoTime, onChange: (e) => setAutoTime(e.target.value), style: input, 'aria-label': 'HH:MM', className: 'sk-focus' })) : null,
                h('span', { style: { flex: 1 } }),
                h(Btn, { kind: 'primary', busy: autoBusy, disabled: autoBusy, onClick: saveAuto, style: { padding: '3px 12px' } }, tt('save'))),
              autoMsg ? h('div', { style: { fontSize: FS.xs, color: C.success, marginTop: 5 } }, autoMsg) : null),
            // view pool
            h('div', { style: { borderTop: `1px solid ${C.border1}`, paddingTop: 10 } },
              h('div', { style: groupTitle }, LANG === 'zh' ? '看板视图（勾选启用，↑↓ 排序）' : 'Board views (enable, reorder)'),
              h('div', { style: { display: 'flex', flexDirection: 'column', gap: 1 } },
                ...ordered.map((v) =>
                  h('div', { key: v.id, style: { display: 'flex', alignItems: 'center', gap: 8, padding: '3px 2px', borderRadius: 6 } },
                    h('label', { style: { display: 'flex', alignItems: 'center', gap: 7, flex: 1, fontSize: FS.md, cursor: 'pointer', minWidth: 0, color: enabled.includes(v.id) ? C.text : C.text2 } },
                      h('input', { type: 'checkbox', checked: enabled.includes(v.id), onChange: () => toggle(v.id), style: { accentColor: C.brand, margin: 0 } }),
                      h('span', { style: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } }, pick(v.title) || v.id),
                      h('span', { style: { color: C.text2, fontSize: FS.tiny, border: `1px solid ${C.border1}`, borderRadius: 4, padding: '0 4px', flexShrink: 0 } }, v.type)),
                    enabled.includes(v.id) ? h('span', { style: { display: 'inline-flex', gap: 2 } },
                      h(Btn, { kind: 'icon', icon: 'chevronUp', title: 'up', disabled: enabled.indexOf(v.id) === 0, onClick: () => move(v.id, -1), style: { width: 22, height: 22 } }),
                      h(Btn, { kind: 'icon', icon: 'chevronDown', title: 'down', disabled: enabled.indexOf(v.id) === enabled.length - 1, onClick: () => move(v.id, 1), style: { width: 22, height: 22 } })) : null))),
              h('div', { style: { fontSize: FS.tiny, color: C.text2, lineHeight: '14px', opacity: 0.85, marginTop: 7 } }, tt('viewsNote'))),
            // manage
            h('div', { style: { borderTop: `1px solid ${C.border1}`, paddingTop: 10 } },
              h('div', { style: { ...groupTitle, justifyContent: 'space-between' } },
                h('span', null, tt('manageTitle')),
                h(Btn, {
                  kind: 'soft', icon: 'eye', busy: manageBusy, disabled: manageBusy,
                  onClick: () => postManage(source.id, 'hide'), style: { padding: '2px 8px', fontSize: FS.xs },
                }, tt('hideTab'))),
              h('div', { style: { ...F.sub, marginBottom: 4 } }, tt('hiddenTitle')),
              hiddenList.length === 0 ? h('div', { style: F.sub }, tt('noHidden')) : null,
              h('div', { style: { display: 'flex', flexDirection: 'column', gap: 2 } },
                ...hiddenList.map((x) =>
                  h('div', { key: x.id, style: { display: 'flex', alignItems: 'center', gap: 8, padding: '3px 0', fontSize: FS.md } },
                    h('span', { style: { flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } }, pick(x.label) || x.id),
                    h(Btn, { kind: 'soft', disabled: manageBusy, onClick: () => postManage(x.id, 'restore'), style: { padding: '1px 8px', fontSize: FS.xs } }, tt('restore')),
                    confirmDel === x.id
                      ? h(Btn, {
                        kind: 'danger', disabled: manageBusy, onClick: () => postManage(x.id, 'delete'), style: { padding: '1px 8px', fontSize: FS.xs },
                      }, tt('confirmRemove'))
                      : h(Btn, { kind: 'ghost', icon: 'trash', disabled: manageBusy, onClick: () => setConfirmDel(x.id), title: tt('remove'), style: { color: C.error, width: 24, height: 24 } }))),
                h('div', { style: { marginTop: 5, fontSize: FS.tiny, color: C.text2, lineHeight: '14px', opacity: 0.85 } }, tt('manageNote')))))))
    }

    // ------------------------------------------------------------- import wizard
    function Steps({ current, failed }) {
      const items = [tt('stepPath'), tt('stepAnalyze'), tt('stepReview')]
      return h('div', { style: { display: 'flex', alignItems: 'center', gap: 6, marginBottom: 12 } },
        ...items.map((label, i) => {
          const state = i < current ? 'done' : i === current ? (failed ? 'error' : 'active') : 'todo'
          return h('div', { key: label, style: { display: 'flex', alignItems: 'center', gap: 6, flex: i < items.length - 1 ? 1 : '0 0 auto' } },
            h('span', {
              style: {
                width: 20, height: 20, borderRadius: '50%', flexShrink: 0, display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                fontSize: FS.xs, fontWeight: 650, ...mono,
                background: state === 'done' ? mix(14, C.success) : state === 'active' ? mix(12, C.brand) : state === 'error' ? mix(12, C.error) : C.layer2,
                color: state === 'done' ? C.success : state === 'active' ? C.brand : state === 'error' ? C.error : C.text2,
                border: `1px solid ${state === 'done' ? mix(36, C.success) : state === 'active' ? mix(36, C.brand) : state === 'error' ? mix(36, C.error) : C.border1}`,
              },
            }, state === 'done' ? h(Icon, { name: 'check', size: 11, stroke: 2.2 }) : i + 1),
            h('span', { style: { fontSize: FS.xs, color: state === 'todo' ? C.text2 : C.text, fontWeight: state === 'active' ? 650 : 400, whiteSpace: 'nowrap' } }, label),
            i < items.length - 1 ? h('span', { style: { flex: 1, height: 1, background: i < current ? mix(36, C.success) : C.border1, margin: '0 4px' } }) : null)
        }))
    }
    function ImportDialog({ close, onAdopted, onAdoptedRefresh }) {
      const [pathText, setPathText] = React.useState('')
      const [idText, setIdText] = React.useState('')
      const [run, setRun] = React.useState(null)
      const [err, setErr] = React.useState(null)
      const [busy, setBusy] = React.useState(false)
      const pollRef = React.useRef(null)
      const stop = () => { if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null } }
      React.useEffect(() => () => stop(), [])
      const start = async () => {
        stop(); setErr(null); setRun(null); setBusy(true)
        try {
          const p = pathText.trim()
          const body = {}
          if (/\.zip$/i.test(p)) body.zipPath = p
          else body.dirPath = p
          if (idText.trim()) body.id = idText.trim()
          const r = await fetch('/seckanban/api/import', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })
          const j = await r.json()
          if (!j.ok) { setErr(j.error || `HTTP ${r.status}`); setBusy(false); return }
          setRun({ id: j.id, status: 'unpacking' })
          pollRef.current = setInterval(async () => {
            try {
              const rr = await fetch(`/seckanban/api/import/${encodeURIComponent(j.id)}`)
              const s = await rr.json()
              if (rr.ok) {
                setRun(s)
                if (s.status === 'ready' || s.status === 'failed' || s.status === 'adopted') stop()
              } else if (rr.status === 404) { stop(); setErr(s.error || 'import run lost') }
            } catch {}
          }, 3000)
        } catch (e) { setErr(String((e && e.message) || e)) }
        setBusy(false)
      }
      const act = async (verb) => {
        if (!run) return
        setBusy(true)
        try {
          const r = await fetch(`/seckanban/api/import/${encodeURIComponent(run.id)}/${verb}`, { method: 'POST' })
          const j = await r.json()
          if (j.ok) {
            if (verb === 'adopt') { onAdoptedRefresh && onAdoptedRefresh(); close() }
            else close()
          } else setErr(j.error || `HTTP ${r.status}`)
        } catch (e) { setErr(String((e && e.message) || e)) }
        setBusy(false)
      }
      const st = run && run.status
      const draft = run && run.draft
      const step = !run ? 0 : st === 'unpacking' || st === 'analyzing' ? 1 : 2
      const wide = { flex: 1 }
      return h(Modal, { width: 560, title: tt('importTitle'), onClose: close, zIndex: 90 },
        h(Steps, { current: step, failed: st === 'failed' }),
        // step 1: package path
        !run ? h('div', { style: { display: 'flex', flexDirection: 'column', gap: 8 } },
          h('label', { style: { display: 'block', ...F.sub } }, tt('importPath')),
          h('input', {
            value: pathText, autoFocus: true, className: 'sk-focus',
            onChange: (e) => setPathText(e.target.value), placeholder: '/Users/…/skill-v1.0.zip',
            style: { ...inlineInput, width: '100%', boxSizing: 'border-box', padding: '5px 9px', fontSize: FS.md },
          }),
          h('label', { style: { display: 'block', ...F.sub } }, tt('importId')),
          h('input', { value: idText, onChange: (e) => setIdText(e.target.value), placeholder: 'auto', className: 'sk-focus', style: { ...inlineInput, width: '100%', boxSizing: 'border-box', padding: '5px 9px', fontSize: FS.md } }),
          h('div', { style: { display: 'flex', gap: 8, marginTop: 4, alignItems: 'center' } },
            h(Btn, { kind: 'primary', busy, disabled: busy || !pathText.trim(), onClick: start, style: wide }, tt('importStart'))),
          err ? h('div', { style: { fontSize: FS.xs, color: C.error } }, err) : null) : null,
        // step 2: analysis running
        run && (st === 'unpacking' || st === 'analyzing') ? h('div', { style: { padding: 12, background: C.layer2, border: `1px solid ${C.border1}`, borderRadius: 8, fontSize: FS.md, display: 'flex', flexDirection: 'column', gap: 6 } },
          h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, color: C.text } },
            h(Icon, { name: 'refresh', size: 14, style: { color: C.brand, animation: 'skspin 1s linear infinite' } }),
            st === 'unpacking' ? tt('importUnpack') : tt('importAnalyze')),
          run.sessionId ? h('div', { style: { fontSize: FS.tiny, color: C.text2 } },
            `${tt('sessionHint')} `, h('code', { style: mono }, run.sessionId)) : null) : null,
        // step 2 failed
        st === 'failed' ? h('div', { style: { padding: 12, background: mix(8, C.error), border: `1px solid ${mix(30, C.error)}`, borderRadius: 8, color: C.error, fontSize: FS.sm, display: 'flex', gap: 8 } },
          h(Icon, { name: 'alert', size: 15, style: { flexShrink: 0, marginTop: 1 } }),
          h('div', null,
            h('div', { style: { fontWeight: 650 } }, tt('importFailed')),
            h('div', { style: { color: C.text2, marginTop: 2, wordBreak: 'break-word' } }, run.error || ''),
            run.sessionNote ? h('div', { style: { marginTop: 4, color: C.text2 } }, run.sessionNote) : null)) : null,
        // step 3: draft review
        (st === 'ready' || st === 'adopted') && draft ? h('div', null,
          h('div', { style: { fontWeight: 650, marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 } },
            h(Icon, { name: 'check', size: 14, style: { color: C.success } }), tt('importReady')),
          h('div', { style: { background: C.layer2, border: `1px solid ${C.border1}`, borderRadius: 8, padding: 10 } },
            h('div', { style: { display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '5px 12px', fontSize: FS.md } },
              h('span', { style: { color: C.text2 } }, 'id'), h('code', { style: mono }, String(draft.id)),
              h('span', { style: { color: C.text2 } }, 'label'), h('span', null, pick(draft.label)),
              h('span', { style: { color: C.text2 } }, tt('importDraftData')),
              h('span', { style: { ...mono, wordBreak: 'break-all' } },
                String((draft.data && draft.data.file) || ''), ' · ', String((draft.data && draft.data.arrayPointer) || ''),
                draft.dataExists ? h('span', { style: { color: C.success } }, ` ✓ ${tt('importDraftExists')}`) : h('span', { style: { color: C.warn } }, ` ⚠ ${tt('importDraftMissing')}`)),
              h('span', { style: { color: C.text2 } }, tt('importDraftViews')),
              h('span', null, `${(draft.views || []).length}: ${(draft.views || []).map((v) => pick(v.title) || v.id).join(' / ')}`),
              h('span', { style: { color: C.text2 } }, 'workdir'), h('span', { style: { ...mono, wordBreak: 'break-all' } }, String((draft.refresh && draft.refresh.workdir) || '-')))),
          st === 'ready' ? h('div', { style: { display: 'flex', gap: 8, marginTop: 12, alignItems: 'center' } },
            h(Btn, { kind: 'primary', busy, disabled: busy, onClick: () => act('adopt'), style: wide }, tt('importAdopt')),
            h(Btn, { kind: 'soft', disabled: busy, onClick: () => act('discard') }, tt('importDiscard')))
            : h('div', { style: { display: 'flex', alignItems: 'center', gap: 6, marginTop: 12, color: C.success, fontSize: FS.md } },
              h(Icon, { name: 'check', size: 14 }), LANG === 'zh' ? '已启用' : 'adopted')) : null,
        err && run ? h('div', { style: { marginTop: 10, fontSize: FS.xs, color: C.error } }, err) : null)
    }

    // ------------------------------------------------------------ source manager
    // Full CRUD over manifests: list / create / edit / clone / delete + reveal.
    function SourceManager({ close, onChanged }) {
      const [list, setList] = React.useState(null)
      const [err, setErr] = React.useState(null)
      const [busy, setBusy] = React.useState(null)
      const [editing, setEditing] = React.useState(null) // {mode:'create'|'edit', id, form}
      const [confirmDel, setConfirmDel] = React.useState(null)
      const [msg, setMsg] = React.useState(null)
      useEscape(close, !editing)
      const reload = React.useCallback(() => {
        fetch('/seckanban/api/sources/all')
          .then((r) => r.json().then((j) => ({ ok: r.ok, j })))
          .then(({ ok, j }) => { if (!ok) throw new Error(j.error || 'HTTP'); setList(j.sources || []); setErr(null) })
          .catch((e) => setErr(String((e && e.message) || e)))
      }, [])
      React.useEffect(() => { reload() }, [reload])
      const startCreate = () => setEditing({
        mode: 'create',
        id: '',
        form: { id: '', labelZh: '', labelEn: '', order: 60, viewsText: JSON.stringify([
          { type: 'kpi', id: 'kpi-main', cards: [{ label: { zh: '总条数', en: 'Items' }, agg: 'count' }] },
          { type: 'table', id: 'table-main', title: { zh: '数据表', en: 'Records' }, columns: [{ field: 'title', label: { zh: '标题', en: 'Title' }, type: 'text' }], searchFields: ['title'] },
        ], null, 1) },
      })
      const startEdit = (row) => setEditing({
        mode: 'edit', id: row.id,
        form: {
          id: row.id,
          labelZh: (row.label && row.label.zh) || '',
          labelEn: (row.label && row.label.en) || '',
          order: row.order,
          viewsText: JSON.stringify(row.views || [], null, 1),
        },
      })
      const submit = async () => {
        const f = editing.form
        let views
        try { views = JSON.parse(f.viewsText) } catch (e) { setMsg({ kind: 'error', text: `${tt('mgrJsonError')}: ${e.message}` }); return }
        const body = { label: { zh: f.labelZh || undefined, en: f.labelEn || undefined }, order: Number(f.order) || 0, views }
        if (editing.mode === 'create') body.id = String(f.id || '').trim()
        setBusy('save'); setMsg(null)
        try {
          const r = await fetch(editing.mode === 'create' ? '/seckanban/api/sources' : `/seckanban/api/source/${encodeURIComponent(editing.id)}`, {
            method: editing.mode === 'create' ? 'POST' : 'PATCH',
            headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
          })
          const j = await r.json()
          if (!r.ok || !j.ok) throw new Error(j.error || `HTTP ${r.status}`)
          setMsg({ kind: 'ok', text: `${tt('mgrSaved')}${j.warnings && j.warnings.length ? ' · ' + j.warnings.join('; ') : ''}` })
          setEditing(null); reload(); onChanged && onChanged()
        } catch (e) { setMsg({ kind: 'error', text: String((e && e.message) || e) }) }
        setBusy(null)
      }
      const doAction = async (row, action) => {
        setBusy(`${action}:${row.id}`); setMsg(null)
        try {
          let r, j
          if (action === 'clone') {
            r = await fetch(`/seckanban/api/source/${encodeURIComponent(row.id)}`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ action: 'clone', id: `${row.id}-copy` }) })
            j = await r.json()
          } else if (action === 'delete') {
            r = await fetch(`/seckanban/api/source/${encodeURIComponent(row.id)}`, { method: 'DELETE' })
            j = await r.json()
          } else if (action === 'toggle') {
            r = await fetch(`/seckanban/api/source/${encodeURIComponent(row.id)}`, { method: 'PATCH', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ enabled: !row.enabled }) })
            j = await r.json()
          } else if (action === 'reveal') {
            r = await fetch(`/seckanban/api/sources/reveal/${encodeURIComponent(row.id)}`, { method: 'POST' })
            j = await r.json()
          } else if (action === 'refresh') {
            r = await fetch(`/seckanban/api/source/${encodeURIComponent(row.id)}/refresh`, { method: 'POST' })
            j = await r.json()
          }
          if (!r.ok || (j && j.ok === false)) throw new Error((j && j.error) || `HTTP ${r.status}`)
          if (action === 'delete') setConfirmDel(null)
          setMsg({ kind: 'ok', text: tt('mgrSaved') })
          reload(); onChanged && onChanged()
        } catch (e) { setMsg({ kind: 'error', text: String((e && e.message) || e) }) }
        setBusy(null)
      }
      const field = (label, node) => h('label', { style: { display: 'flex', flexDirection: 'column', gap: 3, fontSize: FS.xs, color: C.text2, minWidth: 0 } }, label, node)
      const editor = editing ? h('div', { style: { marginTop: 10, padding: 10, border: `1px solid ${C.border2}`, borderRadius: 8, background: C.layer2, display: 'flex', flexDirection: 'column', gap: 9 } },
        h('div', { style: F.title }, editing.mode === 'create' ? tt('mgrNew') : `${tt('mgrEdit')} · ${editing.id}`),
        h('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 8 } },
          editing.mode === 'create' ? field(tt('mgrId'), h('input', { value: editing.form.id, onChange: (e) => setEditing((x) => ({ ...x, form: { ...x.form, id: e.target.value } })), placeholder: 'my-source', className: 'sk-focus', style: inlineInput })) : null,
          field(tt('mgrLabelZh'), h('input', { value: editing.form.labelZh, onChange: (e) => setEditing((x) => ({ ...x, form: { ...x.form, labelZh: e.target.value } })), className: 'sk-focus', style: inlineInput })),
          field(tt('mgrLabelEn'), h('input', { value: editing.form.labelEn, onChange: (e) => setEditing((x) => ({ ...x, form: { ...x.form, labelEn: e.target.value } })), className: 'sk-focus', style: inlineInput })),
          field(tt('mgrOrder'), h('input', { type: 'number', value: editing.form.order, onChange: (e) => setEditing((x) => ({ ...x, form: { ...x.form, order: e.target.value } })), className: 'sk-focus', style: { ...inlineInput, width: 90 } }))),
        field(tt('mgrViews'), h('textarea', {
          value: editing.form.viewsText, spellCheck: false, className: 'sk-focus',
          onChange: (e) => setEditing((x) => ({ ...x, form: { ...x.form, viewsText: e.target.value } })),
          style: { ...inlineInput, width: '100%', boxSizing: 'border-box', height: 168, resize: 'vertical', fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: FS.tiny, lineHeight: '15px' },
        })),
        h('div', { style: { display: 'flex', gap: 8, alignItems: 'center' } },
          h(Btn, { kind: 'primary', disabled: !!busy, busy: busy === 'save', onClick: submit }, tt('mgrSave')),
          h(Btn, { kind: 'soft', onClick: () => { setEditing(null); setMsg(null) } }, tt('mgrCancel')),
          h('span', { style: F.sub }, tt('mgrViewsHint')))) : null
      const row = (x) => h('div', { key: x.id, style: { display: 'flex', alignItems: 'center', gap: 10, padding: '7px 9px', border: `1px solid ${C.border1}`, borderRadius: 8, background: C.layer1, flexWrap: 'wrap' } },
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 7, flex: '1 1 300px', minWidth: 0 } },
          h('span', { style: { fontSize: FS.md, fontWeight: 600, color: C.text, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' } }, (x.label && (x.label.zh || x.label.en)) || '—'),
          h('span', { style: { ...mono, fontSize: FS.xs, color: C.text2, border: `1px solid ${C.border1}`, borderRadius: 4, padding: '0 5px' }, title: x.id }, x.id),
          h('span', { style: { fontSize: FS.tiny, color: C.text2, background: C.layer2, border: `1px solid ${C.border1}`, borderRadius: 4, padding: '0 5px' } }, x.renderer.replace('builtin:', '')),
          x.enabled ? null : h('span', { style: { fontSize: FS.tiny, color: C.warn, border: `1px solid ${mix(34, C.warn)}`, borderRadius: 4, padding: '0 5px' } }, tt('mgrStatusOff'))),
        h('div', { style: { display: 'flex', alignItems: 'center', gap: 10, fontSize: FS.xs, color: C.text2, flex: '1 1 260px', minWidth: 0 } },
          h('span', { style: { ...mono } }, x.count == null ? tt('mgrDataFile') : `${fmtNum(x.count, 0)} ${tt('records')}`),
          (x.problems || []).length
            ? h('span', { style: { color: C.warn, display: 'inline-flex', alignItems: 'center', gap: 3, minWidth: 0 } },
              h(Icon, { name: 'alert', size: 11 }),
              h('span', { style: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }, title: x.problems.join('; ') }, x.problems[0]))
            : h('span', { style: { color: C.success, display: 'inline-flex', alignItems: 'center', gap: 3 } }, h(Icon, { name: 'check', size: 11 }), tt('mgrNoProblems')),
          h('span', { title: x.file, style: { ...mono, fontSize: FS.tiny, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1, minWidth: 60 } }, x.dataFile || x.file || '')),
        h('div', { style: { display: 'inline-flex', gap: 2, flexWrap: 'wrap', flexShrink: 0 } },
          h(Btn, { kind: 'ghost', icon: 'pencil', onClick: () => startEdit(x), title: tt('mgrEdit'), style: { padding: '3px 7px', fontSize: FS.xs } }),
          h(Btn, { kind: 'ghost', icon: 'copy', disabled: !!busy, busy: busy === `clone:${x.id}`, onClick: () => doAction(x, 'clone'), title: tt('mgrClone'), style: { padding: '3px 7px', fontSize: FS.xs } }),
          h(Btn, { kind: 'ghost', icon: x.enabled ? 'eye' : 'eyeOff', disabled: !!busy, busy: busy === `toggle:${x.id}`, onClick: () => doAction(x, 'toggle'), title: x.enabled ? tt('hideTab') : tt('restore'), style: { padding: '3px 7px', fontSize: FS.xs, opacity: x.enabled ? 1 : 0.6 } }),
          h(Btn, { kind: 'ghost', icon: 'refresh', disabled: !!busy, busy: busy === `refresh:${x.id}`, onClick: () => doAction(x, 'refresh'), title: tt('mgrRefreshNow'), style: { padding: '3px 7px', fontSize: FS.xs, color: C.brand } }),
          h(Btn, { kind: 'ghost', icon: 'folder', onClick: () => doAction(x, 'reveal'), title: `${tt('mgrOpenFolder')} · ${x.file || ''}`, style: { padding: '3px 7px', fontSize: FS.xs } }),
          confirmDel === x.id
            ? h('span', { style: { display: 'inline-flex', gap: 4, alignItems: 'center' } },
              h('span', { style: { fontSize: FS.tiny, color: C.error, maxWidth: 210 } }, tt('mgrConfirmDelete')),
              h(Btn, { kind: 'danger', disabled: !!busy, onClick: () => doAction(x, 'delete'), style: { padding: '2px 7px', fontSize: FS.xs } }, tt('mgrDelete')),
              h(Btn, { kind: 'soft', onClick: () => setConfirmDel(null), style: { padding: '2px 7px', fontSize: FS.xs } }, tt('mgrCancel')))
            : h(Btn, { kind: 'ghost', icon: 'trash', onClick: () => setConfirmDel(x.id), title: tt('mgrDelete'), style: { padding: '3px 7px', fontSize: FS.xs, color: C.error } })))
      return h(Modal, { width: 980, title: tt('mgrTitle'), subtitle: list ? String(list.length) : '', onClose: close, zIndex: 94 },
        h('div', { style: { display: 'flex', gap: 8, alignItems: 'center', marginBottom: 10 } },
          h(Btn, { kind: 'primary', icon: 'plus', onClick: startCreate }, tt('mgrNew')),
          msg ? h('span', { style: { fontSize: FS.xs, color: msg.kind === 'error' ? C.error : C.success } }, msg.text) : null,
          err ? h('span', { style: { fontSize: FS.sm, color: C.error } }, err) : null,
          h('span', { style: { flex: 1 } }),
          h('span', { style: F.sub }, tt('mgrViewsHint'))),
        !list ? h(SkeletonRows, { n: 4 })
          : list.length === 0 ? h(EmptyState, { icon: 'database', title: tt('mgrEmpty'), action: h(Btn, { kind: 'primary', icon: 'plus', onClick: startCreate, style: { marginTop: 4 } }, tt('mgrNew')) })
            : h('div', { style: { display: 'flex', flexDirection: 'column', gap: 6 } }, ...list.map(row)),
        editor)
    }

    // ---- client-side derived fields for built-in sources (kept in sync with docs/IMPORT-COOKBOOK.md)
    const PROV = [['内蒙古', '内蒙古'], ['黑龙江', '黑龙江'], ['石家庄', '河北'], ['唐山', '河北'], ['保定', '河北'], ['北京', '北京'], ['天津', '天津'], ['太原', '山西'], ['呼和浩特', '内蒙古'], ['包头', '内蒙古'], ['沈阳', '辽宁'], ['大连', '辽宁'], ['长春', '吉林'], ['哈尔滨', '黑龙江'], ['大庆', '黑龙江'], ['上海', '上海'], ['南京', '江苏'], ['苏州', '江苏'], ['无锡', '江苏'], ['南通', '江苏'], ['常州', '江苏'], ['徐州', '江苏'], ['张家港', '江苏'], ['杭州', '浙江'], ['宁波', '浙江'], ['温州', '浙江'], ['嘉兴', '浙江'], ['绍兴', '浙江'], ['台州', '浙江'], ['义乌', '浙江'], ['赣州', '江西'], ['乐山', '四川'], ['绵阳', '四川'], ['芜湖', '安徽'], ['合肥', '安徽'], ['福州', '福建'], ['厦门', '福建'], ['泉州', '福建'], ['南昌', '江西'], ['济南', '山东'], ['青岛', '山东'], ['烟台', '山东'], ['郑州', '河南'], ['武汉', '湖北'], ['宜昌', '湖北'], ['长沙', '湖南'], ['广州', '广东'], ['深圳', '广东'], ['珠海', '广东'], ['佛山', '广东'], ['东莞', '广东'], ['中山', '广东'], ['海南', '海南'], ['海口', '海南'], ['三亚', '海南'], ['重庆', '重庆'], ['成都', '四川'], ['贵阳', '贵州'], ['昆明', '云南'], ['拉萨', '西藏'], ['西安', '陕西'], ['兰州', '甘肃'], ['西宁', '青海'], ['银川', '宁夏'], ['乌鲁木齐', '新疆'], ['广西', '广西'], ['新疆', '新疆'], ['西藏', '西藏'], ['宁夏', '宁夏'], ['青海', '青海'], ['甘肃', '甘肃'], ['云南', '云南'], ['贵州', '贵州'], ['四川', '四川'], ['湖北', '湖北'], ['湖南', '湖南'], ['广东', '广东'], ['河南', '河南'], ['山东', '山东'], ['江西', '江西'], ['福建', '福建'], ['安徽', '安徽'], ['浙江', '浙江'], ['江苏', '江苏'], ['山西', '山西'], ['河北', '河北'], ['辽宁', '辽宁'], ['吉林', '吉林'], ['陕西', '陕西']]
    const BRAND = [[/太平人寿|中国人寿|人保|人民保险|中国人保|中国再保险|中再|工商银行|农业银行|中国银行(?![.])|中国建设银行|建设银行|建信基金|华夏银行|华夏基金|民生银行|光大|邮储|邮政储蓄|中信银行|中金公司|中信建投|中金基金|银河证券|泰康|新华保险|农银汇理|工银瑞信|中银基金|建银投资|大家保险|瑞众人寿|中国出口信用保险|国寿安保|进出口银行|中国进出口银行|农业发展银行|农发行|华融|信达资产|中国东方资产|长城资产|成方金融|中国保险保障基金|中国政企合作基金|中际投资|成方信息技术/, '北京'], [/交通银行|太保|太平洋保险|浦发银行|兴业银行|兴银|华宝|国泰基金|国泰君安|海通证券|上海银行|申万宏源|上海农商银行|东方证券|华鑫|中欧基金|上汽集团|银行间市场清算所|上海清算所|外汇交易中心|中国货币网/, '上海'], [/招商银行|平安|招商基金|招商证券|南方基金|广发证券|国信证券|深交所|证券时报|易方达|鹏华基金|长城基金|融和/, '广东'], [/南洋商业银行|上投摩根|华瑞银行/, '上海'], [/国联民生/, '江苏'], [/华泰证券|南京银行|江苏银行|苏州银行|无锡银行|南通银行/, '江苏'], [/浙商银行|杭州银行|浙江农信|网商银行|蚂蚁/, '浙江'], [/邮信|中邮证券/, '陕西']]
    function regionOf(rec) {
      const s = String(rec.bidder || '') + ' ' + String(rec.project || '') + ' ' + String(rec.summary || '')
      for (const [k, v] of PROV) if (s.includes(k)) return v
      const b = String(rec.bidder || '')
      for (const [re, v] of BRAND) if (re.test(b)) return v
      if (/^(中国人民银行|国家金融监督管理总局|中国证券监督管理委员会|中国证监会|国家互联网信息办公室|中央)/.test(b) && !/分局|分公司|省级/.test(s)) return '中央/全国'
      return '未标注'
    }
    const CATZH = { CR: '密码学与安全', AI: '人工智能', LG: '机器学习', CL: '自然语言处理', SE: '软件工程', NI: '网络', CY: '计算机与社会', DC: '分布式计算', HC: '人机交互', MA: '多智能体', IR: '信息检索', RO: '机器人', CV: '计算机视觉', GR: '图形学', SD: '声音与语音', MM: '多媒体', PL: '编程语言', PF: '性能', DB: '数据库', DM: '离散数学', FL: '形式语言', GT: '计算博弈论', CG: '计算几何', CC: '计算复杂性', DS: '数据结构', ET: '其他领域', FO: '逻辑', SY: '系统与控制', OS: '操作系统', AR: '算法', CE: '计算工程', EMB: '定量生物学', IN: '信息网络', 'math.OC': '优化与控制', 'stat.ML': '统计机器学习', 'eess.SP': '信号处理', 'eess.SY': '系统与控制', 'physics.comp-ph': '计算物理' }
    function catZhOf(code) {
      const s = String(code || '')
      const m = s.match(/^cs\.(\w+)/)
      if (m && CATZH[m[1]]) return CATZH[m[1]]
      if (CATZH[s]) return CATZH[s]
      return s || ''
    }
    function enrichRecords(sourceId, records) {
      if (sourceId === 'bid-news') for (const r of records) r.region = regionOf(r)
      else if (sourceId === 'arxiv') for (const r of records) r.primary_cat_zh = catZhOf(r.primary_cat)
      return records
    }

    // ----------------------------------------------------------------- panel UI
    function KanbanPanel() {
      useUiStyles()
      const [sources, setSources] = React.useState(null)
      const [sourcesError, setSourcesError] = React.useState(null)
      const [active, setActive] = React.useState(null)
      const [byId, setById] = React.useState({}) // id -> {loading, data, error}
      const [configOpen, setConfigOpen] = React.useState(false)
      const [importOpen, setImportOpen] = React.useState(false)
      const [managerOpen, setManagerOpen] = React.useState(false)
      const [enabledMap, setEnabledMap] = React.useState({})
      const [refreshMsg, setRefreshMsg] = React.useState(null)
      const [copied, setCopied] = React.useState(false)
      const inflight = React.useRef({})
      const prevRuns = React.useRef({}) // sourceId -> last seen refreshRun.status

      const patch = (id, part) => setById((m) => ({ ...m, [id]: { ...(m[id] || {}), ...part } }))

      const load = React.useCallback((id, force) => {
        if (!id) return
        if (inflight.current[id]) return
        if (force) setById((m) => ({ ...m, [id]: undefined }))
        patch(id, { loading: true, error: null })
        const ctrl = new AbortController()
        inflight.current[id] = ctrl
        fetch(`/seckanban/api/source/${encodeURIComponent(id)}/data`, { signal: ctrl.signal })
          .then((r) => r.json().then((j) => ({ ok: r.ok, j })))
          .then(({ ok, j }) => {
            if (!ok) throw new Error(j.error || 'HTTP error')
            if (j && Array.isArray(j.records)) enrichRecords(id, j.records)
            patch(id, { loading: false, data: j, error: null }) // keyed write: stale responses land on their own source
          })
          .catch((e) => {
            if (e && e.name === 'AbortError') return
            patch(id, { loading: false, error: String((e && e.message) || e) })
          })
          .finally(() => { delete inflight.current[id] })
      }, [])

      const refetchSources = React.useCallback((silent) => {
        fetch('/seckanban/api/sources')
          .then((r) => r.json().then((j) => ({ ok: r.ok, j })))
          .then(({ ok, j }) => {
            if (!ok) throw new Error(j.error || 'HTTP error')
            const list = j.sources || []
            setSources(list)
            setSourcesError(null)
            if (list.length) setActive((a) => a || list[0].id)
            // running -> terminal transition: force-reload that source's data
            for (const s of list) {
              const now = (s.refreshRun && s.refreshRun.status) || null
              const before = prevRuns.current[s.id] || null
              if (before === 'running' && now !== 'running') {
                load(s.id, true)
                if (now === 'error') setRefreshMsg({ kind: 'error', text: s.refreshRun.lastError || 'refresh failed' })
                else if (now === 'blocked') setRefreshMsg({ kind: 'warn', text: tt('refreshBlocked') })
              }
              prevRuns.current[s.id] = now
            }
          })
          .catch((e) => { if (!silent) setSourcesError(String((e && e.message) || e)) })
      }, [load])

      React.useEffect(() => { refetchSources(false) }, [refetchSources])
      React.useEffect(() => {
        if (!active) return
        if (!byId[active] || (byId[active].error && !byId[active].loading)) load(active)
      }, [active, byId, load])
      React.useEffect(() => {
        const ctrls = inflight.current
        return () => { Object.values(ctrls).forEach((c) => c.abort()) }
      }, [])

      // Quiet data resync for the active tab (no spinner churn); daily sources change rarely.
      React.useEffect(() => {
        const t = setInterval(() => { if (active && document.visibilityState === 'visible') load(active, true) }, 5 * 60 * 1000)
        return () => clearInterval(t)
      }, [active, load])

      // Poll while any source refresh or import is running.
      const anyRunning = !!(sources && sources.some((s) => s.refreshRun && s.refreshRun.status === 'running'))
      React.useEffect(() => {
        if (!anyRunning) return
        const t = setInterval(() => refetchSources(true), 8000)
        return () => clearInterval(t)
      }, [anyRunning, refetchSources])

      const doRefresh = async (src) => {
        setRefreshMsg(null)
        try {
          const r = await fetch(`/seckanban/api/source/${encodeURIComponent(src.id)}/refresh`, { method: 'POST' })
          const j = await r.json()
          if (j.ok) {
            setRefreshMsg({ kind: 'ok', text: tt('refreshStarted') })
            setTimeout(() => refetchSources(true), 1200)
          } else setRefreshMsg({ kind: 'error', text: j.error || `HTTP ${r.status}` })
        } catch (e) { setRefreshMsg({ kind: 'error', text: String((e && e.message) || e) }) }
      }

      const source = sources && active ? sources.find((s) => s.id === active) : null
      const enabled = source ? (enabledMap[source.id] || loadEnabled(source.id, source.views || [])) : []
      const setEnabled = (arr) => {
        if (!source) return
        setEnabledMap((m) => ({ ...m, [source.id]: arr }))
        try { localStorage.setItem(LS_VIEWS(source.id), JSON.stringify(arr)) } catch {}
      }

      if (sourcesError) {
        return h('div', { style: { padding: 20, color: C.error, fontSize: FS.sm } },
          `${tt('errorLoad')}: ${sourcesError}`,
          h('button', { className: 'sk-focus', style: { ...btnLegacy, marginLeft: 10 }, onClick: () => location.reload() }, tt('retry')))
      }
      if (!sources) {
        return h('div', { style: { padding: '24px 20px' } }, h(SkeletonRows, { n: 7 }))
      }
      if (!sources.length) {
        return h('div', { style: { height: '100%', background: C.base, color: C.text, display: 'flex', flexDirection: 'column' } },
          h('div', { style: { display: 'flex', alignItems: 'center', gap: 8, padding: '8px 14px', borderBottom: `1px solid ${C.border1}`, background: C.layer1 } },
            h('span', { style: { width: 24, height: 24, borderRadius: 7, background: mix(12, C.brand), color: C.brand, display: 'inline-flex', alignItems: 'center', justifyContent: 'center' } },
              h(Icon, { name: 'shieldGrid', size: 15 })),
            h('span', { style: { fontSize: 13.5, fontWeight: 700, letterSpacing: 0.2, color: C.text } }, 'SecKanban')),
          h(EmptyState, {
            icon: 'database', title: tt('emptyNoDataTitle'), hint: tt('noSources'),
            action: h(Btn, { kind: 'primary', icon: 'plus', onClick: () => setImportOpen(true), style: { marginTop: 6 } }, tt('importSkill')),
          }),
          importOpen ? h(ImportDialog, { close: () => setImportOpen(false), onAdoptedRefresh: () => refetchSources(true) }) : null)
      }

      const st = (active && byId[active]) || {}
      const data = st.data
      const run = (source && source.refreshRun) || null
      const views = (source && source.views || []).filter((v) => enabled.includes(v.id))
      const records = (data && data.records) || []
      const meta = (data && data.meta) || null
      const doCopySid = () => {
        if (!run || !run.sessionId) return
        try { navigator.clipboard.writeText(run.sessionId); setCopied(true); setTimeout(() => setCopied(false), 1500) } catch {}
      }
      return h('div', { className: 'sk-anim', style: { height: '100%', overflow: 'auto', background: C.base, color: C.text, display: 'flex', flexDirection: 'column' } },
        h(SourceTabs, { sources, active, onSelect: (id) => { setActive(id); setConfigOpen(false) }, onConfigure: () => setConfigOpen(true), onRefresh: doRefresh, onImport: () => setImportOpen(true), onManage: () => setManagerOpen(true) }),
        h(ContextStrip, {
          source, meta, st, run, refreshMsg, copied,
          onRetry: () => load(active, true),
          onClearMsg: () => setRefreshMsg(null),
          onCopySid: doCopySid,
        }),
        configOpen && source ? h(ConfigurePopover, { source, enabled, onChange: setEnabled, close: () => setConfigOpen(false), refetchSources: () => refetchSources(true) }) : null,
        importOpen ? h(ImportDialog, { close: () => setImportOpen(false), onAdoptedRefresh: () => refetchSources(true) }) : null,
        managerOpen ? h(SourceManager, {
          close: () => setManagerOpen(false),
          onChanged: (nextActive) => {
            // a source may have been hidden/deleted/renamed: resync the tab list, then jump to the named tab if any
            refetchSources(true)
            if (nextActive) setActive(nextActive)
          },
        }) : null,
        h('div', { style: { padding: '10px 14px 28px', display: 'flex', flexDirection: 'column', gap: 8, minWidth: 0 } },
          st.loading && !data ? h(SkeletonRows, { n: 8 })
            : !data ? null
              : source && source.renderer === 'builtin:vul-ti' && data.object
                ? h(VulTiBoard, { key: `${active}:${(meta && meta.updatedAt) || ''}`, payload: data })
                : views.length === 0 ? h(EmptyState, { icon: 'inbox', title: tt('emptyView'), hint: tt('configure') })
                  : (() => {
                      const out = []
                      let buf = []
                      const mk = (v) => h(ViewBlock, { key: `${active}:${v.id}`, view: v, records, sourceId: active })
                      const flush = () => {
                        if (!buf.length) return
                        const isTrend = buf.every((v) => v.type === 'trend')
                        out.push(h('div', { key: `row-${buf[0].id}`, style: { display: 'grid', gridTemplateColumns: `repeat(auto-fit, minmax(${isTrend ? 320 : 216}px, 1fr))`, gap: 8, alignItems: 'stretch' } }, ...buf.map(mk)))
                        buf = []
                      }
                      for (const v of views) { if (v.row) { if (buf.length && buf[0].row !== v.row) flush(); buf.push(v) } else { flush(); out.push(mk(v)) } }
                      flush()
                      return out
                    })()))
    }
    const btnLegacy = { border: `1px solid ${C.border2}`, background: C.layer2, color: C.text, borderRadius: 6, padding: '3px 10px', fontSize: FS.md, cursor: 'pointer' }

    function PanelIcon({ size, active }) {
      return h('svg', {
        width: size, height: size, viewBox: '0 0 24 24', fill: 'none',
        stroke: active ? C.brand : C.text2, strokeWidth: 1.7, strokeLinecap: 'round', strokeLinejoin: 'round',
      }, IC.shieldGrid)
    }

    return {
      inject: ['slots'],
      apply(ctx) {
        ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({ name: 'sidebar.panellist', id: 'seckanban', order: 5, label: 'SecKanban' }, PanelIcon))
        ctx.slots.inject('main', () => ctx.slots.register({ name: 'main', key: 'seckanban' }, KanbanPanel))
      },
    }
  },
})
