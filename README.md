# dsh-seckanban

**SecKanban** — 单一侧栏入口的安全情报看板插件（DeepSeek Harness / DSH）。

![SecKanban 安全情报看板](docs/preview.zh.svg)

> Single-sidebar security-intelligence kanban for DeepSeek Harness.
> One sidebar entry, one board, every imported skill becomes its own source tab.

---

## 这是什么 / What it is

一个把「资讯 → 情报 → 行动」放进同一个面板的 DSH 插件：

- **一个侧栏入口**：左侧栏点 `SecKanban` 图标即打开看板，不占用主会话。
- **多源页签**：每个 skill 产物就是一个源页签（内置漏洞情报、标讯情报、安全资讯、论文研判、AI 前沿）。
- **内置视图**：KPI 卡片、趋势折线、条形/直方图、可搜索排序并可 `导出CSV` 的明细表。
- **每日自动刷新 + 手动刷新**：刷新由后台 agent 会话按「刷新手册」执行采集与确定性后处理。
- **可生长**：用 `导入 Skill` 接入新的 skill，插件会解包、读 `SKILL.md`、产出刷新手册与 manifest 草稿，人工确认 `启用该源` 后成为新页签。
- **只读看板**：插件从不写业务数据文件，写入只发生在后台刷新会话里。

## 安装 / Install

本插件通过 DSH 插件管理器安装：把 release 里的 `.tgz` 资产 URL 作为安装目标即可（`plugin_manager` 的 `install_bundle` 支持 tarball URL / git URL / 绝对路径 / registry）。

```bash
# CLI 方式：dsh plugin 把参数透传给 pnpm，在指定 profile 里安装
dsh plugin --profile desktop add \
  https://github.com/anyeduke11/dsh-seckanban/releases/download/v0.0.1/local-seckanban-0.0.1.tgz
```

> 若 profile 里已存在同名包（`@local/seckanban`），先移除再安装，否则会返回 `already-installed`。

安装后在 Plugins 页可看到标题「SecKanban / SecKanban 安全情报看板」、描述、详情预览图与图标；侧栏随即出现 `SecKanban` 入口。

> 插件不含任何凭据；各数据源所需的账号/密钥由对应 skill 自己从环境变量读取。

## 使用 / Usage

| 操作 | 入口 |
|---|---|
| 打开看板 | 侧栏 `SecKanban` 图标 |
| 切换数据源 | 顶部源页签 |
| 立即刷新当前源 | 工具栏 ⟳ 刷新 |
| 配置自动刷新时间 | 工具栏 ⚙ 配置看板（`自动刷新（每日）`） |
| 接入新数据源 | 工具栏 `+ 导入 Skill` → 后台分析 → `启用该源` |
| 导出明细 | 表格右上角 `导出CSV` |
| 删除源 | 源菜单 `删除`（仅移除 manifest 并退订每日任务，脚本与数据保留） |

对话里也可直接问 agent：

- `seckanban_status` — 只读快照：每个源的 id/标签/记录数/最后更新时间/刷新中状态/manifest 错误。
- `seckanban_refresh` — 启动后台采集会话，返回 sessionId，用 status 轮询。
- `seckanban_import` — 解包本地 skill zip 或目录，生成看板草稿（不自动启用）。

## 内置数据源 / Built-in sources

| 页签 | 数据 | 刷新 |
|---|---|---|
| 漏洞情报 | `vul-ti-work/漏洞情报/data.json`（6231 条漏洞 + 10 快照） | 每日 10:00 |
| 标讯情报 | 金融网安标讯活跃池 | 每日 10:00 |
| 安全资讯 | RSS/API 聚合 + agent 归类 | 每日 10:10 |
| 论文研判 | arXiv 9 主题车道 | 每日 10:20 |
| AI 前沿 | AI HOT + 小互 + AGI Hunter | 每 2 小时 |

## 文档 / Documentation

| 文档 | 内容 |
|---|---|
| [docs/GUIDE.md](docs/GUIDE.md) / [docs/GUIDE.en.md](docs/GUIDE.en.md) | 完整使用指南 |
| [docs/MANIFEST_SPEC.md](docs/MANIFEST_SPEC.md) | 数据源 manifest 字段规范 |
| [docs/IMPORT-COOKBOOK.md](docs/IMPORT-COOKBOOK.md) | 导入新 skill 的方法 |
| [docs/CRAWL4AI.md](docs/CRAWL4AI.md) | 采集链路的浏览器渲染说明 |
| [DESIGN.md](DESIGN.md) | 插件整体设计 |
| [CHANGELOG.md](CHANGELOG.md) | 变更记录 |

## 开发 / Development

```bash
# 本地目录作为插件源（开发模式）
# 在 DSH profile 的 package.json 中加入："@local/seckanban": "link:/Users/duke/Documents/vul-ti"

npm pack --dry-run     # 检查打包内容
```

包结构：`index.js`（Host：路由 `/seckanban/api/*` + 三个工具）、`client.js`（前端看板）、`sources/`（manifest、刷新手册、采集脚本）、`locale/`（插件详情文案）、`docs/`（预览图与文档）。

## License

Apache-2.0，见 [LICENSE](LICENSE)。
