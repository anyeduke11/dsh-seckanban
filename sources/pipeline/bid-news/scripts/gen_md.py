#!/usr/bin/env python3
"""
金融行业网络安全标讯 Markdown 报告生成器（通用版）
用法：python3 gen_md.py --date YYYYMMDD --bids bids.json [--output report.md]

读取标讯 JSON 库（与 gen_excel.py 同源），生成 8 段式 Markdown 报告：
  一、采集概况  二、本期重大更新(_major)  三、近期结果公示汇总(✅结果公示)
  四、本期已截止(⚠️已截止)  五、持续跟进项目(🆕新增+🔄持续跟进+🔴政策)
  六、近期重点时间节点(倒计时)  七、市场动态分析  八、采集说明

分类规则（与内存/Excel一致）：
  - ✅结果公示 → 三
  - ⚠️已截止 → 四
  - 🆕新增 / 🔄持续跟进 / 🔴政策 → 五（持续跟进=未结果的活跃标讯）
  - _major=True → 二（本期重大更新）
"""
import json
import re
import argparse
from collections import Counter
from datetime import datetime, date, timedelta
from pathlib import Path

DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")

# ---- v1.8.0 展示窗口配置（config.json → report_display.closed_pending_window_days）----
def _load_display_cfg():
    cfg_path = Path(__file__).resolve().parent.parent / "config.json"
    if cfg_path.exists():
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                return json.load(f).get("report_display", {}) or {}
        except Exception:
            return {}
    return {}


_DISPLAY_CFG = _load_display_cfg()
DEFAULT_WINDOW_DAYS = int(_DISPLAY_CFG.get("closed_pending_window_days", 0) or 0)
# ---- v1.9.0 简报（IMA 同步口径）参数 ----
BRIEF_DAYS = int(_DISPLAY_CFG.get("brief_urgent_days", 7) or 7)
BRIEF_TOP = int(_DISPLAY_CFG.get("brief_ongoing_top", 20) or 20)


def extract_date(s):
    """从字符串中提取第一个 YYYY-MM-DD，返回 date 或 None。"""
    if not s:
        return None
    m = DATE_RE.search(str(s))
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None


def fmt_amount(v):
    """金额格式化：数字→X万；None/未公开→未公开。"""
    if v is None:
        return "未公开"
    if isinstance(v, (int, float)):
        if v == int(v):
            return f"{int(v)}万"
        return f"{v:g}万"
    s = str(v).strip()
    if not s or "未公开" in s or "暂无" in s:
        return "未公开"
    return s


def link_cell(url):
    if url and isinstance(url, str) and url.startswith("http"):
        return f"[链接]({url})"
    return "暂无"


def match_domain(svc):
    """服务类型 → 能力域归组（与看板 match_group 口径保持一致）。"""
    s = svc or ""
    if any(k in s for k in ["等保", "密评", "密改", "密码", "等级保护"]):
        return "等保/密评"
    if any(k in s for k in ["攻防", "重保", "护网", "演练", "实战"]):
        return "攻防演练/重保"
    if any(k in s for k in ["安服", "咨询", "评估", "运营", "驻场", "渗透", "扫描", "检测", "审计"]):
        return "安服/咨询/运营"
    return "安全产品/其他"


def money_band(a):
    """金额（万元）分层标签。"""
    if not isinstance(a, (int, float)):
        return "未公开"
    if a < 100:
        return "<100万"
    if a < 500:
        return "100-500万"
    if a < 1000:
        return "500-1000万"
    return "≥1000万"


def build_trends(ongoing, results, closed, today, window_days=14):
    """
    v1.9.1：市场趋势改为**由活跃池数据实时派生**，取代 v1.8.0 遗留的硬编码文本。

    原实现把 5 条趋势写死在源码里（含「8月上旬密集开标窗口」等具体项目名），
    任何日期执行都会原样输出同一段内容 —— 报告自称「市场动态分析」实为静态快照，
    且会被同步进 IMA，属于误导性输出。现每条趋势均附统计依据，数据不足时明确说明。
    """
    t = []
    n_ongoing = len(ongoing) or 1

    # ① 在招机构分布
    org = Counter(b.get("org_type") or "未分类" for b in ongoing)
    if org:
        top = org.most_common(3)
        detail = "、".join(f"{k} {v} 条" for k, v in top)
        t.append(f"**在招机构分布**：{detail}；最高为「{top[0][0]}」，占在招项目 {top[0][1]/n_ongoing*100:.0f}%。")

    # ② 能力域结构
    grp = Counter(match_domain(b.get("service_type", "")) for b in ongoing)
    if grp:
        gd = "、".join(f"{k} {v} 条（{v/n_ongoing*100:.0f}%）" for k, v in grp.most_common())
        t.append(f"**能力域结构**：{gd}。")

    # ③ 金额分层
    amts = sorted(b.get("amount") for b in ongoing if isinstance(b.get("amount"), (int, float)))
    if amts:
        band = Counter(money_band(a) for a in amts)
        bd = "、".join(f"{k} {v} 条" for k, v in band.most_common())
        t.append(f"**金额分层**（{len(amts)} 条已公开金额）：{bd}；中位约 {amts[len(amts)//2]:.0f} 万元。")
    else:
        t.append("**金额分层**：本期在招项目金额均未公开，暂无法统计。")

    # ④ 密集开标窗口（未来 window_days 天）
    horizon = today + timedelta(days=window_days)
    soon = [b for b in ongoing
            if (extract_date(b.get("deadline")) or date.max) <= horizon
            and (extract_date(b.get("deadline")) or date.max) >= today]
    if soon:
        s_org = Counter(b.get("org_type") or "未分类" for b in soon)
        t.append(f"**密集开标窗口**：未来 {window_days} 天内有 **{len(soon)}** 条截止，"
                 f"以 {'、'.join(f'{k}({v})' for k, v in s_org.most_common(3))} 为主。")
    else:
        t.append(f"**密集开标窗口**：未来 {window_days} 天内无截止项目。")

    # ⑤ 结果公示格局
    if results:
        wins = [b.get("winner") for b in results if b.get("winner")]
        multi = sum(1 for w in wins if re.search(r"[、,，;；]", str(w)))
        t.append(f"**结果公示格局**：累计 {len(results)} 条已出结果，其中 {len(wins)} 条披露中标方；"
                 f"{multi} 条为多家并列（框架入围或分包）。")
    else:
        t.append("**结果公示格局**：本期无结果公示。")

    # ⑥ 结果捕获滞后度（口径健康度指标）
    if closed:
        stale_n = 0
        for b in closed:
            d = extract_date(b.get("deadline"))
            if d and (today - d).days > 45:
                stale_n += 1
        t.append(f"**结果捕获滞后**：已截止待结果 {len(closed)} 条，其中超 45 天未捕获结果公告 "
                 f"**{stale_n}** 条（{stale_n/len(closed)*100:.0f}%）；占比偏高说明来源渠道覆盖或索引存在缺口。")

    if not t:
        t.append("活跃池当前无足够数据支撑趋势分析。")
    return t


def link_with_verify(url, verified):
    if url and isinstance(url, str) and url.startswith("http"):
        return f"[链接]({url}) ｜ 核实：{verified or '⚪待核实'}"
    return "暂无"


def days_between(d, today):
    return (d - today).days


def urgency_label(days):
    if days <= 0:
        return "⚠️⚠️ 今日截止"
    if days <= 3:
        return f"⚠️⚠️ {days}天"
    if days <= 7:
        return f"⚠️ {days}天"
    return f"{days}天"


def build_brief(bids, results, closed, ongoing, majors, today, display, start_disp,
                archived_total, archived_months, verify_rate, total_amount,
                brief_days, brief_top, output):
    """
    v1.9.0 精简简报（IMA 同步口径）。

    与全量报告的区别：只承载「本期增量 + 近期结果 + 紧迫窗口 + 重点跟进 TopN」，
    不逐条罗列全部在库标讯。目标体积 ≤ 25K 字符（全量活跃池报告约 60-70K）。
    """
    # 近 N 日紧迫节点
    horizon = today + timedelta(days=brief_days)
    nodes = []
    for b in bids:
        d = extract_date(b.get("deadline"))
        if d and today <= d <= horizon:
            nodes.append((d, b))
    nodes.sort(key=lambda x: x[0])

    # 重点跟进 TopN：紧迫优先，同紧迫按金额降序
    def rank(b):
        d = extract_date(b.get("deadline"))
        days = (d - today).days if d else 9999
        amt = b.get("amount") if isinstance(b.get("amount"), (int, float)) else 0
        return (days, -amt)
    top = sorted(ongoing, key=rank)[:brief_top]

    out = []
    out.append(f"# 金融行业网络安全标讯简报（{display}）")
    out.append("")
    out.append(f"> 采集周期：**{start_disp} ~ {display}** ｜ 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ 口径：**活跃池**（已归档标讯不再展示）")
    out.append("")

    # ---- 一、本期概况 ----
    out.append("## 一、本期概况")
    out.append("")
    out.append("| 指标 | 数值 | 指标 | 数值 |")
    out.append("|------|------|------|------|")
    out.append(f"| 本期新增/更新 | **{len(majors)}** | 近期结果公示 | {len(results)} |")
    out.append(f"| 在招/征集中 | {len(ongoing)} | 已截止待结果 | {len(closed)} |")
    out.append(f"| 近{brief_days}日紧迫节点 | **{len(nodes)}** | 链接核实率 | {verify_rate} |")
    out.append(f"| 已知金额合计 | 约{total_amount:.0f}万元 | 活跃池总量 | **{len(bids)}** |")
    if archived_total:
        _am = "、".join(f"{m}({n})" for m, n in archived_months)
        out.append(f"| 历史已归档 | {archived_total} | 归档分月 | {_am} |")
    out.append("")
    if archived_total:
        out.append(
            f"> 📦 已归档的 {archived_total} 条标讯（出结果公示且结束月份在本月之前）不再进入本简报；"
            f"完整活跃池（{len(bids)} 条）见 `bids_latest.json`、xlsx「活跃池」sheet 与看板。"
        )
        out.append("")

    # ---- 二、本期新增与更新 ----
    out.append(f"## 二、本期新增与更新（{len(majors)} 条）")
    out.append("")
    if majors:
        out.append("| 序号 | 标记 | 项目 | 招标方 | 机构类型 | 服务类型 | 金额 | 截止/状态 | 链接 |")
        out.append("|------|------|------|------|------|------|:------:|------|------|")
        for i, b in enumerate(majors, 1):
            out.append(
                f"| {i} | {b.get('type_tag','')} | {b.get('project','')} | {b.get('bidder','') or '—'} "
                f"| {b.get('org_type','')} | {b.get('service_type','')} | {fmt_amount(b.get('amount'))} "
                f"| {b.get('deadline','') or b.get('status','') or '—'} | {link_cell(b.get('url'))} |"
            )
    else:
        out.append("本期无新增入库条目。")
    out.append("")

    # ---- 三、近期结果公示 ----
    out.append(f"## 三、近期结果公示（{len(results)} 条）")
    out.append("")
    if results:
        out.append("| 序号 | 项目 | 招标方 | 中标方/候选人 | 金额 | 日期 | 链接 |")
        out.append("|------|------|------|------|:------:|------|------|")
        for i, b in enumerate(results, 1):
            out.append(
                f"| {i} | {b.get('project','')} | {b.get('bidder','') or '—'} "
                f"| {b.get('winner','') or '—'} | {fmt_amount(b.get('amount'))} "
                f"| {b.get('pub_date','') or b.get('deadline','')} | {link_cell(b.get('url'))} |"
            )
    else:
        out.append("本期无结果公示。")
    out.append("")

    # ---- 四、紧迫节点 ----
    out.append(f"## 四、近 {brief_days} 日紧迫节点（{len(nodes)} 条）")
    out.append("")
    if nodes:
        out.append("| 倒计时 | 日期 | 项目 | 机构类型 | 金额 | 链接 |")
        out.append("|------|------|------|------|:------:|------|")
        for d, b in nodes:
            dd = days_between(d, today)
            out.append(
                f"| {urgency_label(dd)} | {d.isoformat()} | {b.get('project','')} "
                f"| {b.get('org_type','')} | {fmt_amount(b.get('amount'))} | {link_cell(b.get('url'))} |"
            )
    else:
        out.append(f"近 {brief_days} 日内无截止节点。")
    out.append("")

    # ---- 五、重点跟进 TopN ----
    out.append(f"## 五、重点跟进 Top{brief_top}（按紧迫度与金额）")
    out.append("")
    if top:
        out.append("| 序号 | 项目 | 招标方 | 机构类型 | 服务类型 | 金额 | 截止日期 | 链接 |")
        out.append("|------|------|------|------|------|:------:|------|------|")
        for i, b in enumerate(top, 1):
            out.append(
                f"| {i} | {b.get('project','')} | {b.get('bidder','') or '—'} | {b.get('org_type','')} "
                f"| {b.get('service_type','')} | {fmt_amount(b.get('amount'))} "
                f"| {b.get('deadline','') or '—'} | {link_cell(b.get('url'))} |"
            )
    else:
        out.append("无在招项目。")
    out.append("")

    # ---- 六、口径说明 ----
    out.append("## 六、口径说明")
    out.append("")
    out.append("- **简报口径**（v1.9.0）：本简报为 IMA 同步专用精简版，只含本期增量、结果公示、紧迫窗口与重点跟进 TopN；完整活跃池明细见本地 `金融行业网络安全标讯数据报告.xlsx`「活跃池」sheet 与 `标讯看板.html`。")
    out.append("- **数据来源**：中国政府采购网、中国招投标公共服务平台、交易所官网、知了标讯、采招网及 40+ 渠道。")
    out.append("- **金额单位**：万元人民币。")
    if archived_total:
        out.append(f"- **归档口径**：出结果公示即结束；结束月份 < 当前月份 → 跨月自动归档。历史已归档 **{archived_total}** 条不在此列。")
    out.append("")

    md = "\n".join(out)
    Path(output).write_text(md, encoding="utf-8")
    print(f"✅ 简报已生成: {output}")
    print(f"   字符数: {len(md):,} | 本期新增 {len(majors)} | 结果 {len(results)} | 紧迫 {len(nodes)} | Top{brief_top} {len(top)} | 活跃池 {len(bids)}")


def main():
    ap = argparse.ArgumentParser(description="金融行业网络安全标讯 Markdown 报告生成")
    ap.add_argument("--date", required=True, help="目标日期 YYYYMMDD")
    ap.add_argument("--bids", required=True, help="标讯数据 JSON（v1.8.0 起应为归档后的活跃池 bids_latest.json）")
    ap.add_argument("--output", default=None, help="输出 MD 路径")
    ap.add_argument("--archive-dir", default=None,
                    help="归档目录（用于统计已归档总量；默认取同目录 archive/）")
    ap.add_argument("--window-days", type=int, default=DEFAULT_WINDOW_DAYS,
                    help=f"「已截止待结果」明细展示窗口天数（0=全部展示；默认取 config.json: {DEFAULT_WINDOW_DAYS}）")
    ap.add_argument("--brief", action="store_true",
                    help="生成精简简报（v1.9.0，IMA 同步口径）：仅本期增量+结果公示+紧迫窗口+重点跟进 TopN")
    ap.add_argument("--brief-days", type=int, default=BRIEF_DAYS,
                    help=f"简报「紧迫节点」窗口天数（默认取 config.json: {BRIEF_DAYS}）")
    ap.add_argument("--brief-top", type=int, default=BRIEF_TOP,
                    help=f"简报「重点跟进」TopN（默认取 config.json: {BRIEF_TOP}）")
    args = ap.parse_args()

    window_days = args.window_days

    data = json.load(open(args.bids, encoding="utf-8"))
    bids = data["bids"] if isinstance(data, dict) else data
    meta = data.get("meta", {}) if isinstance(data, dict) else {}

    # ---- 归档统计（v1.8.0）：归档标讯不再进入本报告任何表格 ----
    archive_dir = Path(args.archive_dir) if args.archive_dir else Path(args.bids).resolve().parent / "archive"
    archived_total = 0
    archived_months = []
    if archive_dir.exists():
        for p in sorted(archive_dir.glob("bids_archive_*.json")):
            try:
                _d = json.load(open(p, encoding="utf-8"))
                _n = len(_d.get("bids", []) if isinstance(_d, dict) else _d)
            except Exception:
                continue
            if _n:
                archived_months.append((p.stem.replace("bids_archive_", ""), _n))
                archived_total += _n

    today = datetime.strptime(args.date, "%Y%m%d").date()
    start = today - timedelta(days=5)
    display = today.strftime("%Y-%m-%d")
    start_disp = start.strftime("%Y-%m-%d")

    # ---- 分类（按子串匹配，兼容 "✅ 结果" / "⚠️ 已截止" 等带空格写法） ----
    def _cat(b):
        t = b.get("type_tag", "") or ""
        if "已截止" in t:
            return "closed"
        if "结果" in t:
            return "result"
        return "ongoing"
    results = [b for b in bids if _cat(b) == "result"]
    closed = [b for b in bids if _cat(b) == "closed"]
    ongoing = [b for b in bids if _cat(b) == "ongoing"]
    # v1.9.0 修复：「本期重大更新」= 本执行周期(_run_date == 目标日期)的全部记录，
    # _major 仅作排序优先级（True 置顶）。原实现要求 _major=True，上游若漏打该标记
    # 会导致本节恒为 0 条 —— 报告失去增量视角、退化为纯存量台账。
    majors = [b for b in bids if b.get("_run_date") == args.date]
    if not majors:
        # v1.9.1 修复：不再回退到「全部历史 _new_run 项」—— 那会把数月累积一次性列出，
        # 造成报告膨胀、观感等同「全量版」。改为回退到活跃池中**最近一个执行周期**，
        # 并显式告警，便于定位上游漏打 _run_date 的问题。
        _runs = [b.get("_run_date") for b in bids if b.get("_run_date")]
        if _runs:
            _latest = max(_runs)
            majors = [b for b in bids if b.get("_run_date") == _latest]
            print(f"⚠️  活跃池中无 _run_date={args.date} 的记录，已回退至最近执行周期 {_latest}"
                  f"（{len(majors)} 条）。请检查 merge_daily.py 是否被绕过。")
        else:
            print("⚠️  活跃池中不存在任何 _run_date 标记 —— 增量合并疑似未执行，"
                  "「本期重大更新」将为空。请用 merge_daily.py 重新并入当日增量。")
    majors = sorted(majors, key=lambda b: (not bool(b.get("_major")), str(b.get("project", ""))))

    # ---- 统计 ----
    total = len(bids)
    verified = sum(1 for b in bids if "已核实" in (b.get("verified") or ""))
    verify_rate = f"{verified/total*100:.1f}%" if total else "0%"
    total_amount = 0.0
    for b in bids:
        a = b.get("amount")
        if isinstance(a, (int, float)):
            total_amount += a
    new_count = len(majors)
    ongoing_count = len(ongoing)
    closed_count = len(closed)
    result_count = len(results)

    # ---- v1.9.0 精简简报分支（IMA 同步口径）----
    if args.brief:
        brief_output = args.output or f"金融行业网络安全标讯简报_{args.date}.md"
        build_brief(bids=bids, results=results, closed=closed, ongoing=ongoing, majors=majors,
                    today=today, display=display, start_disp=start_disp,
                    archived_total=archived_total, archived_months=archived_months,
                    verify_rate=verify_rate, total_amount=total_amount,
                    brief_days=args.brief_days, brief_top=args.brief_top, output=brief_output)
        return

    out = []
    out.append(f"# 金融行业网络安全标讯收集报告（{display}）")
    out.append("")
    out.append(f"> 采集周期：**{start_disp} ~ {display}**（当日+前5天，共6天）  |  生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    out.append("")

    # ---- 一、采集概况 ----
    out.append("## 一、采集概况")
    out.append("")
    out.append("| 指标 | 数值 | 指标 | 数值 |")
    out.append("|------|------|------|------|")
    out.append(f"| 总采集条数 | **{total}** | 本期重大更新 | **{new_count}** |")
    out.append(f"| 持续跟进项目 | {ongoing_count} | 本期已截止（结果待公布） | {closed_count} |")
    out.append(f"| 近期结果公示汇总 | {result_count} | 链接核实率 | **{verify_rate}** |")
    out.append(f"| 已知金额合计 | 约{total_amount:.0f}万元 | — | — |")
    if archived_total:
        _am = "、".join(f"{m}({n})" for m, n in archived_months)
        out.append(f"| 已归档（本月前结束） | {archived_total} | 归档分月 | {_am} |")
    out.append("")
    if archived_total:
        out.append(
            f"> 📦 **归档说明**：{archived_total} 条已出结果公示且结束月份在本月之前的标讯已按月份归档，"
            f"**不再在本报告（及 IMA 同步）中展示**。归档明细见 `archive/bids_archive_YYYY-MM.json`，"
            f"或在「金融行业网络安全标讯数据报告.xlsx」对应月份 sheet 中查看。"
        )
        out.append("")
    if majors:
        summary = "；".join(
            f"🆕{b.get('project','')}（{fmt_amount(b.get('amount'))}）" for b in majors
        )
        out.append(f"**本期重大更新（{new_count}条核心）**：{summary}。")
        out.append("")

    # ---- 二、本期重大更新 ----
    out.append("## 二、本期重大更新")
    out.append("")
    out.append(f"共 **{new_count}** 条本执行周期内新发现的招标 / 征集（含新增招标 🆕），逐条如下：")
    out.append("")
    for i, b in enumerate(majors, 1):
        out.append(f"### {i}. {b.get('type_tag','🆕新增')} {b.get('project','')}")
        out.append("")
        out.append("| 字段 | 内容 |")
        out.append("|------|------|")
        pub = b.get("pub_date") or ""
        dl = b.get("deadline") or ""
        tline = f"发布 {pub} ｜ {dl}" if pub else (dl or "—")
        out.append(f"| 内容总结 | {b.get('summary','')} |")
        out.append(f"| 服务类型 | {b.get('service_type','')} |")
        out.append(f"| 招标方 | {b.get('bidder','') or '—'} |")
        out.append(f"| 机构类型 | {b.get('org_type','')} |")
        out.append(f"| 招投标时间 | {tline} |")
        out.append(f"| 金额 | {fmt_amount(b.get('amount'))} |")
        out.append(f"| 采购方式 | {b.get('procurement','')} |")
        out.append(f"| 状态 | {b.get('status','')} |")
        out.append(f"| 中标方/候选人 | {b.get('winner','') or '—'} |")
        out.append(f"| 原文链接 | {link_with_verify(b.get('url'), b.get('verified'))} |")
        out.append(f"| 备注 | {b.get('notes','')} |")
        out.append("")

    # ---- 三、近期结果公示汇总 ----
    out.append("## 三、近期结果公示汇总")
    out.append("")
    out.append(f"截至本期，累计 **{result_count}** 条已出结果（中标/候选人公示/成交），统一汇总如下：")
    out.append("")
    out.append("| 序号 | 项目 | 招标方 | 机构类型 | 中标方/候选人 | 金额 | 日期 | 原文链接 |")
    out.append("|------|------|------|----------|------|------|------|------|")
    for i, b in enumerate(results, 1):
        out.append(
            f"| {i} | {b.get('project','')} | {b.get('bidder','') or '—'} | {b.get('org_type','')} "
            f"| {b.get('winner','') or '—'} | {fmt_amount(b.get('amount'))} | {b.get('pub_date','') or b.get('deadline','')} "
            f"| {link_cell(b.get('url'))} |"
        )
    out.append("")

    # ---- 四、本期已截止 ----
    # v1.8.0 展示窗口：截止超 window 天仍无结果的项折叠为计数行（数据不删除，仍在 xlsx/json 中）
    closed_in, closed_out = closed, []
    if window_days > 0:
        closed_in, closed_out = [], []
        for b in closed:
            d = extract_date(b.get("deadline"))
            if d and (today - d).days > window_days:
                closed_out.append(b)
            else:
                closed_in.append(b)
        closed_in.sort(key=lambda b: extract_date(b.get("deadline")) or date.min, reverse=True)

    out.append("## 四、本期已截止（截止但结果尚未公布）")
    out.append("")
    if window_days > 0 and closed_out:
        out.append(
            f"共 **{closed_count}** 条已到截止日但结果待公布（含流标）。"
            f"其中 **{len(closed_in)}** 条为近 {window_days} 天内截止（明细如下），"
            f"另有 **{len(closed_out)}** 条已超 {window_days} 天未出结果（不计入本报告明细）。"
        )
    else:
        out.append(f"共 **{closed_count}** 条已到截止日但结果待公布（含流标），持续跟踪：")
    out.append("")
    out.append("| 序号 | 项目 | 招标方 | 机构类型 | 金额 | 截止日期 | 状态 | 原文链接 |")
    out.append("|------|------|------|----------|:------:|------|------|------|")
    for i, b in enumerate(closed_in, 1):
        out.append(
            f"| {i} | {b.get('project','')} | {b.get('bidder','') or '—'} | {b.get('org_type','')} "
            f"| {fmt_amount(b.get('amount'))} | {b.get('deadline','')} | {b.get('status','')} "
            f"| {link_cell(b.get('url'))} |"
        )
    out.append("")
    if closed_out:
        old_months = {}
        for b in closed_out:
            d = extract_date(b.get("deadline"))
            k = d.strftime("%Y-%m") if d else "日期异常"
            old_months[k] = old_months.get(k, 0) + 1
        detail = "、".join(f"{m} {n} 条" for m, n in sorted(old_months.items()))
        out.append(
            f"> ⏳ **长期未出结果 {len(closed_out)} 条**（按截止月份：{detail}）。"
            f"这些项目公告期已过、超 {window_days} 天未捕获结果公告，已从本报告明细中折叠（**数据未删除**）。"
            f"完整清单见 xlsx「活跃池」sheet 与 `bids_latest.json`；如需彻底止损，可在 config.json 设置 "
            f"`archive.closed_pending_ttl_days` 将其兜底归档。"
        )
        out.append("")

    # ---- 五、持续跟进项目 ----
    out.append("## 五、持续跟进项目（招标中/征集中）")
    out.append("")
    out.append(f"共 **{ongoing_count}** 条仍在招标或征集中（未截止），按截止日期排序：")
    out.append("")
    out.append("| 序号 | 项目 | 招标方 | 机构类型 | 服务类型 | 金额 | 截止日期 | 采购方式 | 原文链接 |")
    out.append("|------|------|------|----------|----------|:------:|------|------|------|")
    # sort: dated first ascending, undated last
    def sort_key(b):
        d = extract_date(b.get("deadline")) or extract_date(b.get("pub_date"))
        return (0, d) if d else (1, date.max)
    ongoing_sorted = sorted(ongoing, key=sort_key)
    for i, b in enumerate(ongoing_sorted, 1):
        out.append(
            f"| {i} | {b.get('project','')} | {b.get('bidder','') or '—'} | {b.get('org_type','')} "
            f"| {b.get('service_type','')} | {fmt_amount(b.get('amount'))} | {b.get('deadline','') or '—'} "
            f"| {b.get('procurement','')} | {link_cell(b.get('url'))} |"
        )
    out.append("")

    # ---- 六、近期重点时间节点 ----
    out.append("## 六、近期重点时间节点")
    out.append("")
    out.append("按截止/开标日期倒计时的关键节点（⚠️⚠️ = 极度紧迫，⚠️ = 紧迫）：")
    out.append("")
    out.append("| 倒计时 | 日期 | 项目 | 机构类型 | 原文链接 |")
    out.append("|------|------|------|------|------|")
    nodes = []
    for b in bids:
        d = extract_date(b.get("deadline"))
        if d and d >= today:
            nodes.append((d, b))
    nodes.sort(key=lambda x: x[0])
    for d, b in nodes:
        dd = days_between(d, today)
        out.append(
            f"| {urgency_label(dd)} | {d.isoformat()} | {b.get('project','')} | {b.get('org_type','')} "
            f"| {link_cell(b.get('url'))} |"
        )
    out.append("")

    # ---- 七、市场动态分析（v1.9.1：趋势改为数据驱动）----
    out.append("## 七、市场动态分析")
    out.append("")
    out.append("### 本期要点")
    out.append("")
    if majors:
        for i, b in enumerate(majors, 1):
            note = b.get("notes", "")
            out.append(
                f"{i}. **{b.get('project','')}**：{b.get('summary','')}"
                + (f" {note}" if note else "")
            )
    else:
        out.append(f"本执行周期（{display}）未捕获新增入库条目，本期要点从略。"
                   f"如疑为漏采，请检查采集链路与 `merge_daily.py` 执行情况。")
    out.append("")
    out.append("### 市场趋势（基于活跃池统计）")
    out.append("")
    for t in build_trends(ongoing, results, closed, today, window_days=14):
        out.append(f"- {t}")
    out.append("")
    out.append(f"> 重点时间节点明细见「六、近期重点时间节点」（更新至 {display}）。")
    out.append("")

    # ---- 八、采集说明 ----
    out.append("## 八、采集说明")
    out.append("")
    out.append("- **数据来源**：中国政府采购网、中国招投标公共服务平台、深交所/上交所、知了标讯、采招网、蚂蚁投标、各金融机构官网及采购平台、阳光采购网、深圳阳光采购平台、电力能源招标网等40+渠道。")
    out.append("- **采集范围**：网络安全、信息安全、数据安全、安全运营、安全驻场、渗透测试、众测、重保/护网/攻防演习、等保、密评、有效性验证、网络安全专家服务。")
    out.append("- **关注机构**：央行系、四大国有行、股份制银行、保险、证券、银联、资产管理公司、电网财务公司。")
    out.append("- **关键词体系**：安全服务线（等保/密评/渗透/攻防/重保）+ 安全产品线（防火墙/WAF/态势感知/DLP/零信任）+ 运维平台线（安全运营/驻场/SOC/维保）+ 行业线（工控/云/数据分类分级）。")
    out.append(f"- **链接核实率**：{verify_rate}（✅已核实 {verified}/{total}；⚪待核实主要为聚合平台摘要未逐条打开原文）。")
    out.append("- **金额单位**：统一为万元人民币。")
    if archived_total:
        out.append(
            f"- **归档口径**（v1.8.0）：出结果公示即视为结束；结束月份 < 当前月份 → 跨月自动归档。"
            f"本次报告仅含**活跃池**（在招/征集中 + 已截止待结果 + 本月结果公示），"
            f"另有 **{archived_total}** 条历史归档标讯不在此列（分月见 archive/ 与 xlsx 月份 sheet）。"
        )
    if majors:
        new_line = "；".join(
            f"{b.get('project','')}（{b.get('pub_date','')}公告，{fmt_amount(b.get('amount'))}，{b.get('deadline','')}）"
            for b in majors
        )
        out.append(f"- **本期新增{new_count}条标讯**：{new_line}。")
    out.append("")

    md = "\n".join(out)
    output = args.output or f"金融行业网络安全标讯收集报告_{args.date}.md"
    Path(output).write_text(md, encoding="utf-8")
    print(f"✅ MD报告已生成: {output}")
    print(f"   总条数: {total} | 重大更新: {new_count} | 持续跟进: {ongoing_count} | 已截止: {closed_count} | 结果: {result_count} | 核实率: {verify_rate}")


if __name__ == "__main__":
    main()
