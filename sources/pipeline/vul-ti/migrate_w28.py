#!/usr/bin/env python3
"""
migrate_w28.py — 把历史基准看板（W28 漏洞威胁情报看板.html）的存量情报迁移进当前 data.json。

背景：基准看板把 DATA 与 SNAPSHOTS 内嵌在 HTML 里（`const DATA = {...}` / `const SNAPSHOTS = [...]`）。
本脚本从 HTML 里抽取这两个对象，按池合并进当前 data.json：
  - 冲突策略默认 current-first（当前池里的记录优先保留，基准只补缺）
  - 每个被迁移进来的条目在 itemMeta 里打 `s: "W28 历史迁移"`，与每日采集的新增条目区分
  - SNAPSHOTS 按 date 去重合并，保留最近 --keep 个
迁移后可再跑 nvd_backfill.py 用 NVD 官方数据回填真实披露日期与 CVSS。

用法：
  python3 migrate_w28.py --html <基准看板.html> --data <data.json> [--dry-run] [--keep 10]

退出码：0 成功（含"无新增"）；2 基准解析失败；3 当前 data.json 损坏。
"""

import argparse
import json
import os
import shutil
import sys
from collections import Counter
from datetime import datetime

# 合并策略：池名 -> (去重键函数, 说明)
MIGRATE_TAG = "W28 历史迁移"


def read_json_const(html: str, name: str):
    """抽取 `const NAME = <json>;` 里的 JSON 字面量（用括号配平，字符串感知）。"""
    token = "const " + name + " = "
    i = html.find(token)
    if i < 0:
        raise ValueError("找不到 const %s =" % name)
    # 跳过等号后的空白，定位第一个 { 或 [
    k = i + len(token)
    while k < len(html) and html[k] not in "{[":
        k += 1
    if k >= len(html):
        raise ValueError("const %s 后没有 JSON 字面量" % name)
    opener = html[k]
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_str = False
    esc = False
    j = k
    while j < len(html):
        ch = html[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    break
        j += 1
    return json.loads(html[k:j + 1])


def key_of(pool: str, rec: dict):
    """每个池的去重键。"""
    if pool == "vulns":
        v = str(rec.get("id") or "").strip().upper()
        return v or None
    if pool == "kev":
        v = str(rec.get("cve") or "").strip().upper()
        return v or None
    if pool == "wechat":
        return str(rec.get("url") or "").strip() or None
    if pool == "sourceRecords":
        return str(rec.get("id") or "").strip() or None
    if pool == "ipList":
        return str(rec.get("ip") or "").strip() or None
    if pool == "phishing":
        return (str(rec.get("subject") or "") + "|" + str(rec.get("md5") or "")).strip() or None
    if pool == "hashLib":
        return str(rec.get("md5") or "").strip() or None
    # ransom / leaks 一类：标题 + 标签
    return (str(rec.get("ttl") or "") + "|" + str(rec.get("tag") or "")).strip() or None


# 明确按"整池合并"处理的列表型池（其余键按当前池保留，避免冲掉派生统计）
LIST_POOLS = ["vulns", "ransom", "leaks", "kev", "ipList", "knownBadIPs", "phishing",
              "hashLib", "wechat", "sourceRecords"]


def main():
    ap = argparse.ArgumentParser(description="迁移 W28 基准看板存量数据到当前 data.json")
    ap.add_argument("--html", required=True, help="基准看板 HTML（含 const DATA / const SNAPSHOTS）")
    ap.add_argument("--data", required=True, help="目标 data.json")
    ap.add_argument("--dry-run", action="store_true", help="只统计不写盘")
    ap.add_argument("--keep", type=int, default=10, help="合并后保留的快照数，默认 10")
    ap.add_argument("--no-snapshots", action="store_true", help="不迁移 SNAPSHOTS")
    args = ap.parse_args()

    data_path = os.path.abspath(args.data)
    try:
        with open(data_path, encoding="utf-8") as f:
            blob = json.load(f)
        if not isinstance(blob, dict) or "DATA" not in blob:
            raise ValueError("缺少 DATA 键")
    except Exception as e:
        print("[FAIL] 当前 data.json 无法解析：%s" % e, file=sys.stderr)
        return 3

    html = open(args.html, encoding="utf-8", errors="replace").read()
    try:
        base = read_json_const(html, "DATA")
    except Exception as e:
        print("[FAIL] 基准看板 DATA 解析失败：%s" % e, file=sys.stderr)
        return 2
    base_snaps = []
    if not args.no_snapshots:
        try:
            base_snaps = read_json_const(html, "SNAPSHOTS")
        except Exception as e:
            print("[warn] 基准 SNAPSHOTS 解析失败，跳过快照迁移：%s" % e, file=sys.stderr)

    D = blob["DATA"]
    item_meta = D.setdefault("itemMeta", {})
    report = {}

    for pool in LIST_POOLS:
        incoming = base.get(pool) or []
        if not isinstance(incoming, list):
            continue
        existing = D.get(pool) or []
        seen = {}
        for r in existing:
            if isinstance(r, dict):
                k = key_of(pool, r)
                if k:
                    seen[k] = True
        added = 0
        for r in incoming:
            if not isinstance(r, dict):
                continue
            k = key_of(pool, r)
            if not k or k in seen:
                continue
            seen[k] = True
            existing.append(r)
            added += 1
            if pool == "vulns":
                item_meta.setdefault("v:" + k, {"d": str(r.get("published") or "")[:10], "s": MIGRATE_TAG})
        D[pool] = existing
        report[pool] = {"base": len(incoming), "current_before": len(existing) - added,
                        "added": added, "total": len(existing)}

    # 派生统计：基准里有、当前为空的整块对象（kpis/types/exploitStats/knownBadIPs 等）按缺失补齐
    filled = []
    for k, v in base.items():
        if k in LIST_POOLS or k == "updateTime":
            continue
        if k not in D or D[k] in (None, {}, [], 0, ""):
            D[k] = v
            filled.append(k)

    # 快照合并
    snaps = blob.get("SNAPSHOTS") or []
    have = {str(s.get("date") or "") for s in snaps if isinstance(s, dict)}
    snap_added = 0
    for s in base_snaps:
        if not isinstance(s, dict):
            continue
        d = str(s.get("date") or "")
        if not d or d in have:
            continue
        have.add(d)
        snaps.append(s)
        snap_added += 1
    snaps.sort(key=lambda s: str(s.get("date") or ""))
    if len(snaps) > args.keep:
        snaps = snaps[-args.keep:]
    blob["SNAPSHOTS"] = snaps

    total_added = sum(x["added"] for x in report.values())
    print("== 迁移报告（%s）==" % ("dry-run" if args.dry_run else "写入"))
    for pool, r in report.items():
        if r["base"]:
            print("  %-14s 基准 %5d | 原有 %5d | 新增 %5d | 合计 %5d"
                  % (pool, r["base"], r["current_before"], r["added"], r["total"]))
    if filled:
        print("  补齐派生块:", ", ".join(filled))
    print("  快照: 原有 %d, 新增 %d, 合计 %d"
          % (len(blob["SNAPSHOTS"]) - snap_added, snap_added, len(blob["SNAPSHOTS"])))
    print("  合计新增条目: %d" % total_added)

    if args.dry_run:
        return 0
    if total_added == 0 and snap_added == 0 and not filled:
        print("[ok] 无新增（幂等）")
        return 0

    bak = data_path + ".bak_w28_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(data_path, bak)
    print("backup ->", bak)
    tmp = data_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(blob, f, ensure_ascii=False)
    os.replace(tmp, data_path)
    print("[ok] 已写入", data_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())