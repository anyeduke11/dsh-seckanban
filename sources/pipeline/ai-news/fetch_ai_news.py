#!/usr/bin/env python3
"""AI 前沿资讯采集器（SecKanban · ai-news 源）。

复用 sec-news 的解析内核（RSS/Atom/JSON-API/HTML 适配器），但维护独立的数据文件、
独立的资讯源清单（sources/feeds/ai-news.json）与独立的分类口径。

用法:
  python3 fetch_ai_news.py --feeds /abs/feeds/ai-news.json --data /abs/ai_news.json
                           [--window-days 14] [--max 3000]
退出码: 0 成功（单源失败可容忍）, 2 数据文件损坏（拒绝覆盖）
"""
import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sec-news"))
import fetch_news as core  # noqa: E402  (共享适配器与解析函数)

RAW_CATS = "模型发布|产品应用|研究论文|公司动态|行业投融资|政策监管|开源工具|观点评论"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feeds", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--window-days", type=int, default=14)
    ap.add_argument("--max", type=int, default=3000)
    args = ap.parse_args()

    feeds = json.loads(Path(args.feeds).read_text(encoding="utf8"))
    if isinstance(feeds, dict):
        feeds = feeds.get("feeds") or []
    feeds = [f for f in feeds if f.get("enabled", True) and f.get("url")]

    p = Path(args.data)
    if p.exists():
        try:
            doc = json.loads(p.read_text(encoding="utf8"))
            assert isinstance(doc.get("items"), list)
        except Exception as e:  # noqa: BLE001
            print(f"SELFCHECK_FAILED corrupt data file, refusing to overwrite: {e}", file=sys.stderr)
            sys.exit(2)
    else:
        doc = {"meta": {}, "items": []}

    run = datetime.now(timezone(timedelta(hours=8)))
    today = run.strftime("%Y-%m-%d")
    index = {it.get("id"): it for it in doc["items"] if it.get("id")}
    added = feeds_ok = 0
    failed = []
    for f in feeds:
        try:
            rows = core.fetch_feed_any(f)
            for it in rows:
                if not it.get("url") or not it.get("title"):
                    continue
                it["id"] = core.item_id(it["url"])
                old = index.get(it["id"])
                if old:
                    old["date"] = old.get("date") or it["date"]
                    continue
                it["category"] = ""      # agent 填：见 RAW_CATS
                it["heat"] = 0
                it["first_seen"] = today
                doc["items"].append(it)
                index[it["id"]] = it
                added += 1
            feeds_ok += 1
        except Exception as e:  # noqa: BLE001
            failed.append(f'{f["name"]}: {type(e).__name__} {str(e)[:80]}')
        time.sleep(1)

    cutoff = (run - timedelta(days=args.window_days)).strftime("%Y-%m-%d")
    doc["items"] = sorted(
        [it for it in doc["items"] if (it.get("date") or it.get("first_seen") or "") >= cutoff],
        key=lambda x: (x.get("date") or "", x.get("title") or ""), reverse=True)[: args.max]
    pending = [it["id"] for it in doc["items"]
               if not it.get("category") and (it.get("date") or it.get("first_seen") or "") >= (run - timedelta(days=2)).strftime("%Y-%m-%d")]
    # 当日计数（供看板趋势与"今日新增"KPI 使用）
    per_day = {}
    for it in doc["items"]:
        d = it.get("date") or ""
        if d:
            per_day[d] = per_day.get(d, 0) + 1
    meta = doc["meta"]
    meta.update({
        "last_run": run.isoformat(), "last_attempt": today,
        "feeds_ok": feeds_ok, "feeds_failed": failed,
        "total": len(doc["items"]), "today_count": per_day.get(today, 0),
        "pending_unclassified": pending[:100],
    })
    if added:
        meta["updated"] = today
    ids = {it["id"] for it in doc["items"]}
    assert len(ids) == len(doc["items"]), "SELFCHECK duplicate ids after prune"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    tmp.replace(p)
    print(f"OK added={added} total={len(doc['items'])} today={meta['today_count']} feeds_ok={feeds_ok}/{len(feeds)} unclassified={len(pending)}")
    if failed:
        print("FAILED_FEEDS:", "; ".join(failed))


if __name__ == "__main__":
    main()
