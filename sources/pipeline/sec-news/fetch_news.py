#!/usr/bin/env python3
"""RSS/Atom fetcher for the SecKanban 安全资讯 source.

Reads the user-editable feeds list, pulls every feed, upserts raw items into
the data file WITHOUT touching agent-classified fields (category/heat/advice).
Prunes by window, prints summary incl. unclassified ids for the agent to tag.

Usage:
  python3 fetch_news.py --feeds /abs/feeds.json --data /abs/sec_news.json
                        [--window-days 30] [--max 1500]
Exit: 0 ok (per-feed failures are tolerated), 2 data file corrupt.
"""
import argparse
import hashlib
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
ATOM = "{http://www.w3.org/2005/Atom}"
TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")


def norm_date(s):
    s = (s or "").strip()
    if not s:
        return ""
    m_plain = re.match(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}:\d{2})", s)
    if m_plain:
        return "-".join(m_plain.groups()[:3])
    try:
        dt = parsedate_to_datetime(s)
        return dt.strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19] + ("+0000" if s.endswith("Z") else ""), fmt.replace("%z", "+0000")).strftime("%Y-%m-%d") if fmt != "%Y-%m-%d" else s[:10]
        except ValueError:
            continue
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    return m.group(1) if m else ""


def snippet(html_text):
    t = unescape(TAG.sub(" ", html_text or ""))
    return WS.sub(" ", t).strip()[:200]


def item_id(url):
    return "n" + hashlib.sha1((url or "").encode("utf8")).hexdigest()[:15]


def fetch_feed(feed):
    req = urllib.request.Request(feed["url"], headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    root = ET.fromstring(data)
    out = []
    nodes = root.findall(".//item") or root.findall(ATOM + "entry") or root.findall(".//" + ATOM + "entry")
    for n in nodes[:30]:
        if n.tag == "item":
            title = (n.findtext("title") or "").strip()
            url = (n.findtext("link") or "").strip()
            if not url:
                g = (n.findtext("guid") or "").strip()
                if g.startswith("http"):
                    url = g
                else:
                    permalink = n.findtext("{http://purl.org/dc/elements/1.1/}identifier") or ""
                    url = permalink.strip()
            date = norm_date(n.findtext("pubDate") or n.findtext("{http://purl.org/dc/elements/1.1/}date") or "")
            body = n.findtext("description") or n.findtext("content:encoded", default="", namespaces={"content": "http://purl.org/rss/1.0/modules/content/"}) or ""
        else:
            title = WS.sub(" ", n.findtext(ATOM + "title") or "").strip()
            url = ""
            for ln in n.findall(ATOM + "link"):
                if (ln.get("rel") in (None, "alternate")) and ln.get("href"):
                    url = ln.get("href")
                    break
            date = norm_date(n.findtext(ATOM + "published") or n.findtext(ATOM + "updated") or "")
            body = n.findtext(ATOM + "summary") or n.findtext(ATOM + "content") or ""
        if not url:
            continue
        out.append({"id": item_id(url), "title": WS.sub(" ", title)[:200], "url": url, "date": date,
                    "source": feed["name"], "snippet": snippet(body)})
    return out


# ---------------------------------------------------------------- API adapters
# Feeds may declare "kind": "json" with "adapter": name for sources that ship no RSS.
# Each adapter returns a list of {title,url,date,source,snippet} raw dicts.
def _http_json(url, headers=None):
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf8"))


def adapt_secrss(feed):
    """安全内参 secrss.com — JSON list API /api/articles (20 latest)."""
    d = _http_json(feed["url"])
    rows = d.get("data") if isinstance(d, dict) else d
    if not isinstance(rows, list):
        rows = (rows or {}).get("list") or (rows or {}).get("items") or []
    out = []
    for x in (rows or []):
        if not isinstance(x, dict):
            continue
        url = x.get("url") or f"https://www.secrss.com/articles/{x.get('id') or x.get('article_id') or ''}"
        pub = x.get("published_at") or ""
        out.append({"title": (x.get("title") or "").strip(), "url": url,
                    "date": norm_date(pub) or norm_date(x.get("humansPublishedAt") or ""),
                    "source": feed["name"], "snippet": snippet(x.get("summary") or "")})
    return out


def adapt_aihot(feed):
    """AI HOT — selected/curated items API, cursor paging via page.nextCursor."""
    headers = {}
    if feed.get("user_agent"):
        headers["User-Agent"] = feed["user_agent"]
    url = feed["url"]
    out = []
    for _ in range(int(feed.get("pages", 3))):
        d = _http_json(url, headers)
        for x in d.get("items") or []:
            links = x.get("links") or {}
            uri = links.get("original") or links.get("aihot") or ""
            if not uri:
                continue
            out.append({"title": (x.get("title") or "").strip(), "url": uri,
                        "date": norm_date(x.get("publishedAt") or x.get("discoveredAt") or ""),
                        "source": feed["name"], "snippet": snippet(x.get("summary") or "")})
        nxt = (d.get("page") or {}).get("nextCursor")
        if not nxt:
            break
        sep = "&" if "?" in feed["url"] else "?"
        url = f'{feed["url"]}{sep}cursor={nxt}'
    return out


def adapt_agihunt(feed):
    """AGI Hunt 日报（无 RSS / 无公开 API）— 解析 /daily/latest：
    <li><p><strong>标题</strong> — 摘要 [<a>详情</a>] ...</p></li>
    首个「详情」外链为该条目的主链接，后续外链视为扩展来源（并入 snippet 尾部）。"""
    req = urllib.request.Request(feed["url"], headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf8", "replace")
    day = ""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", html)
    if m:
        day = "-".join(m.groups())
    out = []
    for li in re.findall(r"<li>(.*?)</li>", html, re.S)[:120]:
        tm = re.search(r"<strong>(.*?)</strong>", li, re.S)
        if not tm:
            continue
        title = snippet(tm.group(1))
        if not title:
            continue
        links = re.findall(r'href="(https?://[^"]+)"', li)
        url = unescape(links[0]).split("?")[0] if links else ""
        if not url:
            continue
        body = snippet(re.sub(r"<strong>.*?</strong>", "", li, count=1, flags=re.S))
        body = re.sub(r"\s*详情\s*", " ", body).lstrip("—–-· ").strip()
        extra = [unescape(x).split("?")[0] for x in links[1:3]]
        if extra:
            body = (body + " | 扩展: " + " ".join(extra))[:220]
        out.append({"title": title[:200], "url": url, "date": day, "source": feed["name"], "snippet": body[:200]})
    return out

def adapt_secwiki(feed):
    """SecWiki 安全维基（无 RSS）— 解析 /news 表格视图：日期 | 标题(外链) | 贡献者 | 点击率。
    条目链接直接指向原文（多为 mp.weixin.qq.com），date 取「添加时间」列。"""
    req = urllib.request.Request(feed["url"], headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf8", "replace")
    body = re.sub(r"<script.*?</script>", "", html, flags=re.S)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S)
    out = []
    for tr in rows:
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 2:
            continue
        day = norm_date(snippet(tds[0]))
        a = re.search(r'<a[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', tds[1], re.S)
        if not day or not a:
            continue
        title = snippet(a.group(2))
        if not title:
            continue
        out.append({"title": title[:200], "url": unescape(a.group(1)).split("#")[0],
                    "date": day, "source": feed["name"], "snippet": ""})
    return out


ADAPTERS = {"secrss": adapt_secrss, "aihot": adapt_aihot, "agihunt": adapt_agihunt, "secwiki": adapt_secwiki}


def _with_ids(rows, feed_name):
    out = []
    for it in rows or []:
        if not it.get("url") or not it.get("title"):
            continue
        it = dict(it)
        it["id"] = item_id(it["url"])
        it["source"] = it.get("source") or feed_name
        out.append(it)
    return out


def fetch_feed_any(feed):
    ad = feed.get("adapter")
    if ad:
        fn = ADAPTERS.get(ad)
        if not fn:
            raise RuntimeError(f"unknown adapter {ad}")
        return _with_ids(fn(feed), feed.get("name") or "")
    return _with_ids(fetch_feed(feed), feed.get("name") or "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feeds", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--window-days", type=int, default=30)
    ap.add_argument("--max", type=int, default=1500)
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
            _rows = fetch_feed_any(f)
            if not isinstance(_rows, list):
                raise TypeError(f"adapter returned {type(_rows).__name__}")
            for _it in _rows:
                _it.setdefault("id", item_id(_it.get("url")))
                _it.setdefault("source", f["name"])
            for it in _rows:
                old = index.get(it["id"])
                if old:
                    old["date"] = old.get("date") or it["date"]  # never downgrade raw fields
                    continue
                it["category"] = ""  # agent fills: 合规监管|漏洞情报|威胁情报|技术攻防|运营应急|行业动态
                it["heat"] = 0
                it["advice"] = None
                it["first_seen"] = today
                doc["items"].append(it)
                index[it["id"]] = it
                added += 1
            feeds_ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"[warn] {f.get('name')} failed: {type(e).__name__} {str(e)[:100]}", file=sys.stderr)
            failed.append(f'{f["name"]}: {type(e).__name__} {str(e)[:80]}')
        time.sleep(1)

    cutoff = (run - timedelta(days=args.window_days)).strftime("%Y-%m-%d")
    doc["items"] = sorted(
        [it for it in doc["items"] if (it.get("date") or it.get("first_seen") or "") >= cutoff],
        key=lambda x: (x.get("date") or "", x.get("title") or ""), reverse=True)[: args.max]
    pending = [it["id"] for it in doc["items"] if not it.get("category") and (it.get("date") or it.get("first_seen") or "") >= (run - timedelta(days=3)).strftime("%Y-%m-%d")]
    meta = doc["meta"]
    meta.update({
        "last_run": run.isoformat(), "last_attempt": today,
        "feeds_ok": feeds_ok, "feeds_failed": failed,
        "total": len(doc["items"]), "pending_unclassified": pending[:80],
    })
    if added:
        meta["updated"] = today
    ids = {it["id"] for it in doc["items"]}
    assert len(ids) == len(doc["items"]), "SELFCHECK duplicate ids after prune"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    tmp.replace(p)
    print(f"OK added={added} total={len(doc['items'])} feeds_ok={feeds_ok}/{len(feeds)} unclassified={len(pending)}")
    if failed:
        print("FAILED_FEEDS:", "; ".join(failed))


if __name__ == "__main__":
    main()
