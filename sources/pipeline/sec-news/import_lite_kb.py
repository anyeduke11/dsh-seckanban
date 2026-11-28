#!/usr/bin/env python3
"""一次性/可重入迁移：news-subscription-lite 知识库批次 -> SecKanban sec-news 池。
读取 ~/你的知识库/raw/11安全资讯/wiki/YYYYMMDD_HHMM/0_all_items.json（或 NEWS_KB_DIR 覆盖），
映射六类与热度后按 merge_news.py 同款规则 upsert（不覆盖已归类条目）。
用法: python3 import_lite_kb.py --data <pool.json> [--kb <dir>] [--since 20261001] [--max 1500]
"""
import argparse, glob, hashlib, json, os, re, sys, tempfile
from pathlib import Path

CAT_MAP = {  # lite 分类 -> SecKanban 六类；"" = 留给 agent 归类
    "处罚信息": "合规监管",
    "国家安全标准": "合规监管",
    "AI金融": "行业动态",
    "行业动态": "行业动态",
    "安全技术": "",
    "AI安全": "",
}

def item_id(url: str) -> str:
    return "n" + hashlib.sha1(url.encode("utf-8", "ignore")).hexdigest()[:15]

def heat_of(score: float) -> str:
    if score >= 85: return "5"
    if score >= 75: return "4"
    if score >= 65: return "3"
    if score >= 50: return "2"
    return "1"

def norm_date(raw: str) -> str:
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", str(raw or ""))
    return m.group(1) if m else ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--kb", default=os.environ.get(
        "NEWS_KB_DIR", str(Path.home() / "你的知识库" / "raw" / "11安全资讯")))
    ap.add_argument("--since", default="20260101", help="批次目录名(YYYYMMDD_HHMM)下限")
    ap.add_argument("--max", type=int, default=1500)
    args = ap.parse_args()

    wiki = Path(args.kb) / "wiki"
    batches = sorted(glob.glob(str(wiki / "2026*" / "0_all_items.json")))
    batches = [b for b in batches if Path(b).parent.name[:8] >= args.since]
    if not batches:
        print(f"NO_BATCHES under {wiki}", file=sys.stderr); sys.exit(2)

    pool_p = Path(args.data)
    if pool_p.exists():
        try:
            pool = json.loads(pool_p.read_text(encoding="utf-8"))
        except Exception:
            print("SELFCHECK_FAILED: pool file corrupt; refuse to overwrite", file=sys.stderr)
            sys.exit(2)
    else:
        pool = {"meta": {"pool": "sec-news", "updated": ""}, "items": []}
    idx = {it["id"]: it for it in pool["items"] if isinstance(it, dict) and it.get("id")}

    added = updated = dup = 0
    seen_links = set()
    for bf in batches:
        try:
            items = json.loads(Path(bf).read_text(encoding="utf-8"))
        except Exception:
            dup += 1; continue
        if not isinstance(items, list): continue
        batch_src_date = Path(bf).parent.name[:8]
        for it in items:
            link = (it.get("link") or "").strip()
            title = (it.get("title") or "").strip()
            if not link or not title or link in seen_links: continue
            seen_links.add(link)
            iid = item_id(link)
            rec = {
                "id": iid,
                "title": title,
                "url": link,
                "date": norm_date(it.get("published_date") or it.get("published")),
                "source": (it.get("source") or "").strip(),
                "snippet": (it.get("summary") or "").strip()[:300],
                "category": CAT_MAP.get(it.get("_category", ""), ""),
                "heat": heat_of(it.get("total_score") or 0),
                "advice": None,
                "verify_state": {"VERIFIED": "✅多源核实", "VERIFY_VERIFIED": "✅多源核实",
                                 "SINGLE": "⚪单源", "VERIFY_SINGLE": "⚪单源",
                                 "DISPUTED": "⚠️存疑", "VERIFY_DISPUTED": "⚠️存疑",
                                 "SKIPPED": "", "VERIFY_SKIPPED": ""}.get(
                                     str(it.get("_verify_status", "")).replace("VERIFY_", ""), ""),
                "orig_score": it.get("total_score"),
                "orig_category": it.get("_category", ""),
                "_batch": batch_src_date,
            }
            old = idx.get(iid)
            if old is None:
                pool["items"].append(rec); idx[iid] = rec; added += 1
            elif not old.get("category") and rec["category"]:
                old["category"] = rec["category"]; updated += 1
            # 已归类条目保持不动（不覆盖 agent 判定）

    pool["items"].sort(key=lambda x: (x.get("date") or "", str(x.get("heat") or "")), reverse=True)
    if len(pool["items"]) > args.max:
        pool["items"] = pool["items"][:args.max]
    from datetime import date
    pool["meta"]["updated"] = date.today().isoformat()
    pool["meta"]["imported_batches"] = len(batches)

    tmp = tempfile.NamedTemporaryFile("w", delete=False, dir=str(pool_p.parent), suffix=".tmp", encoding="utf-8")
    json.dump(pool, tmp, ensure_ascii=False)
    tmp.close()
    os.replace(tmp.name, pool_p)
    print(f"OK added={added} promoted={updated} total={len(pool['items'])} batches={len(batches)} skipread={dup}")

if __name__ == "__main__":
    main()
