# 论文研究刷新手册（arxiv 数据源 · SecKanban 自动执行版）

## 路径
- 采集脚本（绝对路径，勿找其它副本）：`{{pkgDir}}/sources/pipeline/arxiv/fetch_arxiv.py`
- 数据文件：`{{dataFile}}`（覆盖式；禁止按日快照）

## 执行步骤
1. `python3 {{pkgDir}}/sources/pipeline/arxiv/fetch_arxiv.py --data "{{dataFile}}" --window-days 180 --max 1500`
   - 退出码 0：读末行 `OK added=... total=... query_fails=...`。
   - 退出码 2（SELFCHECK_FAILED）：数据文件已损坏，**不得手工修补**，报告后终止本轮（保留旧文件在 .seckanban/data 外自留一份再删除重建属人工决策，无人值守不做）。
2. query_fails>0 时逐条重跑失败主题一次（同一命令整体重跑即可，脚本幂等）；仍失败则记入汇报。
3. 打开数据文件抽查 3 条 items：topics 是否落在 9 主题内、date 非未来。
4. 若近 7 日新增中有与**安全运营/应急响应/AI安全**强相关的论文（≥3 篇），在 `{{workdir}}/arxiv_weekly_note.md` 追加一节 `## {{today}}`，5 行内中文要点（标题+一句为什么值得读+链接）。仅此一个人读文件，不新增其它产物。

## 硬规则
- 主题标签只能是：网络安全/AI安全/渗透测试/攻击演练/应急响应/安全运营/安全架构/安全体系/信息安全。
- 禁止改动 fetch_arxiv.py 的 QUERIES 表；扩展主题 = 修改脚本 + 同步 `sources/arxiv.json` views，属人工决策。
- 零新增合法：照常汇报，不得伪造成更新。
