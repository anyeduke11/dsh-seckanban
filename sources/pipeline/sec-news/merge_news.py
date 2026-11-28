#!/usr/bin/env python3
"""Apply agent classification / manual items into the 安全资讯 data file.

Increments file shape:
  {
    "updates": [{"id": "n...", "category": "威胁情报", "heat": 4,
                 "advice": {"protect": "...", "detect": "...", "respond": "..."}}],
    "add":     [{"title": "...", "url": "...", "date": "YYYY-MM-DD",
                 "source": "...", "snippet": "...", "category": "...", "heat": 3,
                 "advice": null}]
  }
Usage: python3 merge_news.py --data /abs/sec_news.json --increments /abs/inc.json
Exit: 0 ok, 1 bad args, 2 data corrupt. Updates never fabricate: category must be
one of the six labels; heat int 0-5; advice only allowed when heat>=4.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

CATEGORIES = {"合规监管", "漏洞情报", "威胁情报", "技术攻防", "运营应急", "行业动态", ""}
AI_CATEGORIES = {"模型发布", "产品应用", "研究论文", "公司动态", "行业投融资", "政策监管", "开源工具", "观点评论", ""}
WS = re.compile(r"\s+")


def item_id(url):
    return "n" + hashlib.sha1((url or "").encode("utf8")).hexdigest()[:15]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--increments", required=True)
    args = ap.parse_args()

    p = Path(args.data)
    try:
        doc = json.loads(p.read_text(encoding="utf8"))
        assert isinstance(doc.get("items"), list)
    except Exception as e:  # noqa: BLE001
        print(f"SELFCHECK_FAILED data file unusable: {e}", file=sys.stderr)
        sys.exit(2)
    inc = json.loads(Path(args.increments).read_text(encoding="utf8"))
    index = {it.get("id"): it for it in doc["items"] if it.get("id")}
    allowed = AI_CATEGORIES if "ai_news" in p.name else CATEGORIES

    run = datetime.now(timezone(timedelta(hours=8)))
    today = run.strftime("%Y-%m-%d")
    upd = addn = rej = 0
    for u in inc.get("updates") or []:
        it = index.get(u.get("id"))
        if not it:
            rej += 1
            continue
        cat = u.get("category", it.get("category", ""))
        if cat not in allowed:
            rej += 1
            continue
        heat = u.get("heat", it.get("heat", 0))
        try:
            heat = max(0, min(5, int(heat)))
        except (TypeError, ValueError):
            heat = it.get("heat", 0)
        advice = u.get("advice", it.get("advice"))
        if advice is not None:
            if not isinstance(advice, dict) or heat < 4:
                advice = None
            else:
                advice = {k: WS.sub(" ", str(advice.get(k) or ""))[:160] for k in ("protect", "detect", "respond")}
                advice = advice if any(advice.values()) else None
        it["category"] = cat
        it["heat"] = heat
        if advice is not None or not it.get("advice"):
            it["advice"] = advice
        it["classified"] = today
        upd += 1
    for a in inc.get("add") or []:
        url = (a.get("url") or "").strip()
        if not url or not (a.get("title") or "").strip():
            rej += 1
            continue
        iid = a.get("id") or item_id(url)
        if iid in index:
            continue
        cat = a.get("category", "") if a.get("category", "") in allowed else ""
        item = {
            "id": iid,
            "title": WS.sub(" ", a["title"])[:200],
            "url": url,
            "date": a.get("date") or today,
            "source": a.get("source") or "手动",
            "snippet": WS.sub(" ", a.get("snippet") or "")[:200],
            "category": cat,
            "heat": max(0, min(5, int(a.get("heat") or 0))),
            "advice": a.get("advice") if isinstance(a.get("advice"), dict) and int(a.get("heat") or 0) >= 4 else None,
            "first_seen": today,
            "classified": today if cat else None,
        }
        doc["items"].append(item)
        index[iid] = item
        addn += 1

    doc["meta"]["updated"] = doc["meta"].get("updated") or today
    doc["meta"]["last_merge"] = run.isoformat()
    ids = {it["id"] for it in doc["items"]}
    assert len(ids) == len(doc["items"]), "SELFCHECK duplicate ids"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    tmp.replace(p)
    print(f"OK updates={upd} adds={addn} rejected={rej} total={len(doc['items'])}")


if __name__ == "__main__":
    sys.exit(main())
