# 数据源 Manifest 规范（SecKanban）

每个数据源由 `sources/<id>.json` 描述。Host 端加载全部 manifest，校验通过后才渲染页签、注册定时任务、发起刷新会话。

校验逻辑见 `index.js` 的 `validateManifest()`（index.js:496-519）；生效配置合并见 `effectiveRefresh()`（index.js:184-191）。

## 1. 顶层字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | string | ✅ | 小写 `[a-z0-9-]`，2-31 字符，全局唯一；文件名去掉 `.json` 后须与之一致 |
| `label` | `{zh?, en?}` | ✅ | 页签显示名，至少有一种语言 |
| `description` | `{zh?, en?}` | — | 源说明，导入草稿里会展示 |
| `order` | number | — | 页签排序，小的在前；缺省 99 |
| `enabled` | boolean | — | 缺省 `true`；`false` 时页签隐藏、每日任务退订，但 manifest 与数据保留 |
| `skill` | `{name, version}` | — | 产出该数据的 skill 标识，便于溯源 |
| `renderer` | `"builtin:generic"` \| `"builtin:vul-ti"` | — | 缺省 `builtin:generic`；`builtin:vul-ti` 走漏洞情报专属九页签渲染器（创建后不可改，需用导入管线新建） |
| `data` | object | ✅（`builtin:vul-ti` 除外） | 数据文件定位，见 §2 |
| `refresh` | object | — | 刷新与定时配置，见 §3 |
| `views` | array | ✅ | 至少 1 个视图，见 §4 |

## 2. `data` — 数据文件定位

| 字段 | 类型 | 说明 |
|---|---|---|
| `file` | string | 数据文件的绝对路径（`path.resolve` 后读取） |
| `arrayPointer` | string | 主记录数组的点分路径，如 `DATA.vulns`、`items` |
| `objectPointer` | string | 可选：整体对象指针（如 `DATA`），供渲染器取原始结构 |
| `snapshotsPointer` | string | 可选：历史快照数组指针（如 `SNAPSHOTS`） |
| `updatedField` | string | 可选：更新时间字段（如 `DATA.updateTime`）；缺省用文件 mtime |
| `rawMeta` | string | 可选：原始元数据对象指针（如 `meta`），透传给前端 |

指针语法：`a.b.c` 逐层取值，数组用下标（`DATA.vulns` 即 `raw.DATA.vulns`）。任一层缺失 → 该源报 `manifest missing id/data.file` 之类的结构错误，不渲染。

## 3. `refresh` — 刷新与定时

| 字段 | 类型 | 说明 |
|---|---|---|
| `workdir` | string | 刷新会话的工作目录；缺省取 `data.file` 所在目录 |
| `manual` | boolean | 是否允许手动刷新（缺省 true） |
| `promptFile` | string | 刷新手册（Markdown）路径，相对**插件包目录**或绝对路径 |
| `prompt` | string | `promptFile` 的内联替代 |
| `auto.enabled` | boolean | 是否参与每日定时对账 |
| `auto.time` | `"HH:MM"` | 日更时间点（配合 `auto.timeZone`） |
| `auto.everyHours` | number | 高频刷新间隔（小时），与 `auto.time` 二选一 |
| `auto.timeZone` | string | IANA 时区名，如 `Asia/Shanghai` |

- 刷新手册里可用的占位符：`{{sourceId}}`、`{{label}}`、`{{today}}`、`{{pkgDir}}`、`{{workdir}}`、`{{dataFile}}`（在 `resolveRefreshPrompt()` 中替换，index.js:256-283）。
- `promptFile` 与 `prompt` 都没有内容 → 刷新报错 `manifest has no refresh prompt/promptFile`。
- **用户设置覆盖 manifest**：`effectiveRefresh()` 把 `.seckanban/settings.json` 里该源的 `{enabled, auto}` 叠加在 manifest 之上，所以 UI 上改过的开关与时间优先于文件里的值。

## 4. `views[]` — 视图

公共字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `type` | `"kpi"` \| `"table"` \| `"bar"` \| `"histogram"` \| `"trend"` | 视图类型，其它值校验失败 |
| `id` | string | 视图内唯一 |
| `title` | `{zh?, en?}` | 视图标题 |
| `hint` | `{zh?, en?}` | 可选副标题 |
| `row` | string | 可选，布局行标记（如 `head`） |

### 4.1 `kpi` 视图

`cards[]` 每张卡片：

| 字段 | 说明 |
|---|---|
| `label` | `{zh?, en?}` 卡片标题 |
| `agg` | `count` / `countWhere` / `countToday` / `countStarts` / `countContains` / `countSoon` / `sum` / `sumWhere` |
| `field` | 参与统计的字段（`count` 除外） |
| `in` | `countWhere` 的取值白名单（字符串数组） |
| `where` | `sumWhere` 的条件对象 |
| `prefix` | `countStarts` 的前缀 |
| `contains` | `countContains` 的子串 |
| `days` | `countSoon` 的天数窗口 |
| `highlight` | 高亮样式标记（如 `brand`） |

### 4.2 `table` 视图

| 字段 | 说明 |
|---|---|
| `columns[]` | 列定义，见下表 |
| `searchFields[]` | 搜索命中的字段（缺省用全部列字段） |
| `defaultSort` | `{field, dir}`，`dir` 取 `asc`/`desc` |
| `tieField` | 同值时的次级排序字段 |
| `pageSize` | 每页行数（缺省 30） |

列定义：`field`、`label`（`{zh?, en?}`）、`type`、`width`（百分比字符串）、`align`、`optional`。
列 `type` 取值：`text` / `sev` / `money` / `date` / `kev` / `exploits` / `status` / `verify` / `lifecycle` / `advice` / `url`。

### 4.3 `bar` 视图

`field`（必填，统计的字段；数组字段可配 `split` 指定分隔符）、`top`（取前 N，默认 10）、`labelWidth`（左侧标签列宽）。

### 4.4 `histogram` 视图

`field`（必填，数值字段）+ `bins[]`：`{min?, max?, label}`，左闭右开（`min <= v < max`）。

### 4.5 `trend` 视图

`dateField`（必填日期字段；缺省取表格里第一个 `date` 列）、`days`（窗口天数，默认 90）、`filter`（`{field, equals}` 或 `{field, contains}`，先过滤再统计）。

## 5. 校验规则（与 Host 一致）

- `id` 必须是合法小写 id；`label` 至少一种语言；`views[]` 非空；视图 `id` 不重复。
- `renderer != "builtin:vul-ti"` 时，`data.file` 与 `data.arrayPointer` 必填。
- `table` 视图必须有 `columns[]`；`bar`/`histogram`/`trend` 必须给出 `field` 或 `dateField`。
- 校验在导入草稿落盘前执行（`validateManifest()`），UI 不会保存一个渲染不出来的 manifest。

## 6. 最小可用示例

```json
{
  "id": "my-source",
  "enabled": true,
  "order": 40,
  "label": { "zh": "我的源", "en": "My Source" },
  "description": { "zh": "示例源", "en": "Example source" },
  "skill": { "name": "my-skill", "version": "1.0.0" },
  "renderer": "builtin:generic",
  "data": {
    "file": "/absolute/path/to/data.json",
    "arrayPointer": "items",
    "updatedField": "meta.updated",
    "rawMeta": "meta"
  },
  "refresh": {
    "workdir": "/absolute/path/to/workdir",
    "manual": true,
    "promptFile": "sources/prompts/my-source.md",
    "auto": { "enabled": true, "time": "10:00", "timeZone": "Asia/Shanghai" }
  },
  "views": [
    {
      "type": "kpi",
      "id": "kpi-overview",
      "title": { "zh": "总览", "en": "Overview" },
      "cards": [
        { "label": { "zh": "条目数", "en": "Items" }, "agg": "count" },
        { "label": { "zh": "今日新增", "en": "Today" }, "agg": "countToday", "field": "date" }
      ]
    },
    {
      "type": "table",
      "id": "table-main",
      "title": { "zh": "明细", "en": "Details" },
      "columns": [
        { "field": "title", "label": { "zh": "标题", "en": "Title" }, "type": "text", "width": "60%" },
        { "field": "date", "label": { "zh": "日期", "en": "Date" }, "type": "date", "width": "20%" },
        { "field": "level", "label": { "zh": "级别", "en": "Severity" }, "type": "sev", "width": "20%" }
      ],
      "searchFields": ["title"],
      "defaultSort": { "field": "date", "dir": "desc" },
      "pageSize": 25
    }
  ]
}
```

新增 manifest 后，把对应刷新手册放到 `sources/prompts/<id>.md`（可用的占位符见 §3），刷新一次即可看到数据。
