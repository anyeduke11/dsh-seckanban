# SecKanban

单一左侧栏入口的安全情报多源看板。每个数据源（skill 产物）对应一个顶部 Tab；支持每日自动刷新与手动刷新，可持续添加新源。

## 入口与页面

- 侧栏 SecKanban 图标（盾牌+栅格）进入看板主面板。
- 顶部 Tab 切换数据源；工具栏提供 ⟳刷新、+ 导入 Skill、⚙ 配置看板。
- 数据为只读展示：看板从不写业务数据文件，写入只发生在后台刷新会话中。

## 刷新模型

- 手动：点击 ⟳刷新，插件在后台新建一个 DSH 会话（cwd=数据源工作目录），按该源的「刷新手册」（`sources/prompts/<id>.md`）执行采集与全部确定性后处理。刷新期间 Tab 显示「采集中…」，完成后自动重载数据。
- 每日自动：与 schedule 服务对账，为每个启用自动刷新的源维护一条每日任务（默认 10:00 Asia/Shanghai，可在 ⚙ 配置看板中按源开关与改时间；任务标题前缀 `SecKanban · `）。错过的触发仅补发最近一次。
- Agent：工具 `seckanban_status` / `seckanban_refresh` / `seckanban_import` 与 UI 走同一 Host 实现；导入采纳（adopt）保留给人类确认。

## 添加新源（L0 导入管线）

1. 工具栏「+ 导入 Skill」，填入 skill zip 或目录的绝对路径。
2. 插件解包后启动一个分析会话：阅读 SKILL.md 与脚本，核实真实数据文件形态，按 `docs/IMPORT-COOKBOOK.md` 产出刷新手册与 manifest 草稿。
3. 对话框内预览草稿（数据文件路径、视图列表），确认后启用为新 Tab；不满意可丢弃草稿或直接编辑 `sources/<id>.json`。

内置通用视图：KPI 卡、明细表（排序/搜索/CSV）、类别条形、数值直方、日期趋势；`builtin:vul-ti` 渲染器为漏洞情报专属九页签（含历史快照切换）。视图的启用与排序在「配置看板」中逐源持久化。

## 数据载荷瘦身

看板 Tab 通过 `GET /seckanban/api/source/<id>/data` 读取数据。漏洞情报库为 3256 条漏洞 × 10 个历史快照，原始 JSON 达 27.7MB；每次 Tab 加载（含 5 分钟静默同步）都全量拉取会明显拖慢界面。因此 Host 端对响应做瘦身：

- 历史快照里的记录只保留展示所需字段，丢弃 `desc/refs/summary/mitigation/impact/md/src`（快照只用于计数、级别构成、产品 Top10），21.5MB → 11.3MB。
- 当前 `records` 保持完整字段（详情弹窗与 PoC 关联依赖）。
- 调试时可加 `?full=1` 取回原始全量。


## 数据源现状（5 源）

| Tab | order | 数据文件 | 刷新 | 说明 |
|---|---|---|---|---|
| 漏洞情报 | 5 | vul-ti-work/漏洞情报/data.json | 每日 10:00 | vul-ti 管线（官方信源优先：NVD/KEV/Vulnrichment），3256 条漏洞 + 10 快照 |
| 标讯情报 | 10 | opc-drive/.../标讯跟踪/bids_latest.json | 每日 10:00 | 金融网安标讯活跃池 |
| 安全资讯 | 15 | .seckanban/data/sec_news.json | 每日 10:00 | RSS/API 聚合 + agent 归类，含安全客/安全内参/奇安信攻防社区 |
| 论文研究 | 25 | .seckanban/data/arxiv.json | 每日 10:20 | arXiv 9 主题车道，180 天窗口 |
| AI前沿 | 30 | .seckanban/data/ai_news.json | **每 2 小时** | AI HOT(API)+小互(RSS)+AGI Hunter(HTML 解析)，14 天窗口 |

刷新周期在源 manifest 的 `refresh.auto` 里：日更用 `time:"HH:MM"`，高频用 `everyHours:2`；改完 10 分钟内自动对账 DSH 定时任务。

## 数据源现状（旧）

- 安全漏洞：`data.json`（vul-ti 管线，九页签专属看板，含历史快照切换），首次刷新前为空态属正常。
- 标讯情报：`bids_latest.json` 活跃池（金融网安标讯），9 视图。
- 安全资讯：RSS 聚合 + agent 归类（合规监管/漏洞情报/威胁情报/技术攻防/运营应急/行业动态），高热条目带防护/检测/应急建议。资讯源清单在包内 `sources/feeds/sec-news.json`（27 源：RSS 直连 + 监管/标准站兜底清单，参考 SkillHub news-subscription-lite），直接编辑该文件（增删条目、`enabled:false` 停用）即可自定义，下一轮刷新自动生效。验证列（多源核实/单源）来自 lite 交叉验证口径；历史全量保留在其知识库 `~/你的知识库/raw/11安全资讯/wiki/`（231 批次），看板池为 30 天滚动窗口。
- 论文研究：arXiv API（cs.CR 及 AI 安全/渗透/应急等 9 主题车道），180 天窗口。

## 数据载荷瘦身

`/source/:id/data` 返回的快照（SNAPSHOTS）经 `slimSnapshots()` 去掉重字段（`SLIM_DROP = desc/refs/summary/mitigation/impact/md/src`），vul-ti 响应从 27.7MB 降到约 20MB；实时 `records` 数组保留全字段，POC 弹窗与搜索不受影响。调试时加 `?full=1` 取原始快照。

## 存档生成注意

`gen_archives.py` 只认 `--html --dir --update-time`（无 `--data`）：它从看板 HTML 内嵌 `const DATA` 提取数据，所以**必须在 build_dashboard 之后跑**，且 `--update-time "YYYY-MM-DD HH:MM CST"` 应与 data.json 的 updateTime 一致（缺省会写当前时刻，造成存档日期漂移）。extract_data 的括号扫描器仅以双引号定界并处理反斜杠转义——DATA 文本里的游离单引号（`\'Z\'`、map's 等）若被当定界符会解析错位（历史 bug）。

## 安全助手工作流

一个人的安全从业者视角：资讯提取情报 → 执行建议。安全资讯 Tab 的每条高热条目附带 `防/检/应` 建议徽标（悬停查看内容）；对话中可直接问"最近有什么需要应急的"，agent 通过 `seckanban_status` 工具读取同源数据回答。

## 边界

- Host 端代码更新需重启 DSH 生效；前端代码更新刷新页面即可。
- 插件状态目录 `.seckanban/`（设置、导入暂存）与刷新日志会话留在本机；看板仅缓存派生数据。
