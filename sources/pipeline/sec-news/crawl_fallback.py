#!/usr/bin/env python3
"""无 RSS 站点的通用抓取兜底（crawl4ai 优先，缺失时退化为 urllib+HTML 解析）。

设计意图：sources/feeds/*.json 里的源若既无 RSS 也无专用适配器，可在刷新流程中用本脚本
抓其首页/列表页，把「看起来像文章链接」的条目抽出来交给 merge_news.py 补录。

用法:
  python3 crawl_fallback.py --url https://example.com/ --source "示例站" [--limit 8] [--json]
输出:
  人类可读列表；--json 时输出 {"add":[{title,url,date,source,snippet}...]}（可直接喂 merge_news.py）
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
TAG = re.compile(r"<[^>]+>")
WS = re.compile(r"\s+")
ARTICLE_HINT = re.compile(r"/(?:article|post|p|news|archives?|share|detail|blog)/[0-9a-zA-Z_-]{2,}")
SKIP_HINT = re.compile(r"\.(?:css|js|png|jpg|jpeg|gif|svg|ico|woff2?|zip|pdf)$|/(?:tag|category|user|login|about|feed|rss)/", re.I)


PKG_DIR = Path(__file__).resolve().parents[3]
VENV_PY = PKG_DIR / ".venv" / "bin" / "python"


def has_crawl4ai():
    try:
        import crawl4ai  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        pass
    # 包内自带的 .venv（可选安装位）：<pkg>/.venv/bin/python
    if VENV_PY.exists():
        import subprocess
        try:
            r = subprocess.run([str(VENV_PY), "-c", "import crawl4ai"], capture_output=True, timeout=60)
            return r.returncode == 0
        except Exception:  # noqa: BLE001
            return False
    return False


def _crawl4ai_via_venv(url):
    """在包内 .venv 中用子进程跑 crawl4ai，结果以 JSON 回传。"""
    import subprocess
    code = (
        "import asyncio,json,sys\n"
        "from crawl4ai import AsyncWebCrawler\n"
        "async def main(url):\n"
        "    async with AsyncWebCrawler(verbose=False) as c:\n"
        "        r=await c.arun(url=url,bypass_cache=True)\n"
        "        raw=(getattr(r,'links',{}) or {})\n"
        "        pairs=[]\n"
        "        for k in ('internal','external'):\n"
        "            for l in raw.get(k,[]) or []:\n"
        "                pairs.append([l.get('href','') if isinstance(l,dict) else str(l), l.get('text','') if isinstance(l,dict) else ''])\n"
        "        links=pairs\n"
        "        print(json.dumps({'md':getattr(r,'markdown','') or '','links':links},ensure_ascii=False))\n"
        "asyncio.run(main(sys.argv[1]))\n"
    )
    env = dict(os.environ)
    # 浏览器缓存位置可能不可写（沙箱/只读 HOME），允许用环境变量指定可写目录
    env["PLAYWRIGHT_BROWSERS_PATH"] = env.get("CRAWL4AI_BROWSERS_PATH") or env.get("PLAYWRIGHT_BROWSERS_PATH") or "/tmp/pw-browsers"
    # crawl4ai 会在 HOME 下建 sqlite 缓存库；HOME 只读时改指到包内状态目录
    if not os.access(env.get("HOME", "/"), os.W_OK):
        cache_home = str(PKG_DIR / ".seckanban" / "crawl-home")
        Path(cache_home).mkdir(parents=True, exist_ok=True)
        env["HOME"] = cache_home
    r = subprocess.run([str(VENV_PY), "-c", code, url], capture_output=True, timeout=180, env=env)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or b"").decode("utf8", "replace")[:200])
    d = json.loads(r.stdout.decode("utf8", "replace"))
    return d.get("md") or "", [tuple(x) if isinstance(x, list) else (x, "") for x in (d.get("links") or []) if x]


def gather_markdown_crawl4ai(url):
    """crawl4ai 路径：返回页面 Markdown（JS 渲染站也能拿到内容）。"""
    import asyncio
    from crawl4ai import AsyncWebCrawler  # type: ignore

    async def run():
        async with AsyncWebCrawler(verbose=False) as crawler:
            res = await crawler.arun(url=url, bypass_cache=True)
            md = getattr(res, "markdown", "") or ""
            links = []
            for kind in ("internal", "external"):
                for ln in (getattr(res, "links", {}) or {}).get(kind, []) or []:
                    if isinstance(ln, dict):
                        links.append((ln.get("href") or "", ln.get("text") or ""))
                    else:
                        links.append((str(ln), ""))
            return md, [(h, t) for h, t in links if h]

    return asyncio.run(run())


def gather_html_urllib(url):
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf8", "replace")
    links = [unescape(h) for h in re.findall(r'href="(https?://[^"]+|/[^"]{2,160})"', html)]
    md = WS.sub(" ", unescape(TAG.sub("\n", html)))
    return md, links


def _norm_links(links):
    out = []
    for l in links or []:
        if isinstance(l, (tuple, list)):
            href = l[0] if len(l) > 0 else ""
            text = l[1] if len(l) > 1 else ""
            out.append((href or "", text or ""))
        else:
            out.append((str(l), ""))
    return out


def resolve_title(url, text):
    """标题优先取锚文本；缺省时抓该页 <title>；再不行才退回 slug。"""
    t = WS.sub(" ", unescape(text or "")).strip()
    if len(t) >= 4:
        return t[:200]
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read(400000).decode("utf8", "replace")
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        if m:
            tt = WS.sub(" ", unescape(TAG.sub("", m.group(1)))).strip()
            tt = re.sub(r"\s*[-_|｜]\s*(FreeBuf|安全客|安全内参|SecWiki|看雪|奇安信|嘶吼).*$", "", tt)
            if len(tt) >= 4:
                return tt[:200]
    except Exception:  # noqa: BLE001
        pass
    return ""


def build_items(url, source, links, limit):
    base = re.match(r"(https?://[^/]+)", url)
    base = base.group(1) if base else ""
    seen, out = set(), []
    for l, text in _norm_links(links):
        if l.startswith("/"):
            l = base + l
        if not l.startswith("http") or SKIP_HINT.search(l) or not ARTICLE_HINT.search(l):
            continue
        key = l.split("#")[0].split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        title = resolve_title(key, text)
        if not title:
            continue  # 宁可少录，也不要用 slug 当标题
        out.append({"title": title, "url": key, "date": "", "source": source, "snippet": ""})
        if len(out) >= limit:
            break
    day = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    for x in out:
        x["date"] = day
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    engine = "crawl4ai" if has_crawl4ai() else "urllib"
    try:
        if engine == "crawl4ai":
            try:
                md, links = gather_markdown_crawl4ai(args.url)
            except Exception:  # noqa: BLE001  (模块在但当前解释器不可用 -> 用包内 .venv)
                md, links = _crawl4ai_via_venv(args.url)
        else:
            md, links = gather_html_urllib(args.url)
    except Exception as e:  # noqa: BLE001
        print(f"[warn] {engine} failed ({type(e).__name__}: {e}); falling back to urllib", file=sys.stderr)
        engine = "urllib+fallback"
        md, links = gather_html_urllib(args.url)

    items = build_items(args.url, args.source, links, args.limit)
    if args.json:
        print(json.dumps({"add": items, "engine": engine}, ensure_ascii=False, indent=2))
    else:
        print(f"engine={engine} candidates={len(items)}")
        for x in items:
            print(f" - {x['title'][:70]}  {x['url'][:80]}")
        print("\n(markdown chars: %d — 内容预览)" % len(md))
        print(md[:600].replace("\n", " "))


if __name__ == "__main__":
    main()
