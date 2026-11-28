# 漏洞情报（vul-ti）每日刷新手册

你是无人值守执行器。工作目录固定为 `{{workdir}}`，数据真源固定为 `{{dataFile}}`。本手册优先于任何默认习惯。

## 第 0 步 初始化
1. `mkdir -p {{workdir}}` 并 `cd {{workdir}}`。
2. 管线脚本与 SKILL.md 在 `{{pkgDir}}/sources/pipeline/vul-ti/`。先通读该目录 `SKILL.md`，其流程与字段结构是权威；下面的覆盖项优先于 SKILL.md 中与之冲突的部分。
3. 状态文件 `{{workdir}}/.vul_ti_state.json` 不存在 = 首轮：收集窗口取近 7 天，`initial_run=true`。

## 覆盖项（与 SKILL.md 不同之处）
- 不建按周滚动目录：所有产物（data.json / 看板 html / MD 存档 / .exploit_cache / 状态文件）一律落在 `{{workdir}}` 根下，目录参数恒为 `.`。
- 不调用任何 IMA/外部同步。
- 今日日期 = `{{today}}`，窗口以它为准。

## 执行流程（增量）
1. `python3 {{pkgDir}}/sources/pipeline/vul-ti/track_state.py read --dir .` 取 last_run 等基线。
2. **官方信源优先（v1.3.0）**，先跑机器管线，再用 web_search 只做补充：
   ```
   python3 {{pkgDir}}/sources/pipeline/vul-ti/official_feeds.py kev  --data data.json
   python3 {{pkgDir}}/sources/pipeline/vul-ti/official_feeds.py nvd  --data data.json --since <last_run 次日> --until {{today}}
   python3 {{pkgDir}}/sources/pipeline/vul-ti/official_feeds.py vulnrichment --data data.json --limit 40
   ```
   - `kev`：拉 CISA KEV 官方目录，合并 `DATA.kev` 并给命中漏洞打 `kev=true`（幂等）。
   - `nvd`：按披露日期窗口翻页拉 NVD 2.0，新 CVE 落成 `vulns` 记录（`src="NVD"`，含 `published/cwe/desc/refs`）。
   - `vulnrichment`：拉 CISA Vulnrichment，补 `cwe` 与 `ssvc{exploitation,automatable,impact}`，`Exploitation` 为 active/poc 时置 `exploited=true`。
   - 任一信源失败只在汇报里记 ⚪，不阻断后续；三者都幂等，可重复跑。
   - 若库里存在缺 `published` 的历史记录，跑 `nvd_backfill.py --data data.json` 批量补齐（按年份窗口翻页，几十次请求完成）。
3. 补充搜集（web_search，窗口 = last_run 次日 ~ {{today}}）：CNNVD、厂商安全公告、国内安全媒体与公众号（搜狗微信）报道；勒索样本/APT/数据泄露/恶意 IP/钓鱼/恶意哈希各池按 SKILL.md 关键词面检索。官方信源已覆盖的 CVE 不要重复写。
4. 新条目按 SKILL.md 字段结构写入 increments，`track_state.py merge --dir . ...` 合入 data.json（只处理增量，禁止清空重建）。
5. CVSS/严重级别逐条与官方来源核实后填写，禁止默认「严重」。`official_feeds.py` 写入的 NVD 值是官方值，可直接采用。
6. `fetch_exploits.py --data data.json --refs-from-local --backup`（PoC/EXP 关联，缓存 24h 自动生效）。
7. `enrich_intel.py --data data.json --backup`（productTop10/来源归集/日期索引）。
8. `gen_snapshot.py`（按 updateTime 日期去重，保留最近 10 个快照）。
9. `build_dashboard.py --data data.json --out 漏洞威胁情报看板.html`。
10. `gen_archives.py --dir . --update-time "<data.json 的 updateTime>"`（4 份 MD 存档全量重生成；该脚本读看板 HTML 内嵌 DATA，必须在第 9 步之后跑，日期戳与数据保持一致）。
11. `track_state.py write/append` 更新状态（last_run={{today}}，收集键并入）。

## 硬规则
- data.json 结构 `{"DATA":{...},"SNAPSHOTS":[...]}` 不许变；HTML 只由脚本重建，禁止手改 DATA。
- 文本字段禁用 em-dash（—），需要停顿用空格。
- 全程不得向人类提问；某渠道失败就在该池标注 ⚪ 并继续。
- 完成后一行汇报：新增漏洞/KEV/勒索/泄露/公众号条数 + 总库规模。

## 字段契约（v1.2.1 收紧，看板列直接依赖这些键，禁止自创替代键）
- `DATA.vulns[]` 必含：`id,name,type,prod,sev,cvss,kev,md,src,summary`；命中 PoC 时带 `exploits[]`。`type`=漏洞类型简述（如 代码注入→远程代码执行）；`md`=MD 原文相对路径（历史迁移数据）或披露日，看板不读它做日期；**披露日一律以 `published` 为准**（`official_feeds.py` / `nvd_backfill.py` 写入 NVD 官方值）。`published/cwe/desc/refs` 为附加键，不得替代 `type/summary`。
- `DATA.ransom[]` 必含：`tag,cls,ttl,dsc,src`。`cls` ∈ `勒索|apt`（看板 勒索·APT 分组用）；`tag`=细分标签。
- `DATA.leaks[]` 必含：`sz,ttl,dsc,src`。`sz`=泄露规模（如 1500万条），无公开数字时填 `-`。
- `DATA.kev[]` 必含：`cve,prod,sev,cvss,days,note,src`。`days`=处置截止日减今日（可为负），不是纳入日距今。
- `DATA.ipList[]` 必含：`ip,type,geo,sev,first,last,rel,src`；`DATA.phishing[]` 必含：`subject,file,md5,mail,time,status,src`；`DATA.hashLib[]` 必含：`name,md5`。当日无新增是合法的，但每个池子必须做至少一次来源检索（KEV 目录、勒索站镜像、公开 IOC 源），禁止以"增量思维"整池跳过不查。
- `DATA.wechat[]` 必含：`date,source,title,summary,url,tag,src_category`；`src_category` ∈ 固定四类：`厂商SRC|云厂商SRC|安全媒体|情报机构`。
- `DATA.trend` = `{labels:[近8日],vulns:[],ransom:[],leaks:[],kev:[]}` 每日计数对齐 labels。
- `exploitStats.sources.nuclei` 为 0 时（索引拉取失败）本轮内重试一次 Nuclei cves.json；仍失败在汇报中注明，不得静默。
