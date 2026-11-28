# 标讯刷新手册（bid-news 数据源 · SecKanban 自动执行版）

依据 bid-news-collection skill v1.9.1，随包副本在 `{{pkgDir}}/sources/pipeline/bid-news/`（SKILL.md、references/、config.json 同源）。

## 路径与变量
- 工作目录（产物目录）：`{{workdir}}`
- 唯一活跃池数据文件：`{{dataFile}}`（即 bids_latest.json，覆盖写，禁止逐日快照文件）
- 今日日期：{{today}}；采集窗口 = 当日 + 前 5 天
- 脚本目录（一律用此绝对路径，勿找其它副本）：`{{pkgDir}}/sources/pipeline/bid-news/scripts/`

## 执行步骤
1. 读 `{{dataFile}}` 的 meta（collect_date、active_count）建立基线。
2. 按 SKILL.md 第 2 步多渠道 web_search 采集当日+前5天金融行业网络安全标讯（招标公告/中标结果/候选人公示；四线关键词 AND/OR 组合作息表见 SKILL.md）。
3. 第 3 步提取 12 标准字段并分类打标；第 4 步 WebFetch 核实链接（目标 ≥85%，失败标 ⚪）。
4. 第 4.5 步 `merge_daily.py --date {{today}} --increments increments.json`（唯一写入口；禁止自建 merge 脚本）。
5. 第 5 步 `archive_manager.py --date {{today}} --input ...`（生命周期 + 跨月归档）。
6. 第 6/6b/7 步 `gen_md.py`（全量+简报）、`build_dashboard.py`（HTML 看板+日报）、`gen_excel.py --by-month`。
7. 跳过 IMA 同步（第 8 步）——看板由 SecKanban 呈现，IMA 留给人工按需触发。
8. 第 9 步 `health_check.py --date {{today}}`；退出码 2（P0）时不得覆盖 bids_latest.json 已验证版本，报告失败原因。

## 数据口径硬规则（分析器/看板依赖，违反即返工）
- **金额统一为万元数值**：源为元时除以 10000 再写入；确实未公开写字符串 `"未公开"`。存量中 6 条疑似元值（>100000 的数字）在本次 merge 时一并规约。
- lifecycle / status / verified 字段口径保持现状（status 允许带日期后缀自由文本）。
- 禁止在 `{{workdir}}` 根目录新增逐日快照或一次性脚本。
- 若当日搜索通道全部失败（零新增），仍要完成后处理与 health_check，并在总结中明确"零增量+原因"。

## 完成汇报
输出：新增条数、状态变更条数、归档条数、health_check 结论（P0/P1/健康）、`{{dataFile}}` 最终大小与 mtime。
