<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="SecKanban 安全情报看板 — DeepSeek Harness 插件：漏洞、标讯、安全资讯、论文与 AI 前沿聚合在一个侧栏看板，每日自动刷新，支持导入 Skill 扩展数据源">
</p>

<p align="center">
  <a href="https://github.com/anyeduke11/dsh-seckanban/releases/tag/v0.0.1"><img src="https://img.shields.io/badge/version-0.0.1-1f6feb?style=flat-square" alt="version 0.0.1"></a>
  <img src="https://img.shields.io/badge/license-Apache--2.0-2da44e?style=flat-square" alt="Apache-2.0 License">
</p>

**SecKanban** — 单一侧栏入口的安全情报看板插件（DeepSeek Harness / DSH）。
**SecKanban** — a single-sidebar security-intelligence kanban plugin for DeepSeek Harness.

## 真实界面 / The board in action

<p align="center">
  <img src="./docs/preview.zh.svg" width="100%" alt="SecKanban 真实界面：5 个源页签（漏洞情报 6231 条）、漏洞 KPI、级别分布、趋势与 CVE 明细表，2026-11-28 快照">
</p>

<details>
<summary><strong>English UI preview</strong></summary>

<p align="center">
  <img src="./docs/preview.svg" width="100%" alt="SecKanban real interface in English: source tabs, vuln KPIs, severity mix, trend chart and CVE table">
</p>

</details>

## 这是什么 / What it is

- **一个侧栏入口** — 左栏点 `SecKanban` 图标即打开看板，不占用主会话。
- **多源页签** — 每个数据源一个页签：内置漏洞情报、标讯情报、安全资讯、论文研判、AI 前沿。
- **内置视图** — KPI 卡片、趋势折线、条形/直方图，明细表可搜索排序并一键 `导出CSV`。
- **每日自动刷新** — 刷新由后台 agent 会话按「刷新手册」采集并做确定性后处理；也可 ⟳ 立即刷新。
- **可生长** — `导入 Skill` 接入新数据源：解包 → 读 `SKILL.md` → 生成刷新手册与 manifest 草稿 → 人工确认 `启用该源`。
- **只读看板** — 插件从不直接写业务数据文件，写入只发生在后台刷新会话。

## 工作机制 / How it works

<p align="center">
  <img src="./assets/readme/workflow.svg" width="100%" alt="工作机制：数据接入 → 看板草稿（人工确认启用该源）→ 每日自动刷新（后台 agent 会话）→ 确定性后处理 → 看板消费（KPI、趋势、明细、导出CSV）">
</p>

- **刷新模型**：每个源带一份刷新手册（`sources/prompts/*.md`）与采集脚本（`sources/pipeline/`）；到点后由后台 agent 会话执行。对话里也可直接用工具驱动：`seckanban_status`（只读快照）、`seckanban_refresh`（启动采集会话）、`seckanban_import`（解包 skill 生成草稿）。
- **导入管线**：新 skill 解包后进入待定区（不自动启用），生成看板草稿与刷新手册，人工确认后才成为新页签。字段规范见 [docs/MANIFEST_SPEC.md](docs/MANIFEST_SPEC.md)。

## 快速开始 / Install

```bash
# CLI：dsh plugin 把参数透传给 pnpm，在指定 profile 里安装 release tarball
dsh plugin --profile desktop add \
  https://github.com/anyeduke11/dsh-seckanban/releases/download/v0.0.1/local-seckanban-0.0.1.tgz
```

- 安装后在 **Plugins 页**确认标题/描述/详情预览图，侧栏随即出现 `SecKanban` 入口。
- profile 里已有同名包（`@local/seckanban`）时先移除再装，否则返回 `already-installed`。
- 插件不含任何凭据；各数据源所需账号/密钥由对应 skill 自己从环境变量读取。

## 日常使用 / Usage

| 操作 | 入口 |
|---|---|
| 打开看板 | 侧栏 `SecKanban` 图标 |
| 切换数据源 | 顶部源页签 |
| 立即刷新当前源 | 工具栏 ⟳ 刷新 |
| 配置自动刷新 | 工具栏 ⚙ 配置看板 → `自动刷新（每日）` |
| 接入新数据源 | `+ 导入 Skill` → 后台分析 → `启用该源` |
| 导出明细 | 表格右上角 `导出CSV` |
| 删除源 | 源菜单 `删除`（仅移除 manifest 并退订每日任务，脚本与数据保留） |

## 内置数据源 / Built-in sources

| 页签 | 数据 | 刷新 |
|---|---|---|
| 漏洞情报 | NVD / KEV / Vulnrichment 增量（6,231 条 + 10 快照） | 每日 10:00 |
| 标讯情报 | 金融网安标讯活跃池（343 条） | 每日 10:00 |
| 安全资讯 | RSS/API 聚合 + agent 归类（920 条） | 每日 10:10 |
| 论文研判 | arXiv 9 主题车道（791 条） | 每日 10:20 |
| AI 前沿 | AI HOT / 小互 / AGI Hunter（1,204 条） | 每 2 小时 |

> 条目数为 2026-11-28 快照。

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
# 本地目录作为插件源（开发模式）：
# 在 DSH profile 的 package.json 中加入 "@local/seckanban": "link:/Users/duke/Documents/vul-ti"
npm pack --dry-run     # 检查打包内容
node scripts/smoke-pack.mjs <解包后的包目录>   # 对发布包冒烟
```

包结构：`index.js`（Host：路由 `/seckanban/api/*` + 三个工具）、`client.js`（前端看板）、`sources/`（manifest、刷新手册、采集脚本）、`locale/`（插件详情文案）、`docs/`（预览图与文档）。README 视觉素材在 `assets/readme/`，不随插件包分发。

## License

Apache-2.0，见 [LICENSE](LICENSE)。
