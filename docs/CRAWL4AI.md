# 可选依赖：crawl4ai（无 RSS 站点的 JS 渲染抓取）

SecKanban 主体只依赖 Python 标准库。当某个资讯源既没有 RSS/Atom 也没有专用适配器时，
`{{pkgDir}}/sources/pipeline/sec-news/crawl_fallback.py` 会用 **crawl4ai** 抓页面（能渲染 JS 重站点）；
没装 crawl4ai 时自动退化为 urllib + HTML 解析，仍可用。

## 安装（装进插件包内的 .venv，不动系统 Python）

```bash
cd /Users/duke/Documents/vul-ti
python3 -m venv .venv
./.venv/bin/pip install -U crawl4ai
./.venv/bin/python -m playwright install chromium
```

脚本会自动探测 `<pkg>/.venv/bin/python`；探测到就在子进程里调用 crawl4ai，否则用 urllib。

## 用法

```bash
python3 sources/pipeline/sec-news/crawl_fallback.py \
  --url https://example.com/news --source "示例站" --limit 8 --json > /tmp/crawl.json
python3 sources/pipeline/sec-news/merge_news.py \
  --data .seckanban/data/sec_news.json --increments /tmp/crawl.json
```

## 何时需要它

- 清单 `sources/feeds/*.json` 里 `enabled:true` 但抓取持续失败的源（无 RSS、403、返回 HTML）。
- 已经有专用适配器的站点（SecWiki / 安全内参 secrss / AI HOT / AGI Hunter）不需要 crawl4ai。
