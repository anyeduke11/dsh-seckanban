#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
标讯每日增量合并器（v1.9.0 / 2026-10-13）

【为什么要这个脚本】
2026-10-13 复查发现 v1.8.0 的归档改造被绕过：每日自动化自建 `merge_YYYYMMDD.py` 临时脚本，
产出逐日全量快照 `bids_YYYYMMDD.json`，既污染根目录，又给新增条目硬编码 `_major=False`，
导致 gen_md 的「本期重大更新」筛选（`_major AND _run_date == 当日`）命中 0 条 —— 报告失去
增量视角，退化为纯存量台账（观感＝「全量版」）。

本脚本把「每日增量合并」收编为标准接口，彻底取代自建脚本：
  1. 统一打标：`_run_date` / `_new_run` / `_status_changed` / `_major`
  2. 统一生命周期标注与归档：复用 archive_manager，不再各写各的
  3. **只产出单一 `bids_latest.json`**（覆盖式），不再生成逐日快照

用法：
    python3 merge_daily.py --date 20261013 --increments increments.json
    python3 merge_daily.py --date 20261013 --increments-json '{"new":[...],"updates":[...]}'
    python3 merge_daily.py --date 20261013 --increments increments.json --dry-run

increments.json 结构：
{
  "new":     [ {"project": "...", "bidder": "...", "summary": "...", ...}, ... ],
  "updates": [ {"project": "...", "bidder": "...", "status": "已中标(2026-10-12)", "winner": "..."} ]
}

字段约定：
  - `new`     库外新采集条目 → 自动打 `_new_run=True`、`_major`（默认 True，即「本期重大更新」）
  - `updates` 已跟踪项的结果/状态更新 → 按「项目名+招标方」归一化键匹配既有记录并就地合并
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import archive_manager as am  # noqa: E402  （复用生命周期/去重/归档全链路）

STAGING_NAME = ".merge_staging_{date}.json"


def load_increments(args):
    """从 --increments 文件或 --increments-json 字符串读取增量数据。"""
    if args.increments_json:
        try:
            return json.loads(args.increments_json)
        except json.JSONDecodeError as e:
            print(f"❌ --increments-json 解析失败: {e}")
            sys.exit(1)
    if args.increments:
        p = Path(args.increments)
        if not p.exists():
            print(f"❌ 增量文件不存在: {p}")
            sys.exit(1)
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    print("❌ 需提供 --increments 或 --increments-json")
    sys.exit(1)


def build_new_entry(e, date_str, major=True):
    """规范化「库外新采集」条目并打上执行周期标记。"""
    ne = dict(e)
    ne.setdefault("type_tag", "🆕 新增")
    ne.setdefault("procurement", "公开招标")
    ne.setdefault("verified", "⚪待核实")
    ne.setdefault("amount", "未公开")
    ne.setdefault("pub_date", "未公开")
    ne.setdefault("deadline", "未公开")
    ne.setdefault("winner", "")
    ne.setdefault("notes", "")
    ne.setdefault("url", "")
    ne["_run_date"] = date_str
    ne["_new_run"] = True
    ne["_major"] = bool(major)
    return ne


def build_update_entry(e, date_str):
    """规范化「已跟踪项更新」条目并打上执行周期标记。"""
    ue = dict(e)
    ue["_run_date"] = date_str
    ue["_status_changed"] = True
    ue["_major"] = True
    return ue


def main():
    ap = argparse.ArgumentParser(description="标讯每日增量合并（标准接口，替代自建 merge_*.py）")
    ap.add_argument("--date", required=True, help="运行日期 YYYYMMDD")
    ap.add_argument("--increments", default=None, help="增量 JSON 文件路径")
    ap.add_argument("--increments-json", default=None, help="增量 JSON 字符串（与 --increments 二选一）")
    ap.add_argument("--base", default=None, help="基线（默认 output_dir/bids_latest.json）")
    ap.add_argument("--no-major", action="store_true",
                    help="新增条目标记为非重大（默认全部计入「本期重大更新」）")
    ap.add_argument("--dry-run", action="store_true", help="仅预览，不落盘")
    args = ap.parse_args()

    # ---- 校验日期 ----
    try:
        datetime.strptime(args.date, "%Y%m%d")
    except ValueError:
        print(f"❌ --date 格式应为 YYYYMMDD，收到: {args.date}")
        sys.exit(1)

    base_path = Path(args.base) if args.base else (am.OUTPUT_DIR / am.LATEST_NAME)
    if not base_path.exists():
        print(f"❌ 基线文件不存在: {base_path}")
        sys.exit(1)

    inc = load_increments(args)
    new_list = inc.get("new", []) or []
    upd_list = inc.get("updates", []) or []

    bids, meta = am.load_bids(base_path)
    n_base = len(bids)
    print(f"📥 基线: {base_path}  ({n_base} 条)")
    print(f"📦 增量: new={len(new_list)}  updates={len(upd_list)}")

    idx = {am.bid_key(b): i for i, b in enumerate(bids)}

    # ---- 1) 新采集条目 ----
    n_new, n_dup_new = 0, 0
    for e in new_list:
        ne = build_new_entry(e, args.date, major=not args.no_major)
        k = am.bid_key(ne)
        if k in idx:
            # 库内已存在同 key → 就地合并（补全新信息，保留原执行周期标记）
            bids[idx[k]] = {**bids[idx[k]], **ne}
            n_dup_new += 1
        else:
            idx[k] = len(bids)
            bids.append(ne)
            n_new += 1

    # ---- 2) 已跟踪项更新 ----
    n_upd, n_upd_new = 0, 0
    for e in upd_list:
        ue = build_update_entry(e, args.date)
        k = am.bid_key(ue)
        if k in idx:
            merged = {**bids[idx[k]], **ue}
            # 结果态自动纠偏 type_tag（调用方未显式给出时）
            if "type_tag" not in e and am.is_ended(merged):
                merged["type_tag"] = "✅ 结果"
            bids[idx[k]] = merged
            n_upd += 1
        else:
            # 未匹配到既有记录 → 降级为新增，避免静默丢失
            ne = build_new_entry(e, args.date, major=not args.no_major)
            idx[k] = len(bids)
            bids.append(ne)
            n_upd_new += 1

    print(f"   新增入库 {n_new} 条（同 key 合并 {n_dup_new} 条）"
          f" | 更新 {n_upd} 条（未匹配降级为新增 {n_upd_new} 条）")
    print(f"   合并后 {len(bids)} 条（基线 {n_base} → {len(bids)}）")

    if args.dry_run:
        print("\n🔍 DRY RUN — 未调用归档，未写入任何文件")
        return

    # ---- 3) 交给 archive_manager 统一标注 + 归档 + 写 bids_latest.json ----
    staging = am.OUTPUT_DIR / STAGING_NAME.format(date=args.date)
    am.save_json(staging, {"meta": {**(meta or {}), "staged_from": str(base_path)}, "bids": bids})
    print(f"\n🔄 交由 archive_manager 统一标注与归档（staging: {staging.name}）")
    try:
        am.run(SimpleNamespace(
            date=args.date, input=str(staging),
            dry_run=False, json_report=False, restore=False, month=None,
        ))
    finally:
        try:
            staging.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    main()
