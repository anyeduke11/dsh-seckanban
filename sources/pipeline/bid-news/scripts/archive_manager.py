#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
标讯生命周期与月度归档管理器  (v1.8.0 / 2026-10-12)

【为什么要这个脚本】
2026-10-12 审计：标讯跟踪/ 根目录累积 142 份 xlsx（21KB→225KB 线性膨胀）、144 份 MD
（最新 210KB）、108 份 bids json，每日全量快照重复率 >98%。根因是「全量快照 + 每日新文件」。
本脚本引入标讯**生命周期状态机**，把「已出结果公示」的结束态标讯按 **结束月份** 归档出活跃池，
使下游 MD 报告 / IMA 笔记 / 日报只承载活跃标讯，从源头消除重复产出。

【生命周期状态机】（口径：「出结果公示即结束」）
    active          在招 / 征集中（未截止）
    closed_pending  已截止、结果待公布  → 仍需跟进，留在活跃池
    ended           已出结果公示（中标/成交/候选人/评标结果/合同公告/流标/废标/终止）
    archived        ended 且 end_month < 当前月  → 移出活跃池，写入 archive/bids_archive_YYYY-MM.json

【归档触发时点】跨月即归档：end_month < 运行日期所在月 的 ended 记录归档。
    例：2026-10-12 运行 → 所有 end_month <= 2026-09 的 ended 记录归档。

【end_date 抽取优先级】
    1) status 中「公示期满 YYYY-MM-DD」
    2) status 中「公示至 YYYY-MM-DD」/「公示至 MM-DD」
    3) status 中 括号内显式日期「已中标(2026-08-25)」「已成交(2026-08-26)」「合同公告（2026-09-01）」
    4) status 中「公示 MM-DD~MM-DD」「公示至 YYYY-MM-DD」区间末端
    5) deadline
    6) pub_date

用法：
    python3 archive_manager.py --date YYYYMMDD [--input <bids.json>] [--dry-run] [--json-report]
    python3 archive_manager.py --date 20261012 --dry-run          # 仅预览归档影响
    python3 archive_manager.py --date 20261012 --restore --month 2026-09   # 反归档（回填活跃池）
"""
import argparse
import json
import re
import sys
from collections import Counter, OrderedDict
from datetime import datetime, date
from pathlib import Path

# ---------------------------------------------------------------- config

SKILL_DIR = Path(__file__).resolve().parent.parent


def load_config():
    cfg_path = SKILL_DIR / "config.json"
    if cfg_path.exists():
        with open(cfg_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


CFG = load_config()
OUTPUT_DIR = Path(CFG.get("output_dir", "~/WorkBuddy/Claw")).expanduser()
ARCHIVE_CFG = CFG.get("archive", {})
ARCHIVE_DIRNAME = ARCHIVE_CFG.get("dir", "archive")
LATEST_NAME = ARCHIVE_CFG.get("latest_json", "bids_latest.json")
# 可选安全阀：已截止超 N 天仍无结果 → 兜底归档为 stale（0 = 关闭，严格遵循「出结果公示即结束」口径）
CLOSED_PENDING_TTL_DAYS = int(ARCHIVE_CFG.get("closed_pending_ttl_days", 0) or 0)


# ---------------------------------------------------------------- 结束态判定

# 「出结果公示即结束」关键词表（保守：不含泛化的「公示」，避免把单一来源公示误判为结果）
ENDED_PATTERNS = [
    "已中标", "中标公示", "中标候选", "中标结果", "评标结果公示", "结果公示",
    "已成交", "成交候选", "成交公告", "成交结果", "已中选", "中选候选",
    "入围候选", "已入围", "合同公告", "中标人", "成交人",
    "流标", "废标", "招标失败", "采购失败", "终止采购", "项目终止", "废标公告",
    "公示期满",
]

# 明确**不**算结束的（单一来源征求意见公示、文件获取公示等属流程公示）
NOT_ENDED_PATTERNS = [
    "单一来源公示", "征求意见公示", "采购需求公示", "招标文件公示", "资格预审公告",
]

WINNER_EMPTY = {"", "—", "-", "暂无", "待定", "无", "未知", "未公开"}

DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
SHORT_DATE_RE = re.compile(r"(?<!\d)(\d{2})-(\d{2})(?!\d)")


def _norm(s):
    return re.sub(r"\s+", "", str(s or ""))


def is_ended(bid):
    """判定是否已出结果公示（结束态）。"""
    status = _norm(bid.get("status"))
    tag = _norm(bid.get("type_tag"))
    winner = str(bid.get("winner") or "").strip()

    # 流程性公示不判定为结束
    if any(p in status for p in NOT_ENDED_PATTERNS):
        # 但若同时含明确结果词（如"已中标"），仍判结束
        if not any(p in status for p in ["已中标", "已成交", "中标结果", "评标结果公示", "结果公示", "合同公告"]):
            return False

    if "结果" in tag:
        return True
    if any(p in status for p in ENDED_PATTERNS):
        return True
    if winner and winner not in WINNER_EMPTY and "结果" not in tag:
        # winner 已填但状态未标结果 → 视为结果态（数据质量兜底）
        if any(p in status for p in ["中标", "成交", "入围", "中选"]):
            return True
    return False


def extract_end_date(bid, run_year):
    """
    抽取结束日期。返回 'YYYY-MM-DD' 或 None。

    优先级见模块 docstring。
    """
    status = str(bid.get("status") or "")
    deadline = str(bid.get("deadline") or "")
    pub_date = str(bid.get("pub_date") or "")

    def year_hint():
        for src in (deadline, pub_date, status):
            m = DATE_RE.search(src)
            if m:
                return int(m.group(1))
        return run_year

    yh = year_hint()

    # 1) 公示期满
    m = re.search(r"公示期满\s*[（(]?\s*(\d{4}-\d{2}-\d{2})", status)
    if m:
        return m.group(1)

    # 2) 公示至 / 公示截止
    m = re.search(r"公示(?:至|截止)\s*[（(]?\s*(\d{4}-\d{2}-\d{2})", status)
    if m:
        return m.group(1)

    # 3) 括号内显式日期：已中标(2026-08-25) / 已成交(2026-08-26) / 合同公告（2026-09-01）
    m = re.search(r"(?:已中标|已成交|已中选|合同公告|中标结果|评标结果公示|成交公告)[^\d(（]{0,6}[（(]\s*(\d{4}-\d{2}-\d{2})", status)
    if m:
        return m.group(1)

    # 4a) 公示区间 MM-DD~MM-DD（取末端）
    m = re.search(r"(\d{2}-\d{2})\s*[~～\-—]\s*(\d{2}-\d{2})", status)
    if m:
        mm, dd = m.group(2).split("-")
        try:
            return f"{yh:04d}-{int(mm):02d}-{int(dd):02d}"
        except ValueError:
            pass

    # 4b) 公示至 MM-DD（短日期）
    m = re.search(r"公示(?:至|截止)\s*[（(]?\s*(\d{2})-(\d{2})", status)
    if m:
        return f"{yh:04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"

    # 5) status 内任意完整日期
    m = DATE_RE.search(status)
    if m:
        return m.group(0)

    # 6) deadline → pub_date
    m = DATE_RE.search(deadline)
    if m:
        return m.group(0)
    m = DATE_RE.search(pub_date)
    if m:
        return m.group(0)
    return None


VALID_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _parse_dl(s):
    """从字符串中解析第一个 YYYY-MM-DD；失败返回 None。"""
    m = DATE_RE.search(str(s or ""))
    if not m:
        return None
    try:
        return datetime.strptime(m.group(0), "%Y-%m-%d").date()
    except ValueError:
        return None


def enrich_lifecycle(bid, run_date):
    """
    就地为 bid 添加 lifecycle / end_date / end_month 字段，返回 bid。

    run_date: date 对象（运行日）
    """
    ended = is_ended(bid)
    dl = str(bid.get("deadline") or "")
    pub = str(bid.get("pub_date") or "")
    deadline_d = _parse_dl(dl)
    pub_d = _parse_dl(pub)

    def _valid(dstr):
        """合法性 + 合理性校验：未来超 30 天视为源数据录入错误。"""
        if not dstr or not VALID_DATE_RE.match(dstr):
            return None
        try:
            d = datetime.strptime(dstr, "%Y-%m-%d").date()
        except ValueError:
            return None
        return dstr if (d - run_date).days <= 30 else None

    end_date = None
    if ended:
        end_date = _valid(extract_end_date(bid, run_date.year))
        # 回退：status 日期不可用/异常 → 用 deadline，再用 pub_date
        if not end_date:
            end_date = _valid(dl)
        if not end_date:
            end_date = _valid(pub)

    # 状态机
    if ended:
        cur_month = run_date.strftime("%Y-%m")
        end_month = end_date[:7] if end_date else None
        lifecycle = "archived" if (end_month and end_month < cur_month) else "ended"
    elif deadline_d is not None and deadline_d <= run_date:
        # 已过期截止日 → 待结果；可选安全阀：超 TTL 仍无结果则兜底归档
        lifecycle = "closed_pending"
        if CLOSED_PENDING_TTL_DAYS > 0 and (run_date - deadline_d).days > CLOSED_PENDING_TTL_DAYS:
            lifecycle = "stale"
            end_date = deadline_d.isoformat()
    else:
        # 无截止日，或截止日仍在未来 → 在招/征集中
        lifecycle = "active"

    bid["lifecycle"] = lifecycle
    if end_date:
        bid["end_date"] = end_date
        bid["end_month"] = end_date[:7]
    elif ended:
        # 结束态但日期不可抽取 → 用 deadline/pub_date 兜底，仍不可得则标记待确认
        bid["end_date"] = None
        bid["end_month"] = None
    return bid


# ---------------------------------------------------------------- 去重键


def _nk(s):
    """归一化用于去重：去空白、标点、全角符号。"""
    return re.sub(r"[\s\-—_（）()【】\[\]、,，。.：:；;/\\|]+", "", str(s or "")).lower()


def bid_key(bid):
    """归档去重键：项目名 + 招标方（归一化）。"""
    return f"{_nk(bid.get('project'))}::{_nk(bid.get('bidder'))}"


# ---------------------------------------------------------------- IO

def archive_dir():
    return OUTPUT_DIR / ARCHIVE_DIRNAME


def month_archive_path(month):
    return archive_dir() / f"bids_archive_{month}.json"


def load_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def load_bids(path):
    data = load_json(path)
    if data is None:
        return [], {}
    if isinstance(data, dict):
        return data.get("bids", data.get("data", [])) or [], data.get("meta", {}) or {}
    return data, {}


def save_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def merge_into_month(month, bids):
    """
    把 bids 合并进 archive/bids_archive_{month}.json。
    去重规则：同 key 以「信息更完整者」胜出（按非空字段计数 + 状态推进）。
    返回 (新增数, 更新数, 该月总条数)。
    """
    path = month_archive_path(month)
    existing = load_json(path, {"meta": {}, "bids": []}) or {"meta": {}, "bids": []}
    ex_bids = existing.get("bids", []) or []
    idx = {bid_key(b): i for i, b in enumerate(ex_bids)}

    added = updated = 0
    for b in bids:
        k = bid_key(b)
        if k in idx:
            old = ex_bids[idx[k]]
            if _richness(b) >= _richness(old):
                b = {**old, **b}
                ex_bids[idx[k]] = b
                updated += 1
        else:
            idx[k] = len(ex_bids)
            ex_bids.append(b)
            added += 1

    existing["bids"] = ex_bids
    existing["meta"] = {
        "month": month,
        "count": len(ex_bids),
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "note": "已出结果公示且结束月份归属本月的历史标讯归档分片（append-only，同 key 保留更完整版本）",
    }
    save_json(path, existing)
    return added, updated, len(ex_bids)


def _richness(b):
    """信息完整度评分，用于冲突时择优保留。"""
    score = 0
    for f in ("summary", "bidder", "org_type", "pub_date", "deadline", "amount",
              "procurement", "status", "winner", "url", "verified", "notes"):
        v = b.get(f)
        if v and str(v).strip() not in WINNER_EMPTY:
            score += 1
    if "已核实" in str(b.get("verified") or ""):
        score += 2
    if is_ended(b):
        score += 3
    return score


# ---------------------------------------------------------------- 主流程


def run(args):
    run_date = datetime.strptime(args.date, "%Y%m%d").date()
    cur_month = run_date.strftime("%Y-%m")

    # 输入源：显式 --input > bids_{date}.json > bids_latest.json
    if args.input:
        src = Path(args.input)
    else:
        cand = OUTPUT_DIR / f"bids_{args.date}.json"
        src = cand if cand.exists() else (OUTPUT_DIR / LATEST_NAME)
    if not src.exists():
        print(f"❌ 输入文件不存在: {src}")
        sys.exit(1)

    bids, meta = load_bids(src)
    print(f"📥 输入: {src}  ({len(bids)} 条)")

    # 生命周期标注
    for b in bids:
        enrich_lifecycle(b, run_date)

    ARCHIVED_STATES = {"archived", "stale"}
    lc = Counter(b.get("lifecycle") for b in bids)
    to_archive = [b for b in bids if b.get("lifecycle") in ARCHIVED_STATES]
    no_end_month = [b for b in to_archive if not b.get("end_month")]
    active_pool = [b for b in bids if b.get("lifecycle") not in ARCHIVED_STATES]

    by_month = OrderedDict()
    for b in to_archive:
        if b.get("end_month"):
            by_month.setdefault(b["end_month"], []).append(b)

    print("\n─" * 32)
    print(f"  生命周期分布：active={lc.get('active',0)}  "
          f"closed_pending={lc.get('closed_pending',0)}  "
          f"ended(当月)={lc.get('ended',0)}  "
          f"archived={lc.get('archived',0)}  "
          f"stale={lc.get('stale',0)}  "
          f"(TTL阈值={CLOSED_PENDING_TTL_DAYS or '关闭'})")
    print(f"  运行月={cur_month}  →  活跃池 {len(active_pool)} 条 / 归档 {len(to_archive)} 条")
    if no_end_month:
        print(f"  ⚠️  {len(no_end_month)} 条结束态但 end_date 不可抽取 → 暂留活跃池（需人工补录）")
        for b in no_end_month[:5]:
            print(f"       · {str(b.get('project'))[:44]} | status={str(b.get('status'))[:34]}")
    print("  归档分月：")
    for m, lst in sorted(by_month.items()):
        print(f"       {m}: {len(lst)} 条")
    print("─" * 32)

    if args.dry_run:
        print("\n🔍 DRY RUN — 未写入任何文件")
        if args.json_report:
            print(json.dumps({
                "date": args.date, "input": str(src),
                "total": len(bids), "lifecycle": dict(lc),
                "active_pool": len(active_pool), "archived": len(to_archive),
                "by_month": {m: len(v) for m, v in sorted(by_month.items())},
                "need_manual_date": len(no_end_month),
            }, ensure_ascii=False, indent=1))
        return

    # 写入归档分片
    arch_dir = archive_dir()
    arch_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for m, lst in sorted(by_month.items()):
        added, updated, total = merge_into_month(m, lst)
        results[m] = {"added": added, "updated": updated, "total": total}
        print(f"  📦 {m}: +{added} 新增 / ~{updated} 更新 → 分片共 {total} 条")

    # 未归因结束态回填进当前月分片（避免静默丢弃）
    if no_end_month:
        cur_list = [b for b in no_end_month if b.get("lifecycle") == "archived"]
        if cur_list:
            added, updated, total = merge_into_month("_pending", cur_list)
            results["_pending"] = {"added": added, "updated": updated, "total": total}
            print(f"  📦 _pending（日期待人工确认）: +{added} 新增 → 共 {total} 条")

    # 活跃池内部去重（同 key 取信息更完整版本），保持与归档分片一致的唯一性
    deduped = OrderedDict()
    for b in active_pool:
        k = bid_key(b)
        if k in deduped and _richness(b) < _richness(deduped[k]):
            continue
        deduped[k] = b
    n_before = len(active_pool)
    active_pool = list(deduped.values())
    if len(active_pool) != n_before:
        print(f"  🧹 活跃池去重：{n_before} → {len(active_pool)} 条（合并 {n_before - len(active_pool)} 组重复项目）")

    # 写活跃池
    latest_path = OUTPUT_DIR / LATEST_NAME
    meta_out = {
        **(meta or {}),
        "collect_date": args.date,
        "updated": run_date.strftime("%Y-%m-%d"),
        "run_date": args.date,
        "pool": "active",
        "active_count": len(active_pool),
        "archived_this_run": len(to_archive),
        "lifecycle": dict(lc),
        "archive_summary": results,
        "note": (
            f"活跃池（未归档）：含 active/closed_pending/当月 ended。"
            f"本次归档 {len(to_archive)} 条至 archive/bids_archive_YYYY-MM.json。"
            f"归档标讯不再进入后续 MD 报告与 IMA 同步。"
        ),
    }
    save_json(latest_path, {"meta": meta_out, "bids": active_pool})
    print(f"\n✅ 活跃池已写入: {latest_path}  ({len(active_pool)} 条)")

    # 归档总览
    if args.json_report:
        print(json.dumps({
            "date": args.date, "input": str(src),
            "total": len(bids), "lifecycle": dict(lc),
            "active_pool": len(active_pool), "archived": len(to_archive),
            "by_month": results, "need_manual_date": len(no_end_month),
            "latest_json": str(latest_path),
        }, ensure_ascii=False, indent=1))


def restore(args):
    """反归档：把某月归档分片的记录放回活跃池（用于误判修复）。"""
    if not args.month:
        print("❌ --restore 需要 --month YYYY-MM")
        sys.exit(1)
    path = month_archive_path(args.month)
    data = load_json(path)
    if not data:
        print(f"❌ 归档分片不存在: {path}")
        sys.exit(1)
    arch_bids = data.get("bids", [])

    latest_path = OUTPUT_DIR / LATEST_NAME
    latest = load_json(latest_path, {"meta": {}, "bids": []})
    pool = latest.get("bids", [])
    idx = {bid_key(b): i for i, b in enumerate(pool)}
    added = 0
    for b in arch_bids:
        k = bid_key(b)
        if k not in idx:
            b = {**b, "lifecycle": "ended", "_restored": True}
            idx[k] = len(pool)
            pool.append(b)
            added += 1
    latest["bids"] = pool
    latest.setdefault("meta", {})["last_restore"] = {
        "month": args.month, "restored": added,
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    save_json(latest_path, latest)
    print(f"♻️  已从 {args.month} 反归档 {added} 条回活跃池 → {latest_path}")


def main():
    ap = argparse.ArgumentParser(description="标讯生命周期与月度归档管理器")
    ap.add_argument("--date", required=True, help="运行日期 YYYYMMDD")
    ap.add_argument("--input", default=None, help="输入 bids json（默认 bids_YYYYMMDD.json 或 bids_latest.json）")
    ap.add_argument("--dry-run", action="store_true", help="仅预览，不写文件")
    ap.add_argument("--json-report", action="store_true", help="额外输出 JSON 摘要")
    ap.add_argument("--restore", action="store_true", help="反归档：把某月归档放回活跃池")
    ap.add_argument("--month", default=None, help="配合 --restore 指定 YYYY-MM")
    args = ap.parse_args()

    if args.restore:
        restore(args)
    else:
        run(args)


if __name__ == "__main__":
    main()
