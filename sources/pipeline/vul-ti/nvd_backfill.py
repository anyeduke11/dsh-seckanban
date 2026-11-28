#!/usr/bin/env python3
"""
nvd_backfill.py — 用 NVD 2.0 API 回填漏洞情报的真实披露日期与官方字段（v1.3.0 批量版）。

两种取数方式：
  批量（默认，快）：按披露日期切成 90 天窗口翻页拉全量，再在本地按 CVE id 匹配。
                   每页 2000 条，一年约 4 个窗口，几十次请求即可回填全库。
  逐条（--single）：?cveId= 单查。慢（无 key 时限速 5 req/30s，3000 条约 5 小时），
                   仅用于补几条漏网的。

回填目标（只补缺，不覆盖人工核实内容）：
  published 真实披露日 YYYY-MM-DD（回填后「漏洞情报趋势」折线才成立）
  cvss      官方 baseScore（当原值为空、--、0、N/A 时才写）
  cwe       缺失才写      desc 官方英文描述，缺失才写      refs 官方引用，缺失才写
  kev       命中 CISA KEV 时置 true（只升不降）

用法：
  python3 nvd_backfill.py --data data.json                 # 批量，自动取需要的年份
  python3 nvd_backfill.py --data data.json --years 2026    # 只扫这些年份
  python3 nvd_backfill.py --data data.json --single --limit 50
  python3 nvd_backfill.py --data data.json --dry-run

退出码：0 完成；3 data.json 损坏；4 全部未命中（疑似网络/限流）。
"""

import argparse
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

NVD_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV_JSON = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
UA = "SecKanban-vul-ti/1.3 (+local dashboard backfill)"
BAD_CVSS = {"", "--", "-", "0", "0.0", "N/A", "n/a", "None", "null"}
SEV_MAP = {"CRITICAL": "严重", "HIGH": "高危", "MEDIUM": "中危", "LOW": "低危", "NONE": "信息"}
PAGE = 2000


def http_json(url, retries=4, timeout=60):
    last = "unknown"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return True, json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last = "HTTP %d" % e.code
            if e.code == 404:
                return True, None
            time.sleep(min(60, 6 * (2 ** attempt)))
        except Exception as e:
            last = str(e)[:100]
            time.sleep(min(45, 4 * (2 ** attempt)))
    return False, last


def pick_cvss(cve):
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        for m in (cve.get("metrics") or {}).get(key) or []:
            d = m.get("cvssData") or {}
            s = d.get("baseScore")
            if s is not None:
                sev = d.get("baseSeverity") or m.get("baseSeverity") or ""
                return ("%.1f" % float(s)), SEV_MAP.get(str(sev).upper(), "")
    return None, None


def pick_cwe(cve):
    for w in cve.get("weaknesses") or []:
        for d in w.get("description") or []:
            v = str(d.get("value") or "")
            if v.startswith("CWE-"):
                return v
    return None


def pick_desc(cve):
    for d in cve.get("descriptions") or []:
        if d.get("lang") == "en":
            return str(d.get("value") or "")[:1200]
    return None


def load_kev_set():
    ok, payload = http_json(KEV_JSON, retries=2, timeout=60)
    if not ok or not isinstance(payload, dict):
        print("[warn] CISA KEV 拉取失败，KEV 只依赖 NVD 自带的 cisaExploitAdd", file=sys.stderr)
        return set()
    out = {str(v.get("cveID") or "").upper() for v in payload.get("vulnerabilities") or [] if v.get("cveID")}
    print("[ok] CISA KEV %d 条" % len(out))
    return out


def main():
    ap = argparse.ArgumentParser(description="NVD 回填披露日期与官方字段")
    ap.add_argument("--data", required=True)
    ap.add_argument("--years", help="只扫这些 CVE 年份，逗号分隔，默认自动取库里缺失的年份")
    ap.add_argument("--single", action="store_true", help="改用逐条 ?cveId= 模式（慢）")
    ap.add_argument("--limit", type=int, default=0, help="--single 模式最多处理条数")
    ap.add_argument("--sleep", type=float, default=6.2, help="请求间隔秒数，默认 6.2（无 key 的 5 req/30s 上限）")
    ap.add_argument("--window-days", type=int, default=90, help="批量模式的窗口长度（NVD 上限 120）")
    ap.add_argument("--flush-every", type=int, default=200, help="每命中多少条落盘")
    ap.add_argument("--dry-run", action="store_true", help="只拉取不写盘")
    args = ap.parse_args()

    data_path = os.path.abspath(args.data)
    try:
        blob = json.load(open(data_path, encoding="utf-8"))
        D = blob["DATA"]
        vulns = D["vulns"]
    except Exception as e:
        print("[FAIL] data.json 无法解析：%s" % e, file=sys.stderr)
        return 3

    by_id = {}
    for r in vulns:
        i = str(r.get("id") or "").strip().upper()
        if i.startswith("CVE-"):
            by_id.setdefault(i, []).append(r)

    today = date.today()
    stats = {"hits": 0, "miss": 0, "err": 0, "date": 0, "cvss": 0, "cwe": 0,
             "desc": 0, "refs": 0, "kev": 0, "pages": 0}
    kev_set = load_kev_set()
    meta = D.setdefault("itemMeta", {})

    def apply(cve, cid):
        """把一条 NVD 记录写回本地同 id 的所有副本。返回是否有任何字段被写。"""
        pub = str(cve.get("published") or "")[:10]
        score, sev = pick_cvss(cve)
        cwe, desc = pick_cwe(cve), pick_desc(cve)
        refs = [str(x.get("url")) for x in (cve.get("references") or []) if x.get("url")][:6]
        is_kev = cid in kev_set or bool(cve.get("cisaExploitAdd") or cve.get("cisaVulnerabilityName"))
        touched = False
        for r in by_id.get(cid, []):
            if pub:
                r["published"] = pub
                stats["date"] += 1
                prev = meta.get("v:" + cid) or {}
                meta["v:" + cid] = {"d": pub, "s": prev.get("s") or "NVD 回填", "nvd": True}
                touched = True
            if score and str(r.get("cvss") or "").strip() in BAD_CVSS:
                r["cvss"] = score
                stats["cvss"] += 1
            if sev and str(r.get("sev") or "").strip() in ("", "未知", "未定级"):
                r["sev"] = sev
            if cwe and not r.get("cwe"):
                r["cwe"] = cwe
                stats["cwe"] += 1
            if desc and not r.get("desc"):
                r["desc"] = desc
                stats["desc"] += 1
            if refs and not r.get("refs"):
                r["refs"] = refs
                stats["refs"] += 1
            if is_kev and not r.get("kev"):
                r["kev"] = True
                stats["kev"] += 1
                touched = True
        return touched


    def save(tag):
        if args.dry_run:
            return
        tmp = data_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(blob, f, ensure_ascii=False)
        os.replace(tmp, data_path)
        state_path = data_path + ".nvd_state.json"
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"resolved": sorted(resolved), "cursor": cursor,
                       "ts": datetime.now().isoformat(timespec="seconds")}, f, ensure_ascii=False)

    # ---- 待回填集合 ----
    want = {i for i, rs in by_id.items()
            if any(not str(r.get("published") or "").strip() for r in rs)}
    if args.years:
        years = sorted(args.years.split(","))
    else:
        years = sorted({i.split("-")[1] for i in want})
        years = [y for y in years if y.isdigit()]
    print("[plan] 缺 published 的 CVE %d 条，扫描年份 %s" % (len(want), ", ".join(years)))
    if not want:
        print("[ok] 全库已有 published，无需回填")
        return 0

    state_path = data_path + ".nvd_state.json"
    resolved, cursor = set(), {}
    if os.path.exists(state_path):
        try:
            st = json.load(open(state_path, encoding="utf-8"))
            resolved = set(st.get("resolved") or [])
            cursor = st.get("cursor") or {}
            print("[resume] 已解决 %d 条" % len(resolved))
        except Exception:
            pass
    t0 = time.time()

    if args.single:
        todo = sorted(want - resolved)
        if args.limit:
            todo = todo[: args.limit]
        print("[single] 待查 %d 条" % len(todo))
        for n, cid in enumerate(todo, 1):
            ok, payload = http_json(NVD_API + "?" + urllib.parse.urlencode({"cveId": cid}))
            if not ok:
                stats["err"] += 1
            else:
                items = (payload or {}).get("vulnerabilities") or []
                if items:
                    stats["hits"] += 1
                    apply(items[0].get("cve") or {}, cid)
                else:
                    stats["miss"] += 1
            resolved.add(cid)
            if n % args.flush_every == 0:
                save("single")
                el = time.time() - t0
                print("[%d/%d] hits=%d miss=%d err=%d  %.2f/s  ETA %.1f min"
                      % (n, len(todo), stats["hits"], stats["miss"], stats["err"],
                         n / el if el else 0, (len(todo) - n) / (n / el) / 60 if el and n else 0), flush=True)
            if n < len(todo):
                time.sleep(args.sleep)
        save("single")
        try:
            os.remove(state_path)
        except OSError:
            pass
    else:
        # 批量：按年份切窗口，翻页拉全量后本地匹配
        for year in years:
            if not year.isdigit():
                continue
            y = int(year)
            start = date(y, 1, 1)
            if str(cursor.get(year) or "") >= start.isoformat():
                nxt = datetime.strptime(cursor[year], "%Y-%m-%d").date() + timedelta(days=1)
                start = max(start, nxt)
            end_year = min(date(y, 12, 31), today)
            if start > end_year:
                print("[%s] 已扫完，跳过" % year)
                continue
            print("[%s] 扫描 %s ~ %s" % (year, start, end_year))
            win_start = start
            while win_start <= end_year:
                win_end = min(win_start + timedelta(days=args.window_days - 1), end_year)
                start_index = 0
                while True:
                    q = urllib.parse.urlencode({
                        "pubStartDate": win_start.isoformat() + "T00:00:00.000Z",
                        "pubEndDate": win_end.isoformat() + "T23:59:59.999Z",
                        "startIndex": start_index,
                        "resultsPerPage": PAGE,
                    })
                    ok, payload = http_json(NVD_API + "?" + q)
                    stats["pages"] += 1
                    if not ok or not isinstance(payload, dict):
                        print("  [warn] %s~%s 第 %d 页失败：%s" % (win_start, win_end, start_index, payload),
                              file=sys.stderr)
                        stats["err"] += 1
                        break
                    items = payload.get("vulnerabilities") or []
                    total = int(payload.get("totalResults") or 0)
                    for it in items:
                        cid = str((it.get("cve") or {}).get("id") or "").strip().upper()
                        if cid in want and cid not in resolved:
                            stats["hits"] += 1
                            apply(it.get("cve") or {}, cid)
                            resolved.add(cid)
                    start_index += len(items)
                    print("  %s~%s 页 %d：累计 %d/%d，已解决 %d/%d"
                          % (win_start, win_end, start_index, start_index, total,
                             len(resolved), len(want)), flush=True)
                    if not items or start_index >= total:
                        break
                    time.sleep(args.sleep)
                cursor[year] = win_end.isoformat()
                save("bulk")
                if len(resolved) >= len(want):
                    break
                win_start = win_end + timedelta(days=1)

    save("final")
    if not args.dry_run:
        try:
            os.remove(state_path)
        except OSError:
            pass
    print("== NVD 回填完成（%s 模式）==" % ("single" if args.single else "bulk"))
    print("  请求页/条 %d，命中 %d，未收录 %d，失败 %d，耗时 %.1f 分钟"
          % (stats["pages"], stats["hits"], stats["miss"], stats["err"], (time.time() - t0) / 60))
    print("  写入 published=%d cvss=%d cwe=%d desc=%d refs=%d kev=%d"
          % (stats["date"], stats["cvss"], stats["cwe"], stats["desc"], stats["refs"], stats["kev"]))
    print("  已解决 %d / 目标 %d" % (len(resolved), len(want)))
    if stats["hits"] == 0:
        print("[warn] 全部未命中，检查网络或 NVD 限流", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())