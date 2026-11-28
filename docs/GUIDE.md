# SecKanban 使用指南

> 本文是插件的完整说明文档。插件详情页（about）只放一张预览图 + 一句话描述，细节都在这里。

## 1. 入口与页面

- 侧栏 **SecKanban** 图标（盾牌+栅格）进入看板主面板；面板与对话区同栏并列，不占用主会话。
- 顶部一行是**数据源页签**（漏洞情报 / 标讯情报 / 安全资讯 / 论文研判 / AI 前沿），每个页签对应一个 skill 产物源。
- 工具栏从左到右：**刷新**（⟳，刷新当前源）、**导入 Skill**（+）、**配置看板**（⚙）、**隐藏/显示页签**、**全屏布局**。
- 面板内是**视图区**：KPI 卡片、趋势折线、条形/直方图、可搜索排序的明细表；表格右上角可 **导出CSV**。
- 看板**只读**：插件从不写业务数据文件，所有写入都发生在后台刷新会话里。

## 2. 刷新模型

- **手动刷新**：点 ⟳ 或调用工具 `seckanban_refresh`，插件在后台新建一个 DSH 会话（cwd = 该源的 `refresh.workdir`），按该源的**刷新手册** `sources/prompts/<id>.md` 执行采集与全部确定性后处理。刷新期间页签显示「采集中…」，完成后自动重载数据。
- **每日自动**：与 schedule 服务对账，为每个启用自动刷新的源维护一条每日任务（任务标题前缀 `SecKanban · `）。日更用 `refresh.auto.time`（默认 10:00 Asia/Shanghai），高频源用 `refresh.auto.everyHours`；改完约 10 分钟内自动对账 DSH 定时任务。
- **错过的触发**只补发最近一次。
- **Agent 工具**：`seckanban_status`（只读快照：每个源的 id/标签/记录数/最后更新时间/刷新中状态/manifest 错误）、`seckanban_refresh`（启动后台采集会话，返回 sessionId，用 status 轮询）、`seckanban_import`（解包 skill 并生成看板草稿）。工具与 UI 走同一套 Host 实现；导入采纳（adopt）保留给人类确认。

## 3. 添加新源（L0 导入管线）

1. 工具栏 **导入 Skill**，填入 skill zip 或目录的绝对路径。
2. 插件解包后启动一个分析会话：阅读 `SKILL.md` 与脚本，核实真实数据文件形态，按 `docs/IMPORT-COOKBOOK.md` 产出刷新手册与 manifest 草稿。
3. 对话框内预览草稿（数据文件路径、视图列表），点 **启用该源** 后成为新页签；不满意可丢弃草稿，或直接编辑 `sources/<id>.json` 再刷新。

内置通用视图：KPI 卡、明细表（排序/搜索/分页/CSV）、类别条形、数值直方、日期趋势；`builtin:vul-ti` 渲染器为漏洞情报专属九页签（含历史快照切换）。视图的启用与排序在 **配置看板** 中逐源持久化（存浏览器 localStorage）。

## 4. 数据载荷瘦身

看板页签通过 `GET /seckanban/api/source/<id>/data` 读取数据。漏洞情报库为 6231 条漏洞 × 10 个历史快照，`data.json` 约 29MB；每次页签加载（含静默同步）都全量拉取会明显拖慢界面。因此 Host 端对响应做瘦身：

- 历史快照里的记录只保留展示所需字段，丢弃 `desc/refs/summary/mitigation/impact/md/src`（快照只用于计数、级别构成、产品 TOP10）。
- 当前 `records` 保持完整字段（详情弹窗与 PoC 关联依赖它）。
- 调试时可加 `?full=1` 取回原始全量。

## 5. 数据源现状（内置 5 源）

| 页签 | order | 数据文件 | 刷新 | 说明 |
|---|---|---|---|---|
| 漏洞情报 | 5 | `vul-ti-work/漏洞情报/data.json` | 每日 10:00 | vul-ti 管线（官方信源优先：NVD / KEV / Vulnrichment），九页签专属看板 + 10 个历史快照 |
| 标讯情报 | 10 | `opc-drive/.../标讯跟踪/bids_latest.json` | 每日 10:00 | 金融网安标讯活跃池，9 视图 |
| 安全资讯 | 15 | `.seckanban/data/sec_news.json` | 每日 10:10 | RSS/API 聚合 + agent 归类，含安全客/安全内参/奇安信攻防社区 |
| 论文研判 | 25 | `.seckanban/data/arxiv.json` | 每日 10:20 | arXiv 9 主题车道，180 天窗口 |
| AI 前沿 | 30 | `.seckanban/data/ai_news.json` | **每 2 小时** | AI HOT(API) + 小互(RSS) + AGI Hunter(HTML 解析)，14 天窗口 |

> 上表为包内默认配置；实际条数随每日刷新变化（2026-11-28 快照：漏洞 6231 / 标讯 343 / 资讯 920 / 论文 791 / AI 1204）。

资讯源清单在包内 `sources/feeds/sec-news.json`（RSS 直连 + 监管/标准站兜底清单），直接编辑该文件（增删条目、`enabled:false` 停用）即可自定义，下一轮刷新自动生效。验证列（多源核实/单源）来自 lite 交叉验证口径。

## 6. 存档生成注意

`gen_archives.py` 只认 `--html --dir --update-time`（无 `--data`）：它从看板 HTML 内嵌的 `const DATA` 提取数据，所以**必须在 build_dashboard 之后跑**，且 `--update-time "YYYY-MM-DD HH:MM CST"` 应与 data.json 的 `updateTime` 一致（缺省会写当前时刻，造成存档日期漂移）。extract_data 的括号扫描器仅以双引号定界并处理反斜杠转义——DATA 文本里的游离单引号（`\'Z\'`、`map's` 等）若被当定界符会解析错位（历史 bug）。

## 7. 安全助手工作流

一个人的安全从业者视角：**资讯 → 情报 → 行动**。安全资讯页签的高热条目附带「防 / 检 / 应」建议徽标（悬停查看内容）；对话中可直接问「最近有什么需要应急的」，agent 通过 `seckanban_status` 读取同源数据回答。

## 8. 边界

- Host 端（`index.js`）代码更新需重启 DSH 生效；前端（`client.js`）代码更新刷新页面即可。
- 插件状态目录 `.seckanban/`（设置、导入暂存）与刷新日志会话留在本机；看板仅缓存派生数据。
- 插件不含任何凭据：数据文件路径写在 manifest 里，采集所需的账号/密钥由各 skill 自己从环境变量读取。

## 9. 相关文档

| 文档 | 内容 |
|---|---|
| `docs/DETAIL.md` / `docs/DETAIL.zh.md` | 插件详情页（只有一张预览图） |
| `docs/GUIDE.md` / `docs/GUIDE.en.md` | 本指南（完整使用说明） |
| `docs/MANIFEST_SPEC.md` | 数据源 manifest 字段规范 |
| `docs/IMPORT-COOKBOOK.md` | 导入新 skill 时生成刷新手册与 manifest 的方法 |
| `docs/CRAWL4AI.md` | 采集链路的浏览器渲染说明 |
| `DESIGN.md` | 插件整体设计 |
