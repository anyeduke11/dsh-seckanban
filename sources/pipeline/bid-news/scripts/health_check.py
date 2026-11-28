#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
标讯采集健康度自检（v1.9.1 / 2026-10-14）

【为什么要这个脚本】
v1.8.0→v1.9.0 的优化解决了「产出物膨胀」，但补齐的是**结构**问题，不是**质量**问题。
实际审查发现：活跃池 352 条中链接核实率仅 57.4%（规约要求 ≥85%）、金额字段缺失 97%、
「已截止待结果」超 45 天未捕获结果的占 32%。这些恰恰是「抓取质量」与「输出质量」的
核心指标，却长期没有任何自动检测 —— 只能靠人工翻报告发现。

本脚本把质量门禁固化为可执行的自检，供每日流水线与自动化调用：
    python3 health_check.py --date YYYYMMDD [--json] [--output-dir DIR] [--strict]

退出码约定（供自动化判读）：
    0 = 健康（无 P0/P1）
    1 = 有 P1 告警（可继续，但需关注）
    2 = 有 P0 严重问题（建议人工介入后再发布）
加 --strict 时，P1 也返回 2，便于在关键节点强制卡口。
"""
import argparse
import json
import re
import sys
from datetime import datetime, date
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import archive_manager as am  # noqa: E402

DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")

# 甲方特征词（**强特征**：出现即认为是采购主体，非乙方厂商）。
# 注意 ①：刻意不含「公司 / 集团 / 中心 / 局 / 部」等宽泛词 —— 它们几乎出现在所有厂商名里
#          （如「XX科技有限公司」），会导致「招标方误填厂商」永远检测不出来（v1.9.1 修复）。
# 注意 ②：「金融 / 金服 / 投资」必须保留 —— 成方金融科技、广西数字金服等金融科技主体
#          本身即是甲方采购方，否则会大面积误报（v1.9.1 实测修正）。
STRONG_BUYER_HINTS = [
    "银行", "证券", "保险", "基金", "信托", "租赁", "交易所", "交易中心", "清算",
    "登记", "结算", "监管", "人民银行", "央行", "大学", "医院",
    "电力", "电网", "能源", "电信", "移动", "联通",
    "政府采购", "财政", "委员会", "办公室",
    "金融", "金服", "投资",
]
# 乙方厂商特征词（用于反向校验 bidder 是否误填了厂商）。
# 注意：不含「有限公司」「股份」这类泛化后缀，避免把甲方误判为厂商。
VENDOR_HINTS = [
    "科技", "信息技术", "软件", "网络技术", "网络安全", "信息安全", "技术服务",
    "系统集成", "系统技术", "数据技术", "智能", "电子技术", "通信技术",
]


def load_cfg():
    p = SKILL_DIR / "config.json"
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


CFG = load_cfg()
HEALTH_CFG = CFG.get("health", {}) or {}
VERIFY_MIN = float(HEALTH_CFG.get("verify_rate_min", 0.85))
AMOUNT_MISS_WARN = float(HEALTH_CFG.get("amount_missing_warn", 0.90))
STALE_DAYS = int(HEALTH_CFG.get("stale_days", 60))
MIN_DAILY_NEW = int(HEALTH_CFG.get("min_daily_new", 1))
BIDDER_MISS_WARN = float(HEALTH_CFG.get("bidder_missing_warn", 0.05))
URL_MISS_WARN = float(HEALTH_CFG.get("url_missing_warn", 0.05))


def pdate(s):
    if not s:
        return None
    m = DATE_RE.search(str(s))
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None


def is_end_state(b):
    """结果态判定（与 archive_manager 口径一致）。"""
    try:
        return am.is_ended(b)
    except Exception:
        return "结果" in (b.get("type_tag") or "")


def _pct(n, d):
    return f"{n/d*100:.1f}%" if d else "0%"


def analyze(bids, run_date, archive_dir):
    """执行全部体检项，返回 findings 列表。"""
    F = []
    total = len(bids)

    def add(level, code, title, detail, count=0):
        F.append({"level": level, "code": code, "title": title, "detail": detail, "count": count})

    if total == 0:
        add("P0", "empty_pool", "活跃池为空", "bids_latest.json 无任何记录，采集或合并链路疑似失败。", 0)
        return F, {"total": 0, "verified": 0, "verify_rate": "0%", "ended": 0,
                   "closed": 0, "archived": 0, "today_new": 0}

    # ---- ① 采集量：当日新增 ----
    today_new = [b for b in bids if b.get("_run_date") == run_date.strftime("%Y%m%d")]
    if len(today_new) == 0:
        add("P0", "no_daily_new", "当日无新增入库",
            f"活跃池中不存在 _run_date={run_date.strftime('%Y%m%d')} 的记录，"
            f"说明当日采集为空或 merge_daily.py 未执行/被绕过。", 0)
    elif len(today_new) < MIN_DAILY_NEW:
        add("P1", "low_daily_new", "当日新增偏少",
            f"当日仅入库 {len(today_new)} 条（下限 {MIN_DAILY_NEW}）。", len(today_new))

    # ---- ② 核实率（抓取质量核心指标）----
    verified = sum(1 for b in bids if "已核实" in (b.get("verified") or ""))
    rate = verified / total
    if rate < VERIFY_MIN:
        add("P1", "verify_rate_low", "链接核实率未达标",
            f"✅已核实 {verified}/{total} = {rate*100:.1f}%，低于规约下限 {VERIFY_MIN*100:.0f}%。"
            f"建议对被标记 ⚪待核实 的来源逐条 WebFetch 原文。", total - verified)

    # ---- ③ 关键字段完整率 ----
    miss_count = {
        "url": sum(1 for b in bids if not str(b.get("url") or "").startswith("http")),
        "bidder": sum(1 for b in bids if not str(b.get("bidder") or "").strip()),
        "service_type": sum(1 for b in bids if not str(b.get("service_type") or "").strip()),
        "org_type": sum(1 for b in bids if not str(b.get("org_type") or "").strip()),
    }
    if miss_count["url"] / total > URL_MISS_WARN:
        add("P1", "url_missing", "原文链接缺失率偏高",
            f"{miss_count['url']}/{total} = {_pct(miss_count['url'], total)} 条无有效 http 链接"
            f"（阈值 {URL_MISS_WARN*100:.0f}%）。无链接则无法核实，直接影响报告可信度。",
            miss_count["url"])
    if miss_count["bidder"] / total > BIDDER_MISS_WARN:
        add("P1", "bidder_missing", "招标方（甲方）缺失",
            f"{miss_count['bidder']}/{total} 条 bidder 为空（阈值 {BIDDER_MISS_WARN*100:.0f}%）。"
            f"招标方是标讯的必备字段，不得为空。", miss_count["bidder"])
    for k, label in (("service_type", "服务类型"), ("org_type", "机构类型")):
        if miss_count[k]:
            add("P2", f"{k}_missing", f"{label}存在空值",
                f"{miss_count[k]}/{total} 条为空，会影响分类统计与看板分桶。", miss_count[k])

    # ---- ④ 金额字段缺失率（行业常态，仅提示）----
    amt_missing = sum(1 for b in bids if not isinstance(b.get("amount"), (int, float)))
    if amt_missing / total > AMOUNT_MISS_WARN:
        add("P2", "amount_missing", "金额字段大面积未公开",
            f"{amt_missing}/{total} = {_pct(amt_missing, total)} 条无数字金额。多数招标公告不公开预算，"
            f"属常态，但会使「金额分层」「金额合计」类分析失效，报告已自动标注样本量。",
            amt_missing)

    # ---- ⑤ 字段分流违规（2026-08-06 审计同类问题复发检测）----
    ended = [b for b in bids if is_end_state(b)]
    winner_missing = [b for b in ended if not str(b.get("winner") or "").strip()]
    if winner_missing:
        add("P1", "winner_missing", "结果态缺中标方/候选人",
            f"{len(winner_missing)} 条已出结果的记录未填 winner，违反字段分流规约"
            f"（结果态必须填写乙方）。样例：" +
            "；".join(str(b.get("project", ""))[:34] for b in winner_missing[:3]),
            len(winner_missing))

    bidder_suspect = []
    for b in bids:
        name = str(b.get("bidder") or "").strip()
        if not name:
            continue
        has_vendor = any(v in name for v in VENDOR_HINTS)
        has_buyer = any(h in name for h in STRONG_BUYER_HINTS)
        # 含厂商特征词且无任何强甲方特征词 → 疑似把乙方误填为招标方
        if has_vendor and not has_buyer:
            bidder_suspect.append(name)
    if bidder_suspect:
        add("P1", "bidder_suspect_vendor", "招标方疑似误填为乙方厂商",
            f"{len(bidder_suspect)} 条 bidder 含厂商特征词且无甲方特征词，疑似字段分流错误。样例：" +
            "；".join(bidder_suspect[:5]) +
            " ｜ 说明：本项为启发式提示，科技类子公司/新设主体可能确为甲方，请人工复核。",
            len(bidder_suspect))

    # ---- ⑥ 重复键 ----
    keys = {}
    for b in bids:
        k = am.bid_key(b)
        keys.setdefault(k, []).append(b)
    dups = {k: v for k, v in keys.items() if len(v) > 1}
    if dups:
        add("P1", "duplicate_keys", "活跃池存在重复记录",
            f"{len(dups)} 组重复（同 project+bidder 归一化键）。样例：" +
            "；".join(str(k)[:40] for k in list(dups)[:3]),
            sum(len(v) - 1 for v in dups.values()))

    # ---- ⑦ 日期异常：截止早于发布 ----
    date_anomaly = []
    for b in bids:
        pd_, dl = pdate(b.get("pub_date")), pdate(b.get("deadline"))
        if pd_ and dl and dl < pd_:
            date_anomaly.append(str(b.get("project", ""))[:34])
    if date_anomaly:
        add("P1", "date_anomaly", "截止日期早于发布日期",
            f"{len(date_anomaly)} 条日期逻辑异常（多为原文含多条日期、抽取错位）。样例：" +
            "；".join(date_anomaly[:3]),
            len(date_anomaly))

    # ---- ⑧ 状态标签滞后：截止已过但仍是「新增/跟进」----
    lag = []
    for b in bids:
        t = b.get("type_tag") or ""
        d = pdate(b.get("deadline"))
        if d and d < run_date and ("新增" in t or "跟进" in t):
            lag.append(str(b.get("project", ""))[:34])
    if lag:
        add("P1", "status_lag", "已过截止日期但状态未更新",
            f"{len(lag)} 条 deadline 已过、type_tag 仍为「新增/跟进」，会被误列为「即将开标」。样例：" +
            "；".join(lag[:3]),
            len(lag))

    # ---- ⑨ 结果捕获滞后（陈旧度）----
    closed = [b for b in bids if "已截止" in (b.get("type_tag") or "")]
    if closed:
        stale = 0
        for b in closed:
            d = pdate(b.get("deadline"))
            if d and (run_date - d).days > STALE_DAYS:
                stale += 1
        if stale:
            ratio = stale / len(closed)
            lvl = "P1" if ratio > 0.25 else "P2"
            add(lvl, "result_capture_lag", "结果捕获滞后",
                f"已截止待结果 {len(closed)} 条中，{stale} 条超 {STALE_DAYS} 天未捕获结果公告"
                f"（{ratio*100:.0f}%）。占比偏高说明来源渠道覆盖不足或索引延迟，"
                f"亦可通过 config.archive.closed_pending_ttl_days 兜底归档。", stale)

    # ---- ⑩ 归档完整性 ----
    arc_total, arc_bad = 0, []
    d = Path(archive_dir)
    if d.exists():
        for p in sorted(d.glob("bids_archive_*.json")):
            try:
                _o = json.load(open(p, encoding="utf-8"))
                arc_total += len(_o.get("bids", []) if isinstance(_o, dict) else _o)
            except Exception as e:
                arc_bad.append(f"{p.name}({type(e).__name__})")
    if arc_bad:
        add("P0", "archive_broken", "归档分片读取失败",
            f"以下分片无法解析：{'、'.join(arc_bad)}。归档数据可能损坏。", len(arc_bad))

    return F, {"total": total, "verified": verified, "verify_rate": f"{rate*100:.1f}%",
               "ended": len(ended), "closed": len(closed), "archived": arc_total,
               "today_new": len(today_new)}


def main():
    ap = argparse.ArgumentParser(description="标讯采集健康度自检（质量门禁）")
    ap.add_argument("--date", required=True, help="运行日期 YYYYMMDD")
    ap.add_argument("--output-dir", default=None, help="输出目录（默认取 config.json output_dir）")
    ap.add_argument("--input", default=None, help="活跃池 JSON 路径（默认 {output_dir}/bids_latest.json）")
    ap.add_argument("--json", action="store_true", help="额外输出 JSON 结果（供自动化读取）")
    ap.add_argument("--strict", action="store_true", help="P1 也视为失败（返回码 2）")
    args = ap.parse_args()

    try:
        run_date = datetime.strptime(args.date, "%Y%m%d").date()
    except ValueError:
        print(f"❌ --date 格式应为 YYYYMMDD，收到: {args.date}")
        sys.exit(1)

    out_dir = Path(args.output_dir).expanduser() if args.output_dir else Path(CFG.get("output_dir", ".")).expanduser()
    src = Path(args.input) if args.input else out_dir / CFG.get("archive", {}).get("latest_json", "bids_latest.json")
    if not src.exists():
        print(f"❌ 活跃池文件不存在: {src}")
        sys.exit(2)

    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)
    bids = data.get("bids", []) if isinstance(data, dict) else data

    archive_dir = out_dir / CFG.get("archive", {}).get("dir", "archive")
    F, stats = analyze(bids, run_date, archive_dir)

    p0 = [x for x in F if x["level"] == "P0"]
    p1 = [x for x in F if x["level"] == "P1"]
    p2 = [x for x in F if x["level"] == "P2"]

    print("=" * 64)
    print(f"  标讯采集健康度自检  ·  {run_date.strftime('%Y-%m-%d')}")
    print("=" * 64)
    print(f"  活跃池 {stats['total']} 条 ｜ 当日新增 {stats['today_new']} ｜ 已归档 {stats['archived']}")
    print(f"  核实率 {stats['verify_rate']} ｜ 结果态 {stats['ended']} ｜ 已截止待结果 {stats['closed']}")
    print("-" * 64)
    if not F:
        print("  ✅ 全部体检项通过")
    for lvl, group in (("P0", p0), ("P1", p1), ("P2", p2)):
        for x in group:
            icon = {"P0": "🚫", "P1": "⚠️ ", "P2": "ℹ️ "}[lvl]
            print(f"  {icon} [{lvl}] {x['title']}（{x['count']}）")
            print(f"        {x['detail']}")
    print("-" * 64)
    print(f"  结论：P0 {len(p0)} 项 ｜ P1 {len(p1)} 项 ｜ P2 {len(p2)} 项")
    print("=" * 64)

    if args.json:
        result = {"date": args.date, "stats": stats, "findings": F,
                  "summary": {"p0": len(p0), "p1": len(p1), "p2": len(p2)}}
        print(json.dumps(result, ensure_ascii=False, indent=2))

    if p0:
        sys.exit(2)
    if p1 and args.strict:
        sys.exit(2)
    sys.exit(1 if p1 else 0)


if __name__ == "__main__":
    main()
