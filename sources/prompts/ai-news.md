# AI 前沿每日（每 2 小时）刷新手册（ai-news 数据源 · SecKanban 自动执行版）

## 路径
- 资讯源清单（用户可编辑）：`{{pkgDir}}/sources/feeds/ai-news.json`
- 采集脚本：`{{pkgDir}}/sources/pipeline/ai-news/fetch_ai_news.py`
- 打标合并脚本：`{{pkgDir}}/sources/pipeline/sec-news/merge_news.py`
- 数据文件：`{{dataFile}}`（覆盖式；禁止按日快照/备份文件）

## 执行步骤
1. 抓取（全量）：
   `python3 {{pkgDir}}/sources/pipeline/ai-news/fetch_ai_news.py --feeds "{{pkgDir}}/sources/feeds/ai-news.json" --data "{{dataFile}}" --window-days 14 --max 3000`
   读末行 `OK added=... total=... today=... feeds_ok=x/y unclassified=n` 与 `FAILED_FEEDS:`。
   退出码 2（SELFCHECK_FAILED）= 数据文件损坏，报告后终止，不得手工修补。
2. RSS/API 失败兜底：对 FAILED_FEEDS 中的源，用 web_fetch 抓其首页/日报页当日条目（3-8 条真实链接），整理 `{"add":[{"title","url","date","source","snippet"}...]}`，用 `merge_news.py --data "{{dataFile}}" --increments <tmp.json>` 补录。禁止编造链接。
3. 归类打标（agent 完成，核心步骤）：读 `meta.pending_unclassified`（近 2 天未归类 id），逐条判定：
   - `category` ∈ `模型发布 | 产品应用 | 研究论文 | 公司动态 | 行业投融资 | 政策监管 | 开源工具 | 观点评论`（八选一；判不准留 ""）
   - `heat` 0-5：全网关注度（头部模型发布/重大融资/监管处罚=5；常规产品更新/论文=3；软文泛谈=1）
   - 汇总 `{"updates":[{"id","category","heat"}...]}` → `python3 {{pkgDir}}/sources/pipeline/sec-news/merge_news.py --data "{{dataFile}}" --increments <tmp.json>`
4. 汇报：新增/今日总量/失败源/归类条数/高热条数。

## 硬规则
- 分类必须基于标题+摘要字面证据；不确定宁可留空，下一轮再判。
- AI HOT 的 API 需带指定 UA（已在 feeds 清单的 `user_agent` 字段中配置，勿删）。
- 每 2 小时一轮，零新增合法：照常完成后处理并汇报，不得伪造成新增。
- 禁止直接编辑数据文件（唯一写入口是采集脚本与 merge_news.py）。
