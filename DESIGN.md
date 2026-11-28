# SecKanban 插件设计方案 v3

状态：待确认（确认后开工）。
定位：DSH 左侧栏单入口的**可生长安全情报看板平台**。
用户原话（m00224）：扩展思路 = **"可以导入新的skill，将skill转新tab前端看板 + 后端脚本跟踪 + DeepSeek Harness助手"**。
→ 新源不靠改插件代码，靠**运行时导入 skill 包**；导入后自动获得：看板 Tab、脚本管线与定时刷新、可独立对话的采集助手会话。
v1（单源）→ v2（内置 adapter 多源）→ v3（skill 导入 + manifest 驱动）演进史见 git。

## 1. 交互形态

```
侧栏 SecKanban 图标 → main 面板：
 ┌ 源 Tab 条：[漏洞情报] [标讯情报] … [+ 导入 Skill]   ⟳刷新此源 · 状态徽标 · 更新:…
 ├ 源内子 Tab / 组件区（候选池来自 manifest.viewsPool，用户「配置看板」手选启用）
 ├ 内容区：该源看板视图（工具栏含 ⚙配置看板：勾选/排序/调参组件）
 └ 底部条：自动刷新开关与时间 · 工作目录 · 打开该源助手会话
导入向导：选 zip/目录 → 解包 → agent 分析生成 source.json → 预览可编辑 → 确认注册（Tab 立即可用）。
```

## 2. 三层生长机制（核心架构）

### L0 导入管线（Skill Importer，Host）
1. 上传/指定 skill 包（zip 或目录）→ 解包到插件数据区 `<profileData>/imports/<id>/`；
2. 起**分析会话**（DSH 后台 agent，cwd=解包目录）：读 SKILL.md、scripts/、样例数据/既有输出，
   按 `docs/MANIFEST_SPEC.md` 产出 `source.json`（数据文件映射、字段语义、视图定义、刷新 prompt、
   定时与错峰、健康命令、skill 安装选项），产出后经 schema 校验；
3. 向导页预览 source.json（表单+JSON 双编辑），用户确认 → 注册为新源；
4. 注册动作：skill 的 SKILL.md+scripts 部署为 `<workdir>/.pipeline/`；若 manifest.skill.install=true，
   把 skill 安装进 DSH skills（任何会话可直接用触发词唤起）；创建该源专属**助手会话**（常驻后台
   session，cwd=workdir，注入 skill）；按 schedule 配置登记每日任务。

### L1 内置组件库 + 看板自选（Client，零代码出看板）
插件内置常见看板组件（固定词汇表，随版本扩充）：
- **资讯卡片**：KPI 指标卡（计数/求和/最值/占比）、Top-N 榜单卡、最新动态列表卡（按日期字段取 N 条）、警示卡（阈值着色，如"3日内紧迫"）；
- **图**：柱状（分组计数/求和）、条形（横向 Top-N）、折线/面积（日期趋势，支持多序列）、饼/环（占比）、堆叠柱（二维交叉）；
- **表**：记录表（多字段排序/搜索/分页/徽标映射/链接列/CSV 导出）、日期分组表；
- **其他**：timeline 时间线、files 报告浏览器（md/html/xlsx/json 列表+MD 渲染预览+webServer 下载）、snapshot 历史快照切换。

**组件不是 manifest 写死，而是"候选池 + 用户手选"**：
- 导入分析 agent 依据数据字段自动**枚举全部合理候选组件**写入 manifest 的 `viewsPool`
  （例：每个枚举字段→一个分布图候选；每个日期字段→一个趋势图候选；主数组→明细表候选；数值字段→KPI 候选），并给 `viewsDefault` 推荐启用集；
- 看板工具栏「配置看板」→ **组件选择面板**：勾选启用/停用、拖拽排序、每组件轻量调参（条数/时间窗/分组字段）；
- 选择结果持久化到该源配置（configEditor，`enabledViews`），刷新页面/重开仍生效；L2 专属 adapter 的子 Tab 同样接受启停勾选；
- 效果：新 skill 导入完即有一套默认看板，用户点几下就定制成自己的关注面，**无需改插件代码也无需手编 manifest**。
数据源：`data.main` 指向 JSON（`pointer` 取数组路径），或 `files` 直接列目录。
新导入的 skill 只要输出规整 JSON/MD，L1 即可完整呈现；不完美可回向导改 manifest，不需改插件。

### L2 专属 adapter（高保真内嵌视图）
复杂看板（如漏洞情报 9 页签的信息密度与交互细节）由内置 adapter 用 React 精修，注册为
`renderer:"builtin:vul-ti"`。adapter 与 L1 同实现同一 `SourceView` 接口，Tab 条无差别对待。
专属 adapter 是「升级路径」，不是新增源的必要条件。

## 3. 首批两个源

### 3.1 漏洞情报（vul-ti v1.2.0）— 专属 adapter
- 数据：`<workdir>/data.json`（DATA 9 域 + SNAPSHOTS≤10）。默认 workdir=`/Users/duke/Documents/vul-ti`。
- 9 子 Tab 原生复刻：漏洞/勒索·APT/泄露/CISA KEV/恶意IP/钓鱼/哈希/公众号/来源 + 报告浏览器。
  排序（空值末位）、搜索、PoC/EXP 徽标、TOP10 条形、快照切换、星标备注 localStorage、CSV。
- 刷新：部署 `.pipeline/`，prompt 按其 SKILL.md 增量流程（多渠道 web_search + 搜狗微信 →
  track_state diff → merge → fetch_exploits → enrich_intel → gen_snapshot → build_dashboard → gen_archives）。
- 自动刷新默认 10:00 Asia/Shanghai（用户已确认）。

### 3.2 标讯情报（bid-news-collection v1.9.1）— L1 manifest 驱动（兼当导入机制的验收集）
- 数据：现有目录 `/Users/duke/Documents/opc-drive/工作跟踪/标讯跟踪/`（bids_latest.json 245KB
  {meta,bids[]} + archive/ 月度分片，已在跑，装上即吃存量数据，用户已确认 A）。
- 首版即通用视图组合：标讯池 table（12+3 字段列、生命周期徽标、紧迫度着色、URL 列）+ kpi 6 卡 +
  趋势 chart（机构类型/服务类型/金额分层/时间趋势）+ 归档 timeline + 报告 files。
  覆盖度不够处记增强项，后续升 L2 adapter。
- 刷新：9 步 SKILL.md 流程；health_check.py --json 结果 → 状态徽标（P0 红/P1 黄）；
  IMA 步骤缺 `IMA_OPENAPI_CLIENTID/APIKEY` 环境变量时标注跳过不影响其余（用户已确认 C）。
- 自动刷新默认 10:30（与漏洞源错峰，用户已确认 B）。

## 4. Host 半边

- 插件数据区：`<profileData>/seckanban/`（imports、源注册表、每源状态）。
- Config（插件行）：`{ sources: { <id>: { enabled, workdir, autoRefresh{enabled,time,timeZone}, enabledViews[…], extra… } }, agentPreset? }`
  —— 源集合动态（导入产生），「配置看板」的组件勾选持久化在 `enabledViews`；配置编辑走 configEditor；schedule 任务每源一条（daily timing，错峰默认）。
- @Remote service `seckanban`：`list()/getState(id)/refresh(id)/status(id)/importBegin(path)/importAnalyze(id)/importCommit(id,manifest)/importCancel(id)/removeSource(id)/manifestGet/manifestPut`。
  UI 与 agent 工具调同一实现。
- 每源一个常驻**助手会话**（sessionController.create{cwd=workdir}）：手动/定时刷新 = 向它 prompt；
  用户也可从底部条直接进入该会话追问（「这就是 DeepSeek Harness 助手」维度）。
  会话日志=刷新历史真源；插件持久化最近状态为派生缓存（practices ①）。
- 刷新状态机（每源）：idle→running→done(数据 version 变化+增量计数)/error(附会话链接)。
  数据文件变更用 fs watch/changes 流 + 定时核对 updateTime。
- agent tools：`seckanban_refresh(source?)`、`seckanban_status(source?)`；后续可加 `seckanban_import`。

## 5. Client 半边

- 注册：`ctx.slots.inject('sidebar.panellist', …)` + `ctx.slots.inject('main', …)` key='seckanban'
  （照 dsh-client-ui-plugin-manager 惯用法；icon.svg 盾牌+栅格）。
- 数据通道：`ctx.remote.workspaceFiles.read({sessionId,workspaceRoot},path,range)` 分块读+version 缓存；
  大文件（data.json 2-4MB）子 Tab 惰性、优先解析所需域。
- L1 引擎：manifest.views → 组件表分发；全样式 `--dsw-alias-*` 跟随 light/dark；无第三方依赖。
- 导入向导：目录选择（uiWorkspace.pickDirectory）或路径输入 → 进度与 agent 分析流状态 → 预览编辑 → 提交。
- CSV/下载：webServer 注册路由。

## 6. 包结构（仓库根 = 插件 bundle，用户已确认）

```
/Users/duke/Documents/vul-ti/            ← bundle 根（git 仓库）
├─ package.json  cordis.patch.yml  index.js  client.js  icon.svg
├─ src/
│   ├─ core/        框架：源 Tab 条、注册表、L1 渲染引擎(kpi/table/chart/timeline/files/snapshot)、状态机 UI
│   ├─ import/      导入向导 UI + 分析 prompt + MANIFEST_SPEC 内嵌副本
│   ├─ sources/vul-ti/     L2 专属 adapter（9 子 Tab）
│   └─ host/        service class(@Remote)、importer、schedule 管理、pipeline 部署、tools 注册
├─ assets/
│   ├─ prompts/analyze-skill.md          分析 agent 的 system 任务书
│   └─ schemas/source.schema.json        manifest JSON Schema
├─ docs/DETAIL.md  docs/MANIFEST_SPEC.md  locale/{zh,en}.json
└─ _ref/  DESIGN.md                      （设计期资料，不进 bundle files 列表）
```
安装：`plugin_manager install_bundle target=/Users/duke/Documents/vul-ti`。

## 7. 风险与限制

- L1 通用渲染的表达力有边界：极端定制需求仍需 L2 adapter（设计已留同构接口）。
- 分析 agent 生成的 manifest 质量参差 → 向导强制人工预览确认步骤；schema 校验挡结构性错误。
- skill 安装进 DSH skills 的确切落点/契约，实施 M2 前查 dsh-doc skills 相关文档核实。
- 采集质量依赖 agent 联网搜索的既有局限（搜狗微信反爬、SPA 提取、金额格式）照旧。
- 关机期间错过的定时仅补发最近一次（DSH schedule 原生语义）。
- vul-ti 9 页签复刻是最大工作量；已用「标讯走 L1」对冲并顺带验证机制。

## 8. 里程碑

- M1 框架+L1：侧栏入口、源 Tab 条、manifest schema、workspace/session 绑定、L1 五类视图、
  标讯源以 manifest 上线（吃现有数据，最先可验收）。
- M2 导入管线：解包→分析会话→预览→注册→schedule/管线部署→skill 安装→助手会话；用 vul-ti 包走一遍导入验证闭环。
- M3 漏洞源 L2 adapter：9 子 Tab 高保真复刻 + 快照/星标/CSV。
- M4 刷新编排完善：状态机、健康门禁展示、config 面板、agent tools、错峰与失败重试提示。
- M5 打磨验收：icon/双语/DETAIL.md/verification 清单 → install_bundle → 实测截图。

## 9. 决策表

| # | 项 | 状态 |
|---|----|------|
| A | 标讯源默认读现有 opc-drive 目录 | 已确认 |
| B | 双源错峰 10:00 / 10:30 | 已确认 |
| C | IMA 缺凭证跳过并标注 | 已确认 |
| D | 扩展 = 运行时 skill 导入（manifest+L1 组件池），专属 adapter 仅作高保真升级路径 | v3 新决议，待确认 |
| E | 仓库根=插件 bundle；DESIGN.md/_ref 不入包 | 已确认布局，待确认细节 |
| F | 标讯源首版走 L1 通用渲染（非专属复刻） | v3 新决议，待确认 |
| **H** | 内置资讯卡片/图/表组件库；用户「配置看板」手动勾选启用哪些（候选池 agent 生成，选择持久化 enabledViews） | v3 新决议，待确认 |
| G | 里程碑顺序 M1→M5 | 待确认 |

---

## 附：v3.2 修正（m01165，用户定向）

- 产品定位收敛为"一个人的安全从业者情报工作台"：资讯→情报→执行建议（合规监管/技术/漏洞/威胁四类）。
- 金融情报（NeoData 导入验证品）不采纳，已 discard；导入管线能力保留为 L0。
- 新增两个内置源：安全资讯（sec-news，RSS 清单 `sources/feeds/sec-news.json` 可自定义，agent 六类归类 + heat + 防/检/应 advice）与论文研究（arxiv，9 主题车道 180 天窗口）。
- 现 Tab 结构：漏洞情报(5) · 标讯(10) · 安全资讯(15) · 论文(25)，自动刷新 10:00/10:10/10:20 错峰。


## 附：界面设计系统 v3.3（2026-11-21）

目标：五个 Tab 页签 **紧凑 / 一致 / 美观 / 可读 / 逻辑清晰**。全部改动集中在 `client.js`，无新增依赖、无 CSS 文件，颜色只用 `--dsw-alias-*` 主题变量（自动适配明暗）。

### 尺度（单一事实源）
| 令牌 | 值 | 用途 |
|---|---|---|
| `SP` | 4 / 6 / 8 / 12 | 内边距、间距（越小越紧凑） |
| `FS` | 10.5 / 11 / 11.5 / 12 / 13 / 14 | 极小提示 / 标签 / 副文本 / 正文 / 面板标题 / 区块标题 |
| 圆角 | 5（chip）/ 6（输入）/ 7（分段控件）/ 8（卡片）/ 10（弹窗） | |

### 原语（`client.js` 顶部 design system 段）
- `Seg` 分段控件：来源 Tab 行、页签行、筛选组统一用它（选中态 = layer1 + 内描边，不用品牌色大面积填充）。
- `Section` 区块卡片：统一标题栏（标题 + 提示 + 右侧工具）+ 内容区，所有图表卡都走它。
- `inlineInput` / `ghostBtn` / `primBtn`：输入框与三档按钮，禁止各处自造样式。
- `dash()`：空值统一显示为 `—`。
- `F.title` / `F.sub`：标题与副文本样式对象。

### 各视图
- **KPI**：`repeat(auto-fit, minmax(132px,1fr))`，卡片 7×11 内距，标签 11px 单行省略（带 title），数值 21px 等宽数字。
- **表格**：工具条单行（搜索 → 列筛选 chip → 日期区间 → 清除 → 计数 → 导出）；表头 sticky + layer2 背景；行无斑马纹、hover 高亮；分页器常驻显示 `起点-终点 / 总数`。
- **单元格**：URL 用小号「原文」chip；PoC/EXP 用 ⚡N 红系 chip（点击开弹窗）；热度用 5 点方块；标签最多显 2 个 + `+N`；徽标统一 5 号圆角药丸、10% 底色 / 34% 描边。
- **柱状图**：标签列按最长标签自动宽度（72–132px），轨道 8px 高 + 内描边，悬停显示 `标签 · n (占比%)`。
- **趋势图**：3 条水平网格线 + 峰值标注 + 悬停气泡。
- **弹窗**（PoC / 导入）：统一 layer1 卡片 + 10px 圆角 + 大阴影 + 同一遮罩 token。

### 布局
- 图表分组行 `repeat(auto-fit, minmax(216px,1fr))`（趋势 320px），窄面板自动折行。
- 面板可见时每 5 分钟静默同步一次数据（不闪 loading）。

### 验收方式
`node --check client.js` + 桩渲染冒烟（25 个 manifest 视图 + VulTiBoard + 弹窗全部无异常）。真实浏览器目视验收需在 DSH 侧栏打开 SecKanban 后硬刷新页面。

## 附：源管理 CRUD 与漏洞情报概览 v3.4（2026-11-21，m02127）

### Host 端（`index.js`）
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/sources/all` | 全部源（含停用），带 `problems` 校验结果与 `count/updatedAt` |
| POST | `/sources` | 新建：`{id,label,order,views}`，自动建数据文件与默认视图 |
| GET/PATCH/PUT/DELETE | `/source/:id` | 读 / 改（label·order·views·refresh·enabled·description·tags）/ 删 |
| POST | `/source/:id` `{action:'clone'}` | 复制清单并**复制数据文件** |
| POST | `/sources/reveal/:id` | Finder 定位（`open -R`） |

约束：`id` 必须匹配 `/^[a-z0-9][a-z0-9-]{1,30}$/`；保留字 `sources|source|import|imports|settings|status|hidden` 不可用；写清单走 tmp+rename 原子写；`validateManifest` 失败返回 422 且消息精确到视图；刷新运行中的源拒绝 `PATCH`（409）。每次写操作后调用 `syncSchedules()`，定时任务随清单自动增删。

### Client 端
- Tab 栏最右新增 `▤` 入口 → `SourceManager`（宽 980px 弹层）：左侧行内列出 id / 名称 / 渲染器 / 停用标记 / 条数 / 配置校验，右侧动作 编辑·复制·隐藏恢复·立即刷新·打开目录·删除（二次确认）。
- 编辑器支持 `label.zh`、`label.en`、`order`、`views`（JSON textarea，等宽字体），保存前本地解析 JSON，错误即提示不提交。
- `Section` 新增 `right` 槽位，用于把区间切换等控件放进卡片标题行。

### 漏洞情报 Tab 布局（`VulTiBoard`）
三行结构，全部按 `auto-fit` 自适应：
1. **KPI 行**：6 张卡（漏洞总数 / 7 日新增 / KEV / PoC·EXP / 勒索·APT / 数据泄露）。
2. **洞察行**：漏洞级别分布 `Donut`（纯 SVG 环形图，中心显示总数，悬停显示该级别数量与占比，图例带条数与百分比）+ 漏洞情报趋势 `Sparkline`（7/14/30/90 天切换，面积+折线+峰值点+悬停气泡，窗口外数据单独提示）+ 产品 TOP10（`Bars columns=2`，双列填充，左列 rank 1–5、右列 6–10，卡片高度减半）。
3. **明细行**：`Seg` 页签 + 快照选择 + 分组筛选 + `TableView`。

色调映射：严重=error、高危=warn、中危=brand、低危=success、信息=idle，全部走主题 token。

### `Bars` 参数（v3.5 补充）
`Bars({ entries, max, color, labelWidth, columns })`
- `columns: 2` 时返回两列 grid（`1fr 1fr`，列间距 `SP.lg`），按行优先填充：左列 `ceil(n/2)` 条、右列其余，排名顺序从上到下、先左后右。
- 双列时的 `labelWidth` 建议 ≤84（单列默认 104），数值列固定 32px。


### v3.6（2026-11-21）：列选择器 + 快照瘦身
- TableView 表头工具栏新增「列 N/M」下拉：选一项即恢复显示被隐藏的列；↺ 恢复全部。hidden/onToggleHidden 由 ViewBlock 自持，持久化 localStorage key `seckanban.cols.<sourceId>.<viewId>`；manifest 列上 `optional:true` = 默认隐藏集（bid-news amount/winner、ai-news snippet、arxiv abstract、sec-news heat/verify_state）。VulTiBoard 九页签共用一个选择器（key `seckanban.cols.vul-ti.vt-all`）。
- Host 侧 GET /source/:id/data 对 SNAPSHOTS 瘦身：丢弃 desc/refs/summary/mitigation/impact/md/src（快照仅驱动计数/构成），漏洞情报响应 27MB→约 19MB；`?full=1` 取回原始全量。
