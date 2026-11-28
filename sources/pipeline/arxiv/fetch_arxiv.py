#!/usr/bin/env python3
"""arXiv security papers collector for SecKanban.

Stdlib only. Fetches saved topic queries from the arXiv Atom API, upserts into
the source data file, prunes by window, prints a one-line summary.

Usage:
  python3 fetch_arxiv.py --data /abs/path/arxiv.json [--window-days 180] [--max 1500] [--dry]
Exit codes: 0 ok (even with partial query failures), 2 data file corrupt.
"""
import argparse
import json
import re
import sys
import time
import urllib.request
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ATOM = "{http://www.w3.org/2005/Atom}"
ARX = "{http://arxiv.org/schemas/atom}"
UA = "SecKanban/0.1 (personal intel kanban; contact: local)"

# topic label -> arXiv API search_query. First entry is the net; the rest are
# keyword lanes that also pull cross-category (cs.AI/cs.CL/cs.SE) papers.
QUERIES = [
    ("网络安全", 'cat:cs.CR'),
    ("AI安全", '(all:"LLM security" OR all:"adversarial example" OR all:"adversarial attack" OR all:"model extraction" OR all:"prompt injection" OR all:"jailbreak" OR all:"ML safety") AND (cat:cs.CR OR cat:cs.AI OR cat:cs.CL OR cat:cs.LG)'),
    ("渗透测试", '(all:"penetration testing" OR all:"vulnerability discovery" OR all:"fuzzing" OR all:"exploit") AND (cat:cs.CR OR cat:cs.SE)'),
    ("攻击演练", '(all:"red team" OR all:"attack surface" OR all:"APT" OR all:"intrusion emulation" OR all:"cyber range") AND cat:cs.CR'),
    ("应急响应", '(all:"incident response" OR all:"digital forensics" OR all:"malware analysis" OR all:"ransomware") AND (cat:cs.CR OR cat:cs.SE)'),
    ("安全运营", '(all:"SOC" OR all:"SIEM" OR all:"intrusion detection" OR all:"anomaly detection" OR all:"log analysis" OR all:"threat hunting") AND cat:cs.CR'),
    ("安全架构", '(all:"security architecture" OR all:"zero trust" OR all:"access control" OR all:"PKI" OR all:"secure protocol design") AND cat:cs.CR'),
    ("安全体系", '(all:"security governance" OR all:"compliance" OR all:"risk assessment" OR all:"security framework" OR all:"ISO 27001") AND cat:cs.CR'),
    ("信息安全", '(all:"privacy" OR all:"cryptographic protocol" OR all:"data leakage" OR all:"de-anonymization") AND (cat:cs.CR OR cat:cs.CY)'),
]

TOPIC_KEYWORDS = {
    "AI安全": ["llm", "gpt", "adversarial", "jailbreak", "prompt injection", "machine learning security", "model security", "neural"],
    "渗透测试": ["penetration test", "fuzz", "exploit", "vulnerability discovery", "reverse engineering"],
    "攻击演练": ["red team", "apt", "attack emulation", "cyber range", "kill chain"],
    "应急响应": ["incident response", "forensic", "malware", "ransomware"],
    "安全运营": ["siem", "soc", "intrusion detection", "anomaly detection", "threat hunt", "log"],
    "安全架构": ["zero trust", "architecture", "access control", "pki", "protocol design"],
    "安全体系": ["governance", "compliance", "risk assessment", "framework", "iso 27", "nist"],
    "信息安全": ["privacy", "cryptograph", "anonymi", "data leak"],
}


def fetch(query, max_results=80, retries=2):
    url = ("https://export.arxiv.org/api/query?search_query="
           + urllib.parse.quote(query)
           + f"&start=0&max_results={max_results}&sortBy=submittedDate&sortOrder=descending")
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i >= retries:
                raise RuntimeError(f"query failed after retries: {query[:40]}... :: {e}") from e
            time.sleep(4 * (i + 1))
    return None


def norm_date(s):
    if not s:
        return ""
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    out = []
    for e in root.findall(ATOM + "entry"):
        idu = (e.findtext(ATOM + "id") or "").strip()
        m = re.search(r"abs/([^v]+(?:\.\d+)?)(v\d+)?$", idu)
        aid = m.group(1) if m else idu.rsplit("/", 1)[-1]
        aid = re.sub(r"v\d+$", "", aid)
        title = re.sub(r"\s+", " ", e.findtext(ATOM + "title") or "").strip()
        abstract = re.sub(r"\s+", " ", e.findtext(ATOM + "abstract") or "").strip()
        published = norm_date(e.findtext(ATOM + "published") or "")
        authors = [(a.findtext(ATOM + "name") or "").strip() for a in e.findall(ATOM + "author")]
        authors = [a for a in authors if a]
        prim = e.find(ARX + "primary_category")
        cats = [c.get("term") for c in e.findall(ATOM + "category") if c.get("term")]
        pdf = ""
        for ln in e.findall(ATOM + "link"):
            if ln.get("title") == "pdf":
                pdf = ln.get("href") or ""
        out.append({
            "id": aid,
            "title": title,
            "date": published,
            "authors": ("、".join(authors[:4]) + (" 等" if len(authors) > 4 else "")) if authors else "",
            "abstract": abstract[:600],
            "link": f"https://arxiv.org/abs/{aid}",
            "pdf": pdf or f"https://arxiv.org/pdf/{aid}",
            "primary_cat": (prim.get("term") if prim is not None and prim.get("term") else (cats[0] if cats else "")),
            "categories": cats[:6],
        })
    return out


def autotag(item):
    text = (item["title"] + " " + item["abstract"]).lower()
    tags = set(item.get("topics") or [])
    for topic, kws in TOPIC_KEYWORDS.items():
        if any(k in text for k in kws):
            tags.add(topic)
    if not tags:
        tags.add("网络安全")
    item["topics"] = sorted(tags)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--window-days", type=int, default=180)
    ap.add_argument("--max", type=int, default=1500)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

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

    index = {it["id"]: it for it in doc["items"] if isinstance(it, dict) and it.get("id")}
    run = datetime.now(timezone(timedelta(hours=8)))
    today = run.strftime("%Y-%m-%d")
    added = updated = fails = 0
    failed_queries = []
    for topic, q in QUERIES:
        try:
            entries = parse(fetch(q))
        except Exception as e:  # noqa: BLE001
            fails += 1
            failed_queries.append(f"{topic}: {e}")
            print(f"[warn] {topic}: {e}", file=sys.stderr)
            continue
        for it in entries:
            it["topics_seen"] = [topic]
            autotag(it)
            it["first_seen"] = it.get("first_seen") or today
            old = index.get(it["id"])
            if old:
                old["topics"] = sorted(set(old.get("topics", [])) | set(it["topics"]))
                if not old.get("abstract") and it.get("abstract"):
                    old["abstract"] = it["abstract"]
                updated += 1
            else:
                index[it["id"]] = it
                doc["items"].append(it)
                added += 1
        time.sleep(3)  # arXiv API etiquette

    cutoff = (run - timedelta(days=args.window_days)).strftime("%Y-%m-%d")
    doc["items"] = sorted(
        [it for it in doc["items"] if (it.get("date") or it.get("first_seen") or "") >= cutoff],
        key=lambda x: (x.get("date") or "", x.get("id") or ""), reverse=True)[: args.max]
    ids = {it["id"] for it in doc["items"]}
    doc["meta"] = {
        "updated": today, "last_run": run.isoformat(),
        "window_days": args.window_days, "total": len(doc["items"]),
        "queries_ok": len(QUERIES) - fails, "queries_failed": fails,
        "failed_detail": failed_queries[:8],
    }
    assert len(ids) == len(doc["items"]), "SELFCHECK duplicate ids after prune"
    if not args.dry:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
        tmp.replace(p)
    print(f"OK added={added} updated={updated} total={len(doc['items'])} query_fails={fails}")


if __name__ == "__main__":
    main()
