# SecKanban 数据源导入 Cookbook

本文件是 source manifest 的**唯一权威说明**。导入分析器（agent 会话）与人工编辑草稿都以此为准。
框架代码不需要改动来新增数据源：写一份 manifest 放进 `<包根>/sources/`（或经 UI 导入流生成草稿后启用）。

## manifest 结构（JSON）

```jsonc
{
  "id": "bid-news",                    // [a-z0-9-]，2-31 字符，必须等于文件名
  "enabled": true,                      // false 则完全跳过
  "order": 10,                          // Tab 顺序，小在前
  "label": { "zh": "标讯情报", "en": "Bid News" },
  "description": { "zh": "…", "en": "…" },
  "skill": { "name": "bid-news-collection", "version": "1.9.1" },
  "renderer": "builtin:generic",        // 或 "builtin:vul-ti"（随包专属适配器，勿用于新源）
  "data": {
    "file": "/abs/path/data.json",      // 唯一真源文件（Host 直读，mtime+size 缓存）
    "arrayPointer": "bids",             // 记录数组的点路径（如 "items" 或 "meta.records"）
    "updatedField": "meta.updated",     // 展示用更新时间字段（缺省回退文件 mtime）
    "rawMeta": "meta",                  // 可选：把该子对象透传给前端（仅放小对象）
    "objectPointer": "DATA",            // 可选：透传记录数组所在的容器对象 → payload.object（专属适配器用）
    "snapshotsPointer": "SNAPSHOTS"     // 可选：透传快照数组 → payload.snapshots（专属适配器用）
  },
  "refresh": {
    "workdir": "/abs/dir",              // 刷新会话的工作目录（通常=data.file 所在目录）
    "manual": true,                     // 是否允许手动刷新按钮
    "promptFile": "sources/prompts/<id>.md",  // 刷新手册（相对包根或绝对路径）
    "auto": { "enabled": true, "time": "10:00", "timeZone": "Asia/Shanghai" }
  },
  "views": [ /* 见下，至少 1 个 */ ]
}
```

**口径纪律**：manifest 必须按数据文件的**真实样本**写字段名与取值判定，不允许照抄 skill 文档里的理想枚举。写草稿前先用脚本读 3-5 条真实记录。

## 视图 DSL（views[]，type ∈ kpi|table|bar|histogram|trend）

通用字段：`id`（源内唯一）、`title:{zh,en}`、可选 `where:{field, in:[..]|equals:v}`（对 records 预过滤）。

### kpi 卡片组
```jsonc
{ "type":"kpi","id":"kpi-overview","title":{...},"cards":[
  { "label":{...}, "agg":"count" },                                        // 总数（预过滤生效）
  { "label":{...}, "agg":"countWhere","field":"lifecycle","in":["active"] },
  { "label":{...}, "agg":"countStarts","field":"verified","prefix":"✅" },
  { "label":{...}, "agg":"countSoon","field":"deadline","days":3,"where":{"field":"lifecycle","in":["active"]} },
  { "label":{...}, "agg":"sum","field":"amount" },                          // 数值求和（不可解析值忽略）
  { "label":{...}, "agg":"max"|"min","field":"x" },
  { "highlight":"warn|error|success|brand" }                                // 可选着色
]}
```

### table 明细表
```jsonc
{ "type":"table","id":"table-pool","title":{...},
  "columns":[ { "field":"project","label":{...},"type":"text|date|money|badge|status|lifecycle|verify|url","width":"26%","align":"right","optional":true } ],
  "searchFields":["project","bidder"], "defaultSort":{"field":"pub_date","dir":"desc"},
  "tieField":"pub_date", "pageSize":30 }
```
- `optional:true`：该列默认隐藏，用户通过表头工具栏「列 N/M」选择器按需显示（选择持久化在浏览器 localStorage）。
- 列 type：`money` 右对齐千分位；`date` 支持 YYYY-MM-DD 与 YYYYMMDD；`badge` 中性徽标；`status`/`lifecycle`/`verify` 有内置配色规则（未知值→中性，**不要**指望文档枚举）；`url` 渲染「原文」链接。
- 空值排序恒沉底；CSV 导出内建。

### bar 计数条形 / histogram 分箱 / trend 趋势
```jsonc
{ "type":"bar","field":"org_type","top":10, "tieField":"amount" /*可选:平局按数值合计再排*/ }
{ "type":"histogram","field":"amount","bins":[{"label":"<50","min":null,"max":50},{"label":"1000+","min":1000,"max":null}] }
{ "type":"trend","dateField":"pub_date","days":120,"filter":{"field":"_new_run","equals":true} }
```

## 刷新手册（promptFile）规范
- 面向**无人值守 agent 会话**：祈使句步骤清单，含路径、脚本命令、口径硬规则、完成汇报格式。
- 可用占位符（Host 注入）：`{{today}}`（YYYY-MM-DD）、`{{workdir}}`、`{{dataFile}}`、`{{sourceId}}`、`{{label}}`、`{{pkgDir}}`（bundle 绝对路径，随包脚本用 `{{pkgDir}}/sources/pipeline/<id>/`）。
- 禁止交互式提问步骤；采集失败必须走"零增量"分支而不是停下等待。
- 覆盖式更新数据真源；禁止逐日快照文件。

## 自动刷新如何生效
Host 每 10 分钟对账：对每个 `enabled` 且 `refresh.auto.enabled≠false` 的源，确保存在标题为 `SecKanban · <label.zh>` 的每日 schedule（时间取 settings 覆盖 > manifest），prompt=手册全文；源禁用/删除时对应 schedule 会被清理。UI 设置弹层写 `.seckanban/settings.json` 覆盖 auto.time/enabled。

## 草稿流转
导入流把草稿写到 `.seckanban/pending/<id>.json` + `.seckanban/pending/prompt.<id>.md`；人工可在启用前直接编辑这两个文件；「启用」时 Host 校验本 cookbook 结构后搬到 `sources/<id>.json` 并移动手册到 `sources/prompts/<id>.md`。


## 表格交互（自动，无需 manifest 配置）
- 列筛选：自动对唯一值 2–40 个的非链接/非金额/非日期列生成下拉（badge/status/lifecycle/verify/heat/text 皆可；数组列与 url 列不生成）。可用列定义 `"filter": false` 强制关闭某列。
- 日期区间搜索：默认取第一个 `type:"date"` 列；可用视图键 `dateField:"<字段>"` 指定其它日期字段（支持 YYYY-MM-DD 与 YYYYMMDD）。


## 内置源的派生字段（client 侧 enrich，勿在数据文件里重复实现）
- `bid-news`：记录注入 `region`（招标方属地：省/直辖市词典 + 全国性金融机构总部映射；无法判定为「未标注」）。列与 `bar-region` 视图直接引用 `region`。
- `arxiv`：记录注入 `primary_cat_zh`（cs.* 分类码 → 中文领域名）。表列与 `bar-cat` 引用它。
- 词典在 client.js `PROV/BRAND/CATHZ`，扩充只需改这三处；新源如出现同名派生字段，先在 client.js `enrichRecords` 登记。
