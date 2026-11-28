#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
存量产出物一次性归档迁移（v1.8.0 / 2026-10-12）

【背景】
2026-10-12 审计：标讯跟踪/ 根目录累积
    141 份历史 xlsx（21KB→225KB 线性膨胀）
    143 份历史 MD（最新 210KB）
    109 份 bids_*.json 全量快照（28MB，重复率 >98%）
     64 份中间脚本（build_/gen_/ima_sync_ 逐日复制）
迁移策略：**只搬不删**。全部移入 archive/legacy/ 分类子目录，根目录只保留：
    bids_latest.json                      活跃池（唯一数据源）
    金融行业网络安全标讯数据报告.xlsx      单文件 · 多月 sheet
    金融行业网络安全标讯收集报告_<最新>.md  活跃池报告
    标讯看板.html                          自包含看板
    标讯跟踪日报_<最新>.md                 最新日报
    assets/  bid-docs/  archive/

用法：
    python3 migrate_legacy.py --date 20261012 --dry-run   # 预览
    python3 migrate_legacy.py --date 20261012             # 执行
"""
import argparse
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent


def load_output_dir():
    cfg_path = SKILL_DIR / "config.json"
    if cfg_path.exists():
        with open(cfg_path, "r", encoding="utf-8") as f:
            return Path(json.load(f).get("output_dir", ".")).expanduser()
    return Path(".")


# 兼容两种日期命名：_20261012 / _2026-10-12 （含 _v2 后缀）
DATED_RE = re.compile(r"_(\d{4})-?(\d{2})-?(\d{2})(?:_v\d+)?\.[A-Za-z]+$")

# (分类目录, 匹配函数)  —— 顺序即优先级
RULES = [
    ("xlsx_snapshots", lambda n: n.startswith("金融行业网络安全标讯数据报告_") and n.endswith(".xlsx")),
    ("md_reports",     lambda n: n.startswith("金融行业网络安全标讯收集报告_") and n.endswith(".md")),
    ("json_snapshots", lambda n: n.startswith("bids_") and n.endswith(".json")),
    ("daily_reports",  lambda n: n.startswith("标讯跟踪日报_") and n.endswith(".md")),
    ("scripts",        lambda n: n.endswith(".py")),
    ("misc",           lambda n: n.startswith("微信摘要_") or n.startswith("winclaw")),
]

KEEP_ALWAYS = {
    "bids_latest.json",
    "金融行业网络安全标讯数据报告.xlsx",
    "标讯看板.html",
    ".DS_Store",
}


def newest(names):
    """返回按文件名中日期（YYYYMMDD 归一）最大的一个。"""
    dated = []
    for n in names:
        m = DATED_RE.search(n)
        if m:
            dated.append((n, f"{m.group(1)}{m.group(2)}{m.group(3)}"))
    if not dated:
        return None
    return max(dated, key=lambda x: x[1])[0]


def main():
    ap = argparse.ArgumentParser(description="存量产出物一次性归档迁移")
    ap.add_argument("--date", required=True, help="运行日期 YYYYMMDD")
    ap.add_argument("--dry-run", action="store_true", help="仅预览")
    args = ap.parse_args()

    root = load_output_dir()
    if not root.exists():
        print(f"❌ 目录不存在: {root}")
        raise SystemExit(1)

    legacy = root / "archive" / "legacy"

    files = [p.name for p in root.iterdir() if p.is_file()]

    # 保留最新一份 MD 报告 / 日报
    md_latest = newest([n for n in files if n.startswith("金融行业网络安全标讯收集报告_") and n.endswith(".md")])
    daily_latest = newest([n for n in files if n.startswith("标讯跟踪日报_") and n.endswith(".md")])
    keep = set(KEEP_ALWAYS)
    if md_latest:
        keep.add(md_latest)
    if daily_latest:
        keep.add(daily_latest)

    moves = []
    for n in sorted(files):
        if n in keep:
            continue
        for cat, match in RULES:
            if match(n):
                moves.append((cat, n))
                break
        else:
            moves.append(("unclassified", n))

    by_cat = {}
    for cat, n in moves:
        by_cat.setdefault(cat, []).append(n)

    print(f"📂 目标目录: {root}")
    print(f"   保留根目录 {len(keep)} 项: {', '.join(sorted(keep))}")
    print(f"\n   待归档 {len(moves)} 项：")
    for cat, lst in sorted(by_cat.items()):
        print(f"     {cat:<16} {len(lst):>4} 项")

    if args.dry_run:
        print("\n🔍 DRY RUN — 未移动任何文件")
        for cat, lst in sorted(by_cat.items()):
            print(f"\n  [{cat}]")
            for n in lst[:6]:
                print(f"    · {n}")
            if len(lst) > 6:
                print(f"    … 其余 {len(lst)-6} 项")
        return

    # 执行迁移（shutil.move 跨目录重命名，同分区为原子 rename）
    manifest = {"migrated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "date": args.date, "root": str(root), "categories": {}}
    total = 0
    for cat, lst in sorted(by_cat.items()):
        dst_dir = legacy / cat
        dst_dir.mkdir(parents=True, exist_ok=True)
        moved = []
        for n in lst:
            src = root / n
            dst = dst_dir / n
            if dst.exists():
                dst = dst_dir / f"{src.stem}.dup{src.suffix}"
            shutil.move(str(src), str(dst))
            moved.append(n)
            total += 1
        manifest["categories"][cat] = {"count": len(moved), "files": moved}
        print(f"  ✅ {cat:<16} {len(moved):>4} 项 → {dst_dir}")

    # 写 manifest
    legacy.mkdir(parents=True, exist_ok=True)
    with open(legacy / "MANIFEST.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    readme = [
        "# 存量产出物归档 MANIFEST",
        "",
        f"迁移时间：{manifest['migrated_at']}　运行日期：{args.date}",
        "",
        "> 本目录为 **2026-10-12 输出物优化改造** 的一次性归档。全部文件为历史「全量快照」产物，",
        "> 已由「活跃池 + 月度归档 + 单文件多月 sheet」新逻辑取代。**文件仅搬移，未删除**。",
        "",
        "| 分类 | 项数 | 说明 |",
        "|------|-----:|------|",
    ]
    desc = {
        "xlsx_snapshots": "历史每日全量 xlsx（21KB→225KB 线性膨胀）",
        "md_reports": "历史每日全量 MD 报告（最新 210KB）",
        "json_snapshots": "历史每日全量 bids/JSON 快照（28MB）",
        "daily_reports": "历史标讯跟踪日报",
        "scripts": "逐日复制的中间脚本（build_/gen_/ima_sync_ 等）",
        "misc": "微信摘要 / winclaw 早期报告",
        "unclassified": "未匹配分类的文件",
    }
    for cat, info in sorted(manifest["categories"].items()):
        readme.append(f"| {cat} | {info['count']} | {desc.get(cat, '')} |")
    readme += [
        "",
        "## 恢复方式",
        "",
        "```bash",
        f"cd {root}",
        f"mv archive/legacy/<分类>/* .     # 按需恢复某一分类",
        "```",
        "",
        "完整备份（迁移前）：`~/Desktop/标讯跟踪-全量备份-20261012.zip`",
        "",
        "## 新逻辑下的产出位置",
        "",
        "| 产物 | 路径 |",
        "|------|------|",
        "| 活跃池数据 | `bids_latest.json` |",
        "| 月度归档分片 | `archive/bids_archive_YYYY-MM.json` |",
        "| 多月 xlsx | `金融行业网络安全标讯数据报告.xlsx` |",
        "| 活跃池报告 | `金融行业网络安全标讯收集报告_<日期>.md` |",
        "| 看板 | `标讯看板.html` |",
    ]
    with open(legacy / "README.md", "w", encoding="utf-8") as f:
        f.write("\n".join(readme) + "\n")

    print(f"\n✅ 迁移完成：{total} 项 → {legacy}")
    print(f"   manifest: {legacy / 'MANIFEST.json'}")
    print(f"   readme:   {legacy / 'README.md'}")


if __name__ == "__main__":
    main()
