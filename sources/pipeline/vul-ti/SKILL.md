---
name: vul-ti
version: 1.2.0
description: 漏洞与威胁情报（Vulnerability & Threat Intelligence）采集、增量合并与看板生成。当用户需要收集国内外漏洞资讯、威胁情报、爬取国内安全公众号文章、生成 HTML 看板、存档文档及完整 MD 文档时触发。支持每次执行在已有数据上增量追加、记录收集状态避免重复。触发词：漏洞情报、威胁情报、安全资讯、vul-ti、Vul TI、漏洞看板、威胁看板、漏洞文档、CVE 收集、更新情报、增量更新、情报汇总、安全日报、安全周报、CISA KEV、APT、数据泄露、采集漏洞、CNNVD、安全通告。不要用于一般性安全技术问答或网络安全咨询，仅用于情报采集与归档。
agent_created: true
---

# Vul TI — 漏洞与威胁情报采集系统

## 概述

本 Skill 封装了完整的漏洞与威胁情报采集、增量合并与看板生成管线。区别于一次性脚本，**本 Skill 的核心机制是状态文件驱动的增量管线**：每次执行前读取 `.vul_ti_state.json`，仅收集尚未收录的 CVE/技术文章/公众号文章，合并到已有数据中，保证不重复不覆盖。

## 核心机制：状态文件与增量管线

### 状态文件（.vul_ti_state.json）

存储在工作目录（如 `漏洞情报_2026W28/`）下，记录每次执行的收集成果：

| 字段 | 说明 |
|------|------|
| `last_run` | 末次执行时间（ISO 8601 含时区） |
| `last_week` | 末次覆盖的周次（如 "2026W28"） |
| `collected_cves` | 已收集的 CVE ID 列表（去重依据） |
| `collected_wechat_urls` | 已收集的微信文章 URL 列表 |
| `collected_ransom_keys` | 已收集的勒索条目 key 列表 |
| `collected_apt_keys` | 已收集的 APT 条目 key 列表 |
| `collected_leak_keys` | 已收集的数据泄露条目 key 列表 |
| `latest_vuln_count` | 末次执行时漏洞总数 |
| `latest_wechat_count` | 末次执行时微信文章总数 |
| `initial_run` | 是否为首次运行 |

### 增量管线流程

```
[开始] → ① 读取状态文件
       → ② 搜索/抓取最新情报
       → ③ track_state.py diff → 计算增量
       → ④ 仅处理增量数据
       → ⑤ track_state.py merge → 合并到现有 DATA
       → ⑥ 更新状态文件 (append CVE/URL/keys)
       → ⑦ 生成 MD 文档（仅增量部分有新文件）
       → ⑧ 刷新 HTML 看板 DATA 区块
       → ⑨ 更新 README 索引
       → [结束]
```

## 触发条件

当用户表述以下意图时触发此 Skill：
- "帮我收集本周国内外漏洞和威胁情报"
- "更新一下漏洞看板"
- "运行 vul-ti"
- "增量更新漏洞情报"
- "今日有没有新的漏洞/威胁情报"
- "把最近的漏洞资讯补到看板上"
- "执行每日漏洞采集"

## 状态管理工具

> **脚本路径纪律（必读，避免每轮重复排障）**
> `track_state.py` / `gen_archives.py` / `gen_snapshot.py` / `build_dashboard.py` / `fetch_exploits.py` / `enrich_intel.py`
> **只存放在 Skill 目录** `~/.workbuddy/skills/vul-ti/scripts/`，**不会**被复制到情报工作目录（如 `漏洞情报_2026W28/`）。
> 在工作目录内直接 `python3 gen_archives.py` 会报「文件不存在」。正确调用方式：
> ```bash
> SC=~/.workbuddy/skills/vul-ti/scripts
> cd 漏洞情报_2026W28/
> python3 $SC/track_state.py read --dir .
> python3 $SC/fetch_exploits.py --data data.json --refs-from-local --backup   # PoC/EXP 关联（可选但推荐）
> python3 $SC/enrich_intel.py --data data.json --backup                       # 产品Top10/来源/日期索引（可选但推荐）
> python3 $SC/build_dashboard.py --data data.json --out 漏洞威胁情报看板.html
> python3 $SC/gen_snapshot.py 漏洞威胁情报看板.html --keep 10
> python3 $SC/gen_archives.py --dir . --html 漏洞威胁情报看板.html --update-time "YYYY-MM-DD HH:MM CST"
> ```
> 仅 `update_html_wechat.py` / `gen_wechat_md.py` / `build_wechat_clean.py` / `inc_MMDD.py`
> 属于工作目录内的本地脚本，可直接在工作目录执行。
> 下文示例中的 `python3 xxx.py` 均指上述 `$SC/xxx.py`。

### scripts/track_state.py

```bash
# 1. 读取当前状态
python3 track_state.py read --dir 漏洞情报_2026W28/

# 2. 写入/更新状态（自动设 last_run）
python3 track_state.py write --dir 漏洞情报_2026W28/ \
  --json '{"last_week":"2026W29","latest_vuln_count":20}'

# 3. 追加已收集项（每次收集新数据后调用）
python3 track_state.py append --dir 漏洞情报_2026W28/ \
  --cve '["CVE-2026-99999","CVE-2026-88888"]'
python3 track_state.py append --dir 漏洞情报_2026W28/ \
  --wechat '["https://weixin.sogou.com/xxx"]'
python3 track_state.py append --dir 漏洞情报_2026W28/ \
  --intel '{"kind":"ransom","keys":["ransom::LockBit-2026-07::勒索"]}'

# 4. 计算增量差异
python3 track_state.py diff --dir 漏洞情报_2026W28/ \
  --all-cves '["CVE-2026-aaa","CVE-2026-bbb"]' \
  --all-wechat '[{"url":"https://..."}]'
  # 返回 {"new_cves":[...], "new_wechat":[...], ...}

# 5. 合并数据（去重后输出完整 DATA）
python3 track_state.py merge --dir 漏洞情报_2026W28/ \
  --json '{"existing":{"vulns":[...],"wechat":[...]},"new":{"vulns":[...],"wechat":[...]}}'
```

**关键约束**：
- 始终使用 managed Python：`/Users/duke/.workbuddy/binaries/python/versions/3.13.12/bin/python3`
- 状态文件路径 = `{work_dir}/.vul_ti_state.json`，需写入权限

### scripts/fetch_exploits.py（PoC/EXP 脚本抓取与关联）

通过公开批量索引建立 `CVE -> exploits[]` 映射，为每条漏洞关联**验证脚本（poc）/ 利用脚本（exp）**。
仅向 vuln 追加一个**可选字段** `exploits`（`[{kind,source,url,title,detail}]`），不改动任何既有字段，
与 `merge_vulns` / `build_dashboard` / `gen_snapshot` / `gen_archives` 完全兼容；抓不到的漏洞该字段缺省，渲染端显示「—」。

```bash
SC=~/.workbuddy/skills/vul-ti/scripts
cd 漏洞情报_2026W28/
python3 $SC/fetch_exploits.py --data data.json --refs-from-local --backup
# 调试：python3 $SC/fetch_exploits.py --data data.json --only CVE-2026-123456 --dry-run
# 刷新：python3 $SC/fetch_exploits.py --data data.json --refresh-cache
```

- **数据源**（无需 API Key，按 CVE 批量 join，避免逐条请求）：
  ExploitDB `files_exploits.csv`（GitLab 镜像，exp）、Nuclei `cves.json`（JSONL，poc）、
  Metasploit `modules_metadata_base.json`（exp）、`--refs-from-local`（本库 refs/MD 中的脚本链接，已排除公告类 url）。
- **缓存**：`<工作目录>/.exploit_cache/`，TTL 默认 24h（`--ttl` 可调），`--refresh-cache` 强制刷新。
- **幂等**：按 `(source+kind+url)` 去重合并，不覆盖已有条目；重复执行安全。
- **统计**：结果写入 `DATA.exploitStats`（lastFetch / withScripts / totalScripts / poc / exp / sources），
  看板 KPI 与存档索引头部自动读取。
- **建议频率**：每周 1 次或大版本漏洞批量入库后执行；`--backup` 会在写盘前留 `data.json.bak_fetch_<时间戳>`。

### scripts/enrich_intel.py（产品 Top10 + 来源记录 + 日期检索索引）

对 `data.json` 做**幂等视图增强**，只追加 5 个可选字段，不触碰既有数据：
`DATA.productTop10` / `DATA.vendorTop10` / `DATA.sourceRecords` / `DATA.itemMeta` / `DATA.intelStats`。

```bash
SC=~/.workbuddy/skills/vul-ti/scripts
cd 漏洞情报_2026W28/
python3 $SC/enrich_intel.py --data data.json --backup
```

- **产品清洗口径**：剔除「NVD 待补全 CPE」等占位值与 the/is/through/versions 等英文残片（本次清洗掉 809 条噪声）；
  多产品串按 `；;|、/` 切分取首个有效项；去括号版本说明、`< 2.1.3` 约束与尾部版本号；按前缀 + 别名归厂商
  （Windows/SharePoint/Office → Microsoft，Siebel → Oracle 等）。TOP10 含 count / 厂商 / 最高危级 / KEV 数 / 样例 CVE。
- **来源归集**：跨 vulns / exploits / ransom / leaks / kev / ipList / phishing / hashLib / wechat 九个池按域名聚合
  （GitHub/GitLab 保留 `域名/owner/repo` 粒度），推断类型（厂商SRC / 官方机构 / 利用脚本库 / 安全媒体 / 内部本地 / 其他），
  记录 count、覆盖池、首见/最近日期、KEV 与脚本数、最多 400 个关联情报键。
- **日期索引 `itemMeta`**：键格式 `v:CVE-xxx` / `r:0` / `l:0` / `k:0` / `ip:0` / `p:0` / `h:0` / `w:0`，
  值 `{d:YYYY-MM-DD, s:依据}`。日期依据优先级：`published`(NVD披露日) → `_inc_YYYYMMDD.py`(真实收录日) →
  `SNAPSHOTS`(快照首次见载日，**仅为时间上界，不等于披露日**) → 正文/时间字段（公众号、钓鱼、IP、勒索泄露正文）。
  无日期条目不写入 itemMeta，`intelStats.undatedItems` 记录数量。
- **建议频率**：每日增量合并后、重建看板前执行（与 `fetch_exploits.py` 同为可选增强步骤）。`--backup` 留
  `data.json.bak_enrich_<时间戳>`。历史快照缺少这些字段时看板自动降级为空，不会报错。

## 看板能力（2026-11-20 升级）

模板 `vul_ti_template.html` 为**线性科技风 light 主题**（浅蓝/淡青、细网格底纹、hairline 边框、粘性导航、顶部阅读进度条、打印优化），
沿用 `tech-light` CSS 变量体系；所有 class 名与 `const DATA` / `const SNAPSHOTS` 占位符契约保持不变，`gen_archives.py` 解析不受影响。

- **多字段排序**：所有页签均带排序控件（字段下拉 + 升/降序按钮），表头亦可点击切换。
  - 漏洞情报：CVSS 评分 / 收录时间 / 披露时间(published) / 漏洞编号 / 严重度 / 漏洞名称；默认 CVSS 降序。
  - 其余页签：勒索·APT、数据泄露、CISA KEV、恶意 IP、钓鱼社工、恶意哈希、公众号情报各有对应字段。
  - 排序稳定实现：空值恒置末位（不随方向翻转）；编号/评分用数值比较、字符串用 `localeCompare(numeric)`；
    `published` 仅 67/3240 条具备，故提供「收录时间」（按数组下标，即入库先后）作为时间排序的可靠口径。
- **PoC/EXP 关联展示**：漏洞表新增「验证/利用脚本」列，以 `PoC n` / `EXP n` 徽标呈现，点击展开脚本直链与来源；
  筛选栏增加「仅看有脚本」开关；KPI 行增加「关联 PoC/EXP 漏洞」卡片。
- **受影响产品 TOP10**：概览区第三张卡片展示清洗后的产品 TOP10 横向条形图（悬停看厂商、KEV 数、最高危级与样例 CVE），
  数据与开关盒同源；`gen_archives.py` 同步在漏洞存档写入「受影响产品 TOP10」表格与清洗口径说明。
- **情报来源页签**：新增第 9 个页签，含「来源清单」与「情报时间线」两个子视图，共用日期区间过滤
  （快捷近 7/30/90 天 + 自定义起止日 + 全部）：
  - 来源清单：类型筛选、关键词搜索、星标、备注（localStorage 持久化，不写回 data.json）、
    按关联数/首见/最近/名称/类型排序、50 条分页、CSV 导出；点「查看情报」下钻到该来源。
  - 情报时间线：按日期区间检索全部带日期情报（默认 3720+ 条），显示日期依据标签、情报类型、标题与原文链接；
    可按日期/类型/标题/来源排序、50 条分页。
  - 日期依据在界面明示：「快照见载日」只表示该条目在该日快照中已存在，是首次收录时间的上界，不作披露日解读。
- **存档索引**：`gen_archives.py` 在漏洞存档增加「验证/利用脚本」列（首条直链 + 数量）与「受影响产品 TOP10」章节，
  头部输出脚本统计与排序口径；组内排序改为 CVSS 降序 + 编号升序，与看板默认一致。

> ⚠️ 模板维护纪律：只能通过 `build_dashboard.py` 注入数据重建 HTML，禁止手改已生成看板的 `const DATA` 块；
> 修改模板后必须执行 `node --check`（抽取 `<script>` 内容）与一次完整 build→snapshot→archives 回归。

## 执行步骤

### 步骤 1：准备工作目录

```python
work_dir = "漏洞情报_2026W28/"  # 按当前周次
# 检查目录是否存在，不存在则创建
```

通过 `track_state.py read --dir {work_dir}` 读取历史状态：
- 若 `initial_run == true`：全量采集
- 若已有数据：增量采集（仅新 CVE / 新文章）

### 步骤 2：读取现有 DATA

**优先读取 `data.json`（唯一真源）**，其 `DATA` 字段即当前完整数据：
- `DATA.vulns` — 现有漏洞列表
- `DATA.ransom` / `DATA.leaks` — 威胁情报
- `DATA.kev` — 逾期列表
- `DATA.wechat` — 微信文章
- `DATA.ipList` / `DATA.phishing` — 恶意 IP / 钓鱼（这些是演示数据，非必要不重置）

```python
import json
data = json.load(open("data.json", encoding="utf-8"))["DATA"]
```

> 若 `data.json` 缺失（旧工作目录迁移场景），可用 `gen_snapshot.py`/`build_dashboard.py` 的兜底逻辑从 HTML 重建；
> 日常增量**绝不要**再回到「解析 HTML 抽 DATA」的老路。

# 方式二（手写正则，注意 JS true/false 与 Python 的差异）：
import re, json
html = open("漏洞威胁情报看板.html", encoding="utf-8").read()
m = re.search(r"const DATA\s*=\s*(\{.*?\n\};)", html, re.DOTALL)
if m:
    raw = m.group(1).rstrip().rstrip(";").strip()
    # 用 json.loads 前需将 JS 布尔值替换为 JSON 合法值
    # 注意：仅替换不在字符串内的 true/false，建议优先用方式一
```

### 步骤 3：采集新情报

**3a. 搜索网络漏洞资讯**  
使用搜索引擎搜索最近一周的漏洞和威胁情报：
- 关键词：CVE、CNNVD、漏洞预警、威胁情报、APT、勒索、数据泄露
- 来源优先：CNNVD、NVD、CISA KEV、安全厂商公告、BleepingComputer、SecurityWeek、The Hacker News

**3b. 抓取微信公众号（搜狗微信）**  
使用 `wechat-article-search` Skill 脚本：
```bash
# 脚本路径
SKILL_DIR="/Users/duke/.workbuddy/skills/wechat-article-search"
NODE="/Users/duke/.workbuddy/binaries/node/versions/22.22.2/bin/node"

# 搜索关键词（每个 -n 8，sleep 3 秒）
$NODE "$SKILL_DIR/scripts/search_wechat.js" -n 8 -k "漏洞预警" -o "微信原始抓取/wx_vuln.json"
$NODE "$SKILL_DIR/scripts/search_wechat.js" -n 8 -k "威胁情报" -o "微信原始抓取/wx_ti.json"
# ... 其他关键词

# 合并过滤
python3 build_wechat_clean.py
```

⚠️ 若 `cheerio` 丢失，先 `cd $SKILL_DIR && /Users/duke/.workbuddy/binaries/node/versions/22.22.2/bin/npm install cheerio`（需 `dangerouslyDisableSandbox`）。

### 步骤 4：计算增量（去重）

```bash
python3 track_state.py diff --dir {work_dir} \
  --all-cves '[...]' \
  --all-wechat '[{"url":"..."}]'
```

仅对 **diff 结果为新的** 条目执行后续处理：

1. **新 CVE** → 写完整 MD 文档到 `漏洞文档/`（命名 `CVE编号_简述.md`）
2. **新微信公众号文章** → 清理 source/time/summary 字段
3. **新威胁情报** → 更新 MD 汇总文档

### 步骤 5：合并数据

```bash
python3 track_state.py merge --dir {work_dir} \
  --json '{"existing":{...现有DATA字段...},"new":{...新增字段...}}'
```

输出合并后的完整 DATA（已去重）。将其写入 `data.json` 的 `DATA` 字段：
```python
import json
blob = json.load(open("data.json", encoding="utf-8"))
blob["DATA"] = merged_data          # merge 的输出
json.dump(blob, open("data.json","w",encoding="utf-8"), ensure_ascii=False)
```
随后在步骤 7 用 `build_dashboard.py` 重建 HTML。

### 步骤 6：更新状态

```bash
python3 track_state.py append --dir {work_dir} \
  --cve '["CVE-xxx","CVE-yyy"]' \
  --wechat '["url1","url2"]'

python3 track_state.py write --dir {work_dir} \
  --json '{"last_week":"2026W28","latest_vuln_count":20,"latest_wechat_count":15}'
```

### 步骤 7：生成 / 更新 HTML 看板（模板 + 数据注入，**取代整页 DATA 重写**）

> ⚠️ **架构原则（务必遵守，避免再次损坏骨架）**：HTML 不再是数据载体，而是「模板 + 注入」的产物。
> **唯一真源是 `data.json`**（`{"DATA":{...},"SNAPSHOTS":[...]}`）。任何增量更新都只改 `data.json`，再调用
> `build_dashboard.py` 由模板重建 HTML。**切勿再写脚本去正则替换 HTML 里的 `const DATA =` 块**——这正是此前骨架
> 被截坏、整页乱码的根因。

1. 合并后的完整 DATA 写入 `data.json`（仅更新 `DATA` 字段；快照由步骤 7.5 维护）。
2. 调用构建器重建 HTML：
   ```bash
   SC=~/.workbuddy/skills/vul-ti/scripts
   python3 $SC/build_dashboard.py --data data.json --out 漏洞威胁情报看板.html
   ```
   - 构建器读取 `vul_ti_template.html`（含 `__DATA_PLACEHOLDER__` / `__SNAPSHOTS_PLACEHOLDER__` 占位符），
     把 `data.json` 序列化为 JSON 字符串**直接替换占位符**后写出完整 HTML。
   - 全程只做「字符串替换 + 写文件」，绝不解析或改写已生成的 4MB 级 HTML，骨架零损坏风险。
   - 数据中的 `<` 会被转义为 `\u003c`，杜绝 `</script>` 击穿脚本上下文。
3. 更新 `updateTime` 字段（写入 data.json 的 DATA.updateTime 再重建）。
4. `wechat` 是 DATA 的一个普通数组，由 `update_html_wechat.py` 在 data.json 层面更新后重建，无需特殊位置约束。

⚠️ `update_html_wechat.py` 脚本会每日刷新微信情报，新机制为：读 `data.json` → 用 `微信情报_clean.json` 覆盖 `DATA.wechat` → 写回 `data.json` → 调 `build_dashboard.py` 重建 → 调 `gen_snapshot.py` 同步快照。
```bash
python3 update_html_wechat.py
```

### 步骤 7.2：情报视图增强（产品 TOP10 / 来源 / 日期索引，可选但推荐）

在步骤 7 重建看板**之前**执行，确保新字段被注入 HTML：
```bash
SC=~/.workbuddy/skills/vul-ti/scripts
python3 $SC/enrich_intel.py --data data.json --backup
```
产物为 `DATA.productTop10` / `vendorTop10` / `sourceRecords` / `itemMeta` / `intelStats`；
看板概览区产品 TOP10 图与「情报来源」页签依赖这些字段，缺失时自动显示空态，不阻断主流程。

### 步骤 7.5：历史快照（首页日期切换查看历史看板）

看板支持在首页顶部「历史看板」切换器点击日期，查看当日生成的完整历史快照，与当日实时数据互不干扰。

**前端机制**（已内置，无需重复注入）：
- `const LATEST = JSON.parse(JSON.stringify(DATA))` 在加载时克隆当前数据作为「最新」基准。
- `const SNAPSHOTS = [...]` **独立存储**历史快照数组（每次自动化注入，**不放在 DATA 内**），因此每日 wechat 同步不会覆盖历史快照。
- 每个快照结构：`{date:"2026-07-14", label:"2026-07-14 10:43", snapshot:{...完整DATA...}}`。
- 切换逻辑：`buildDateSwitch()` 生成日期按钮；`loadSnapshot(s)` 用 `Object.assign(DATA, snapshot)` 原地切换并调用 `renderAll()` 重渲染；手动录入钓鱼/IP 时自动 `loadSnapshot(null)` 切回最新；`getWechat()` 统一兼容 `wechat` 为数组或字符串。

**生成 / 同步历史快照**：
```bash
python3 gen_snapshot.py 漏洞威胁情报看板.html --keep 10
```
- 读取 `data.json`（唯一真源），将当日完整 `DATA` 按 `updateTime` 日期去重、保留最近 `--keep`（默认 10）个快照写回 `data.json`。
- **随后自动调用 `build_dashboard.py` 由模板重建 HTML**（注入最新 DATA + SNAPSHOTS），不再直接改写 HTML 内的 SNAPSHOTS 块。
- `update_html_wechat.py` 在每日写入后亦会调用本脚本，确保当日 wechat 同步进快照。

⚠️ 历史快照内联存储于 HTML（约每快照 50KB），保留 10 个约 500KB，属本地看板可接受范围；如需瘦身调小 `--keep`。

### 步骤 8：生成存档文档（永久归档记录）

执行 `gen_archives.py` 从 HTML DATA 提取全部记录，生成 4 类存档 MD 文档：

```bash
python3 scripts/gen_archives.py --html 漏洞威胁情报看板.html --dir .
```

生成的 4 个存档文档：

| 文件 | 内容 | 分组 |
|------|------|------|
| `漏洞文档_存档索引.md` | 完整漏洞清单 + 按严重/高危/中危/低危分组 | 含 KEV 标记与逾期详细表 |
| `威胁情报_存档索引.md` | 勒索软件 / APT / 数据泄露分类索引 | 每条带原文链接 |
| `恶意IP_存档.md` | 所有恶意 IP + 高危/中危/低风险分类 + 统计摘要 | 含地区分布与攻击类型统计 |
| `钓鱼社工攻击_存档.md` | 所有钓鱼事件 + 按待处置/已拦截/已闭环分组 | 含 MD5 哈希比对结果与恶意哈希库 |

**关键特性**：
- 每次执行**重新生成全部存档**（基于当前 DATA），不是增量追加——保证存档始终与看板一致
- 存档为纯 MD 格式，可 commit 到 git / 邮件分发 / 导入知识库
- 内部链接引用漏洞文档/原文 URL，保持可追溯

### 步骤 9：更新 README 索引

更新 `README_索引.md` 中的漏洞清单与公众号情报文档条目。

### 步骤 10：更新自动化（可选）

若用户希望设置每日自动更新，设置 automation：
```json
{
  "name": "每日漏洞与威胁情报更新",
  "scheduleType": "recurring",
  "rrule": "FREQ=DAILY;BYHOUR=10;BYMINUTE=0",
  "cwds": ["/Users/duke/WorkBuddy/2026-07-13-10-47-22"],
  "prompt": "调用 vul-ti skill 执行每日漏洞与威胁情报增量更新。注意：先读取状态文件 .vul_ti_state.json，仅收集尚未收录的新情报，合并到现有数据中，不覆盖已有内容。"
}
```

## 目录结构约定

```
漏洞情报_2026W28/                  # 按周次滚动
├── .vul_ti_state.json             # ← 状态文件（自动维护）
├── .exploit_cache/                # ← PoC/EXP 索引缓存（fetch_exploits.py 维护，TTL 24h）
├── data.json                      # ← 【数据唯一真源】{"DATA":{...},"SNAPSHOTS":[...]}，所有增量只改这里
│                                  #    vuln.exploits[]=可选 PoC/EXP 关联；DATA.exploitStats=抓取统计
├── 漏洞威胁情报看板.html           # ← HTML 看板（由模板+data.json 重建，勿手改其内部 DATA）
├── 漏洞威胁情报看板.html.bak_*     # ← 历史备份（如 .bak_0817），供回滚
├── data.json.bak_fetch_*          # ← fetch_exploits --backup 写盘前备份
├── data.json.bak_enrich_*         # ← enrich_intel --backup 写盘前备份
├── 漏洞文档_存档索引.md           # ← 漏洞存档
├── 威胁情报_存档索引.md           # ← 威胁情报存档
├── 恶意IP_存档.md                  # ← 恶意 IP 存档
├── 钓鱼社工攻击_存档.md            # ← 钓鱼社工存档
├── README_索引.md
├── 威胁情报汇总_2026W28.md
├── 威胁情报-*.md                  # 分类情报
├── 微信情报_clean.json
├── 微信原始抓取/                   # 搜狗原始结果
│   └── wx_*.json
├── 微信情报文档/                   # 生成的 MD
├── 漏洞文档/                      # 漏洞完整 MD
│   ├── CVE-2026-xxx_简述.md
│   └── ...
├── build_wechat_clean.py
├── gen_wechat_md.py
├── update_html_wechat.py           # ← 每日刷新微信情报（改 data.json + 重建），自动同步快照
└── gen_snapshot.py                 # ← 历史快照生成器（更新 data.json 的 SNAPSHOTS + 自动重建 HTML）
```

> **Skill 内置脚本**（`~/.workbuddy/skills/vul-ti/scripts/`，供 `build`/`snapshot` 调用，不在工作目录内）：
> - `vul_ti_template.html` — 看板模板（含 `__DATA_PLACEHOLDER__` / `__SNAPSHOTS_PLACEHOLDER__` 占位符；线性科技风 light 主题；多字段排序 + PoC/EXP 关联展示 + 产品TOP10图 + 情报来源页签）
> - `build_dashboard.py` — 模板 + 数据注入构建器（data.json → HTML）
> - `gen_snapshot.py` / `track_state.py` / `gen_archives.py` — 快照 / 状态 / 存档
> - `fetch_exploits.py` — PoC/EXP 批量抓取与 CVE 关联（可选字段 `exploits[]`）
> - `enrich_intel.py` — 产品TOP10 / 来源记录 / 日期索引（可选字段 `productTop10` `vendorTop10` `sourceRecords` `itemMeta` `intelStats`）

## 注意事项

1. **状态文件是核心**：每次执行务必读取、更新 `.vul_ti_state.json`，否则下次会重复收集。
2. **增量 vs 全量**：`initial_run == true` 时全量；之后只做增量。若用户要求"重新采集全部"，将 `initial_run` 设回 `true` 并清空 `collected_*` 字段。
3. **搜狗微信限制**：搜狗按相关性排序，厂商 SRC 类关键词可能返回较旧内容。白名单时间下限：厂商/云厂商 SRC 放宽至 2024-01-01；安全媒体/情报机构严格保持当月。
4. **过滤规则**（build_wechat_clean.py 已内置）：仅保留命中白名单关键词（漏洞/威胁/攻击/泄露等）的内容；剔除招聘/融资/营销等非情报内容。
5. **Python 版本**：始终使用 `/Users/duke/.workbuddy/binaries/python/versions/3.13.12/bin/python3`
6. **Node 版本**：始终使用 `/Users/duke/.workbuddy/binaries/node/versions/22.22.2/bin/node`，脚本 require 依赖通过 `SKILL_DIR/package.json`（type: commonjs）管理
7. **WeChat 抓取需联网**：若沙箱拦截网络，Bash 调用加 `dangerouslyDisableSandbox`
8. **PoC/EXP 关联为非破坏性增量**：`fetch_exploits.py` 只写 `vuln.exploits[]` 与 `DATA.exploitStats`，
   不会影响 CVE 去重、severity 求和、快照或 4 份存档；建议写盘前加 `--backup`。数据源为公开批量索引，
   单源失败会跳过并在 stdout 给出 WARN，不影响其余源合并。
9. **情报增强为非破坏性增量**：`enrich_intel.py` 只写 5 个可选字段，不影响 CVE 去重与存档结构；
   产品清洗会剔除噪声 prod，Top10 是「清洗后口径」，不可与原始 prod 计数直接对照。
   `itemMeta` 中「快照见载日」是时间上界，汇报时不得表述为披露日；无日期条目在日期检索中默认排除。
10. **em-dash 规范**：浏览器渲染等文本中禁止 em-dash（—），用空格替代。
11. **看板校验方式**：**不要**用 `node --check 漏洞威胁情报看板.html`（扩展名非 .js，必报 `ERR_UNKNOWN_FILE_EXTENSION`，属误报而非数据错误）。改用 `node -e` 读文件、按括号平衡截取 `const DATA = {...}` 与 `const SNAPSHOTS = [...]` 后 `eval` 解析，断言以下不变量后方可交付：
   - `vulns.length` == 状态文件 `latest_vuln_count`
   - `Object.values(severity)` 求和 == `vulns.length`（severity 自洽）
   - 重复 CVE 数 `dupIds` == 0
   - `updateTime` 与 `trend.labels` 末位为当日
   - `SNAPSHOTS.length` <= keep 且含当日日期
12. **CVSS 评分须逐条核实**：CISA KEV 条目仅标注「在野利用」，**不提供 CVSS**。切勿因入 KEV 就默认判为「严重」——应查 CNA/NVD 实际评分（例：CVE-2026-18577 入 KEV 但 CNA 评分为 8.2 High，应记「高危」+ `kev: true`）。
13. **官方信源优先（v1.3.0）**：先把机器可拉取的官方目录跑完，再用 web_search 补漏，避免全库靠搜索导致漏采。
    ```
    python3 official_feeds.py kev --data data.json
    python3 official_feeds.py nvd --data data.json --since <last_run 次日> --until <today>
    python3 official_feeds.py vulnrichment --data data.json --limit 40
    ```
    - `kev` 拉 CISA KEV 目录（约 1790 条），合入 `DATA.kev` 并给命中漏洞打 `kev=true`。
    - `nvd` 按披露日窗口翻页（`resultsPerPage=2000`），新 CVE 落成 `vulns` 记录：`src="NVD"`、`published/cwe/desc/refs` 齐全，`type` 由 CWE 映射，产品从 cpeMatch 提取。
    - `vulnrichment` 补 `cwe` 与 `ssvc`，`Exploitation` 为 active/poc 时置 `exploited=true`。
    - 三者均幂等、写盘前自动备份；单源失败只记 ⚪ 不阻断。
    - **限流事实**：NVD 无 key 约 5 请求/30 秒；GitHub api 未认证 60 请求/小时（`raw.githubusercontent.com` 在本机连接被重置，只能走 api）。故 `vulnrichment` 只适合每日增量，不能全库回填。
14. **披露日以 `published` 为唯一口径**：历史迁移数据的 `md` 是 MD 原文相对路径（`gen_archives.py` 用它做链接），不可改写成日期；缺 `published` 的用 `nvd_backfill.py` 批量补齐（按年份窗口翻页，几十次请求完成，比逐条快一个数量级）。

## 版本记录

| 版本 | 日期 | 变更摘要 |
|------|------|----------|
| v1.0.0 | 2026-07-14 | 基线版本：状态文件驱动的增量采集管线、HTML 看板、快照与 4 份存档索引（旧备份 `vul-ti_20260714.zip`，当时未声明版本号，此处追溯为 v1.0.0）。 |
| v1.1.0 | 2026-11-20 | 新增 `fetch_exploits.py`（PoC/EXP 批量抓取与 CVE 关联）；全页签多字段排序；看板改为线性科技风 light 主题；存档增加脚本列。 |
| v1.2.0 | 2026-11-20 | 新增 `enrich_intel.py`（产品 Top10 清洗聚合、478 条来源记录、3720 条日期索引）；看板概览增加产品 Top10 图表；新增「情报来源」页签（日期区间检索、来源下钻、星标备注、CSV 导出）；存档增加产品 Top10 章节。 |
| v1.3.0 | 2026-11-21 | 新增 `official_feeds.py`（CISA KEV / NVD 2.0 窗口翻页 / CISA Vulnrichment 三路官方信源，幂等）+ `nvd_backfill.py`（批量回填披露日/CVSS/CWE，55 页 13 分钟补齐 2897 条）+ `migrate_w28.py`（W28 历史基线迁移，3256 条）。披露日统一以 `published` 为准，`md` 保留 MD 原文路径。 |
