# 安全资讯刷新手册（sec-news 数据源 · SecKanban 自动执行版）

## 路径
- 资讯源清单（用户可编辑）：`{{pkgDir}}/sources/feeds/sec-news.json`
- 采集脚本：`{{pkgDir}}/sources/pipeline/sec-news/fetch_news.py`
- 打标合并脚本：`{{pkgDir}}/sources/pipeline/sec-news/merge_news.py`
- 数据文件：`{{dataFile}}`（覆盖式；禁止按日快照/备份文件）

## 执行步骤
1. 抓取：`python3 {{pkgDir}}/sources/pipeline/sec-news/fetch_news.py --feeds "{{pkgDir}}/sources/feeds/sec-news.json" --data "{{dataFile}}" --window-days 30 --max 1500`
   - 读末行 `OK added=... total=... feeds_ok=x/y unclassified=n` 与 `FAILED_FEEDS:` 行。
   - 退出码 2（SELFCHECK_FAILED）：数据文件损坏，报告后终止，不得手工修补。
2. RSS 失败源的兜底：对 FAILED_FEEDS 中每个源，若其 url 是站点首页/列表页可访问的，用 web_fetch 抓当日热门 3-8 条（只收明确的安全资讯），整理为 `{"add":[{"title","url","date","source","snippet"}...]}` 写入临时文件，然后 `python3 {{pkgDir}}/sources/pipeline/sec-news/merge_news.py --data "{{dataFile}}" --increments <tmp.json>`。add 内条目必须带真实 url，禁止编造；抓不到就放弃该源并记入汇报。
3. 归类打标（核心智力步骤，agent 完成）：读数据文件 `meta.pending_unclassified` 列出的 id（3 天内新增未归类），逐条判定并写入 increments：
   - `category` ∈ 合规监管 | 漏洞情报 | 威胁情报 | 技术攻防 | 运营应急 | 行业动态 （六选一，宁缺毋滥：判不准留 "" 下轮再判）
   - `heat` 0-5：行业普遍关注度（重大勒索/0day/监管处罚=5，一般研究/厂商动态=2-3，软文=1）
   - `advice` 仅 heat≥4 必填三项：`protect`(防护)/`detect`(检测)/`respond`(应急)，每项≤60字，面向一个人的安全团队，具体可执行（如"排查暴露的 XX 面板；上 Y 规则；备 Z 流程"）；无实际动作就留 heat=3 不写 advice。
   - 汇总为 `{"updates":[{"id","category","heat","advice"}...]}` → `python3 {{pkgDir}}/sources/pipeline/sec-news/merge_news.py --data "{{dataFile}}" --increments <tmp.json>`
4. 汇报：新增/失败源/归类条数/高热条数、`{{dataFile}}` 大小 mtime。


## 无 RSS 站点的抓取兜底（crawl4ai）
- 清单里 `enabled:true` 但无 `adapter` 且抓取失败的源（站内无 RSS/Atom、返回 HTML 或 403），下一步用通用抓取器：
  `python3 {{pkgDir}}/sources/pipeline/sec-news/crawl_fallback.py --url <站点列表页> --source "<源名>" --limit 8 --json > /tmp/crawl_<源名>.json`
  该脚本优先用 crawl4ai（已装时能渲染 JS 重页面），未安装时自动退化为 urllib+HTML 解析；输出含 `add` 数组，可直接 `merge_news.py --data "{{dataFile}}" --increments /tmp/crawl_<源名>.json` 补录。
- 专用适配器优先：SecWiki(secwiki)/安全内参(secrss)/AI HOT(aihot)/AGI Hunter(agihunt) 已在 `sources/pipeline/sec-news/fetch_news.py` 的 `ADAPTERS` 中实现，清单里写 `adapter` 字段即可，不需要走 crawl4ai。
- crawl_fallback 抓到的条目标题若来自 URL slug（英文连字符转空格），必须用真实页面标题覆盖后再 merge；宁可少录也不要用 slug 当标题。
- crawl4ai 属可选依赖（`pip install crawl4ai && playwright install chromium`），未安装不影响主流程。

## 硬规则
- fetch_news.py 不会覆盖已归类条目的 category/heat/advice；merge_news.py 是唯一写入口，禁止直接编辑数据文件。
- 分类必须基于标题+snippet 的字面证据，不确定宁可留空；advice 不得虚构 CVE 号、IOCs、法规文号。
- 用户改过 `{{pkgDir}}/sources/feeds/sec-news.json` 后（含新增源 enabled:true），本轮自然生效，不需要额外步骤。
- 零新增合法：照常完成后处理与汇报。

## 监管/标准站点（RSS 不可达，步骤 2 的 web_search 兜底清单）
每轮用 web_search/web_fetch 快查以下站点近 3 日动态（合规定类），无新增不硬凑：
- 国家金融监督管理总局（含行政处罚） nfra.gov.cn；证监会 csrc.gov.cn；人民银行 pbc.gov.cn
- 全国金标委 cfstc.pbc.gov.cn/bzgk；TC260 tc260.org.cn；等保网 djbh.net
- 数说安全 shushuoanquan.com（行业研究，低频）
分类口径（沿用 news-subscription-lite）：处罚/监管通报/征求意见 → 合规监管（heat 5）；GB/T·JR/T·关基·密评 → 合规监管（heat 4）；AI 风险事件 → 技术攻防或威胁情报；厂商动态/融资/报告 → 行业动态（heat 1-2）。
同一事件多源报道 heat +1（封顶5）且 verify_state 填 ✅多源核实；仅单源 ⚪单源；关键信息矛盾 category 留空并在 snippet 末尾注「存疑待核」。

## 维护原则
- 资讯源清单 `{{pkgDir}}/sources/feeds/sec-news.json`：停用 > 删除（enabled:false），替换 > 删除。
- 历史全量在 news-subscription-lite 知识库（~/你的知识库/raw/11安全资讯/wiki/），看板池只保留动窗口；`{{pkgDir}}/sources/pipeline/sec-news/import_lite_kb.py` 可重入补历史，已执行过。
