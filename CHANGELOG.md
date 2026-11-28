# Changelog

本项目遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [0.0.1] — 2026-11-28

首个正式发布版。

### 新增

- **插件详情页（about）**：`locale/en.json` 与 `locale/zh.json` 补齐 `meta.title` / `meta.description` / `meta.detail`，描述覆盖功能、用法、精确 UI 标签与限制；详情文档按 DSH 规范拆分为「英文 `docs/DETAIL.md` / 中文 `docs/DETAIL.zh.md`，各含一张 640×300 自包含 SVG 预览图」。
- **真实预览图**：`docs/preview.svg` / `docs/preview.zh.svg`，取自运行中的 SecKanban 面板实拍（中英双语各一张）。
- **文档**：`docs/GUIDE.md` / `docs/GUIDE.en.md` 完整使用指南、`docs/MANIFEST_SPEC.md` 数据源 manifest 字段规范；原 `docs/DETAIL.md` 长文迁移至指南。
- **CHANGELOG.md** 与完整 README（安装、用法、内置数据源、开发说明）。

### 变更

- `package.json`：版本 `0.1.0` → `0.0.1`；`files` 增加 `cordis.patch.yml`；`exports` 增加 `"./icon": "./icon.svg"`（宿主图标解析优先取顶层 `icon`，导出作为兜底）。
- `docs/DETAIL.md` 由 68 行中文长文改为「仅一张预览图」的一行文档，中英文各自独立。

### 修复

- 文档中过时的数据规模数字（漏洞条数 3256 → 6231、载荷体积）按实际数据更新，并标注快照日期。
- 删除指南里重复的「数据载荷瘦身」段落与过时的「数据源现状（旧）」段落。

### 校验

- `npm pack` 产物清单核对：不含 `__pycache__/`、`.DS_Store`、`fixtures/`、`.seckanban/`、`.venv/`、`_ref/`。
- 解包后 tarball 冒烟：Host 端 `apply()` 正常注册 `/seckanban/api/*` 路由与 `seckanban_status` / `seckanban_refresh` / `seckanban_import` 三个工具。
- 宿主 Plugins 页核对：标题、描述、详情预览图（英文 + 中文）与图标均正常渲染。
