#!/usr/bin/env python3
"""
official_feeds.py — 把官方信源固化成 vul-ti 管线（v1.3.0）。

三个子命令，可日常串跑，也可单独补数：

  kev            拉 CISA KEV 官方目录，合并进 DATA.kev 并给命中的 vulns 打 kev=true
  nvd            （默认）按披露日期窗口拉 NVD 2.0 新增，补成 vulns 记录
  vulnrichment   按 CVE id 拉 CISA Vulnrichment（CWE / SSVC 在野利用状态 / 厂商产品）

设计：
  - 全部幂等：按 CVE id / 组合键去重，重复跑不会产生重复记录
  - 默认先备份 `<data>.bak_<子命令>_<ts>`，原子写回
  - 网络失败只降级该信源，不中断其它步骤；缺失字段留空由看板显示 -

用法：
  python3 official_feeds.py kev        --data data.json
  python3 official_feeds.py nvd        --data data.json [--since 2026-11-20] [--until 2026-11-21]
  python3 official_feeds.py vulnrichment --data data.json [--ids CVE-2026-1,CVE-2026-2] [--limit 40]
  python3 official_feeds.py all        --data data.json      # kev + nvd + 限量 vulnrichment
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
from datetime import datetime, timedelta, timezone

UA = "SecKanban-vul-ti/1.3 (+local dashboard pipeline)"
NVD_API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV_JSON = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
GH_API = "https://api.github.com/repos/cisagov/vulnrichment/contents"

SEV_MAP = {"CRITICAL": "严重", "HIGH": "高危", "MEDIUM": "中危", "LOW": "低危", "NONE": "信息"}
BAD_CVSS = {"", "--", "-", "0", "0.0", "N/A", "n/a", "None", "null"}


def http_json(url, retries=4, timeout=35, accept="application/json"):
    last = "unknown"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            return True, json.loads(raw.decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last = "HTTP %d" % e.code
            if e.code == 404:
                return True, None
            if e.code in (403, 429) or e.code >= 500:
                time.sleep(min(60, 6 * (2 ** attempt)))
                continue
            return False, last
        except Exception as e:
            last = str(e)[:100]
            time.sleep(min(30, 3 * (2 ** attempt)))
    return False, last


def load(data_path):
    try:
        blob = json.load(open(data_path, encoding="utf-8"))
        if not isinstance(blob.get("DATA"), dict):
            raise ValueError("缺少 DATA")
        return blob
    except Exception as e:
        print("[FAIL] data.json 无法解析：%s" % e, file=sys.stderr)
        sys.exit(3)


def save(data_path, blob, tag):
    bak = data_path + ".bak_%s_%s" % (tag, datetime.now().strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(data_path, bak)
    tmp = data_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(blob, f, ensure_ascii=False)
    os.replace(tmp, data_path)
    print("  backup ->", os.path.basename(bak))


def nvd_cvss(cve):
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
        for m in (cve.get("metrics") or {}).get(key) or []:
            data = m.get("cvssData") or {}
            s = data.get("baseScore")
            if s is not None:
                sev = data.get("baseSeverity") or m.get("baseSeverity") or ""
                return "%.1f" % float(s), SEV_MAP.get(str(sev).upper(), "")
    return "", ""


def nvd_cwe(cve):
    for w in cve.get("weaknesses") or []:
        for d in w.get("description") or []:
            v = str(d.get("value") or "")
            if v.startswith("CWE-"):
                return v
    return ""


def nvd_desc(cve):
    for d in cve.get("descriptions") or []:
        if d.get("lang") == "en":
            return str(d.get("value") or "")[:600]
    return ""


def nvd_type(cve):
    """从 CWE 推一个中文漏洞类型简述（看板 'type' 列用）。"""
    cwe = nvd_cwe(cve)
    table = {
        "CWE-79": "跨站脚本 XSS", "CWE-89": "SQL 注入", "CWE-78": "命令注入",
        "CWE-77": "命令注入", "CWE-94": "代码注入", "CWE-502": "反序列化",
        "CWE-119": "内存越界", "CWE-787": "内存越界", "CWE-125": "越界读取",
        "CWE-416": "释放后重用", "CWE-476": "空指针解引用", "CWE-434": "任意文件上传",
        "CWE-22": "路径穿越", "CWE-352": "CSRF", "CWE-287": "身份认证绕过",
        "CWE-306": "认证缺失", "CWE-798": "硬编码凭证", "CWE-918": "SSRF",
        "CWE-611": "XXE", "CWE-284": "访问控制缺陷", "CWE-863": "权限校验错误",
        "CWE-120": "缓冲区溢出", "CWE-121": "栈溢出", "CWE-190": "整数溢出",
        "CWE-400": "资源耗尽", "CWE-200": "信息泄露", "CWE-532": "日志信息泄露",
        "CWE-1321": "原型污染", "CWE-1333": "正则 DoS", "CWE-843": "类型混淆",
    }
    return table.get(cwe, cwe.replace("CWE-", "CWE-") if cwe else "未分类")


def cmd_kev(data_path):
    print("[kev] 拉取 CISA KEV 目录 ...")
    ok, payload = http_json(KEV_JSON, retries=3, timeout=60)
    if not ok or not isinstance(payload, dict):
        print("[kev][warn] 拉取失败：%s" % payload, file=sys.stderr)
        return 1
    catalog = payload.get("vulnerabilities") or []
    print("  官方条目 %d" % len(catalog))
    blob = load(data_path)
    D = blob["DATA"]
    vulns = D.setdefault("vulns", [])
    kev_list = D.setdefault("kev", [])
    by_cve = {}
    for r in kev_list:
        k = str(r.get("cve") or "").strip().upper()
        if k:
            by_cve[k] = r
    vuln_by_id = {}
    for r in vulns:
        vuln_by_id.setdefault(str(r.get("id") or "").strip().upper(), []).append(r)

    today = datetime.now(timezone.utc).date()
    added = updated = flagged = 0
    for v in catalog:
        cve = str(v.get("cveID") or "").strip().upper()
        if not cve:
            continue
        due = str(v.get("dueDate") or "")[:10]
        try:
            days = (datetime.strptime(due, "%Y-%m-%d").date() - today).days
        except Exception:
            days = None
        rec = {
            "cve": cve,
            "prod": "%s %s" % (v.get("vendorProject") or "", v.get("product") or ""),
            "sev": "严重",
            "cvss": "",
            "days": days if days is not None else "-",
            "note": str(v.get("knownRansomwareCampaignUse") or "") and
                    ("勒索团伙利用" if v.get("knownRansomwareCampaignUse") == "Known" else "在野利用"),
            "src": "CISA KEV",
            "name": str(v.get("vulnerabilityName") or ""),
            "dateAdded": str(v.get("dateAdded") or "")[:10],
        }
        if cve in by_cve:
            old = by_cve[cve]
            for k in ("prod", "days", "note", "name", "dateAdded"):
                if rec.get(k) not in (None, "", "-") and old.get(k) != rec[k]:
                    old[k] = rec[k]
            updated += 1
        else:
            by_cve[cve] = rec
            kev_list.append(rec)
            added += 1
        for r in vuln_by_id.get(cve, []):
            if not r.get("kev"):
                r["kev"] = True
                flagged += 1
    D["kev"] = kev_list
    save(data_path, blob, "kev")
    print("  KEV 新增 %d / 更新 %d / 标记漏洞 %d，池内合计 %d" % (added, updated, flagged, len(kev_list)))
    return 0


def cmd_nvd(data_path, since=None, until=None, max_window_days=120):
    today = datetime.now(timezone.utc).date()
    until_d = datetime.strptime(until, "%Y-%m-%d").date() if until else today
    since_d = datetime.strptime(since, "%Y-%m-%d").date() if since else (until_d - timedelta(days=1))
    if since_d > until_d:
        print("[nvd][warn] since 晚于 until，未执行", file=sys.stderr)
        return 1
    if (until_d - since_d).days > max_window_days:
        print("[nvd][warn] 窗口超过 %d 天，请分段跑" % max_window_days, file=sys.stderr)
        return 1
    blob = load(data_path)
    D = blob["DATA"]
    vulns = D.setdefault("vulns", [])
    known = {str(r.get("id") or "").strip().upper() for r in vulns}
    meta = D.setdefault("itemMeta", {})

    print("[nvd] 窗口 %s ~ %s" % (since_d, until_d))
    added = enr = 0
    start = 0
    while True:
        q = urllib.parse.urlencode({
            "pubStartDate": since_d.strftime("%Y-%m-%dT00:00:00.000") + "Z",
            "pubEndDate": until_d.strftime("%Y-%m-%dT23:59:59.999") + "Z",
            "startIndex": start,
            "resultsPerPage": 2000,
        })
        ok, payload = http_json(NVD_API + "?" + q, retries=4, timeout=60)
        if not ok or not isinstance(payload, dict):
            print("[nvd][warn] 拉取失败：%s" % payload, file=sys.stderr)
            break
        items = payload.get("vulnerabilities") or []
        total = int(payload.get("totalResults") or 0)
        for item in items:
            cve = item.get("cve") or {}
            cid = str(cve.get("id") or "").strip().upper()
            if not cid:
                continue
            pub = str(cve.get("published") or "")[:10]
            cvss, sev = nvd_cvss(cve)
            if cid in known:
                # 已存在：只补缺字段，不覆盖人工核实内容
                for r in vulns:
                    if str(r.get("id") or "").strip().upper() != cid:
                        continue
                    if cvss and str(r.get("cvss") or "").strip() in BAD_CVSS:
                        r["cvss"] = cvss
                        enr += 1
                    if sev and not str(r.get("sev") or "").strip():
                        r["sev"] = sev
                    if pub and not str(r.get("md") or "").strip():
                        r["md"] = pub
                continue
            product = ""
            for cfg in (cve.get("configurations") or []):
                for node in cfg.get("nodes") or []:
                    for m in node.get("cpeMatch") or []:
                        crit = str(m.get("criteria") or "").split(":")
                        if len(crit) > 4:
                            product = crit[3].replace("_", " ")
                            break
                    if product:
                        break
                if product:
                    break
            rec = {
                "id": cid,
                "name": str(cve.get("cisaVulnerabilityName") or cve.get("sourceIdentifier") or cid),
                "type": nvd_type(cve),
                "cvss": cvss,
                "sev": sev,
                "kev": bool(cve.get("cisaExploitAdd")),
                "prod": product or "-",
                "md": pub,
                "src": "NVD",
                "summary": nvd_desc(cve) or "",
                "published": pub,
                "cwe": nvd_cwe(cve),
                "refs": [str(x.get("url")) for x in (cve.get("references") or []) if x.get("url")][:6],
            }
            vulns.append(rec)
            known.add(cid)
            if pub:
                meta["v:" + cid] = {"d": pub, "s": "NVD 披露", "nvd": True}
            added += 1
        start += len(items)
        if start >= total or not items:
            break
        time.sleep(6.2)
    save(data_path, blob, "nvd")
    print("  NVD 新增 %d / 补全 %d，库内漏洞 %d" % (added, enr, len(vulns)))
    return 0


def vpath(cve):
    """CVE-2026-129448 -> 2026/129xxx/CVE-2026-129448.json"""
    parts = cve.split("-")
    if len(parts) != 3:
        return None
    year, num = parts[1], parts[2]
    if not num.isdigit():
        return None
    bucket = str(int(num) // 1000) + "xxx"
    return "%s/%s/%s.json" % (year, bucket, cve)


def cmd_vulnrichment(data_path, ids=None, limit=40):
    blob = load(data_path)
    D = blob["DATA"]
    vulns = D["vulns"]
    if not ids:
        cand = [str(r.get("id") or "").strip().upper() for r in vulns
                if str(r.get("id") or "").startswith("CVE-") and not r.get("ssvc")]
        ids = sorted(set(cand))[:limit]
    ids = [i.strip().upper() for i in ids if i.strip()]
    print("[vulnrichment] 待处理 %d 条" % len(ids))
    by_id = {}
    for r in vulns:
        by_id.setdefault(str(r.get("id") or "").strip().upper(), []).append(r)
    hit = 0
    for cve in ids:
        p = vpath(cve)
        if not p:
            continue
        ok, doc = http_json("%s/%s" % (GH_API, p), retries=3,
                            accept="application/vnd.github.raw")
        if not ok or not isinstance(doc, dict):
            time.sleep(1.2)
            continue
        hit += 1
        cwe = ""
        ssvc = {}
        vendor = product = ""
        for adp in (doc.get("containers") or {}).get("adp") or []:
            for m in adp.get("metrics") or []:
                other = m.get("other") or {}
                if other.get("type") == "ssvc":
                    for opt in (other.get("content") or {}).get("options") or []:
                        for k, v in opt.items():
                            ssvc[k] = v
            for pt in adp.get("problemTypes") or []:
                for d in pt.get("descriptions") or []:
                    v = str(d.get("cweId") or d.get("description") or "")
                    if v.startswith("CWE-"):
                        cwe = v
        for a in (doc.get("containers") or {}).get("cna", {}).get("affected") or []:
            vendor = str(a.get("vendor") or "")[:40]
            product = str(a.get("product") or "")[:40]
            break
        for r in by_id.get(cve, []):
            if cwe and not r.get("cwe"):
                r["cwe"] = cwe
            if ssvc:
                r["ssvc"] = {"exploitation": ssvc.get("Exploitation") or "",
                             "automatable": ssvc.get("Automatable") or "",
                             "impact": ssvc.get("Technical Impact") or ""}
                if ssvc.get("Exploitation") in ("active", "poc"):
                    r["exploited"] = True
            if product and str(r.get("prod") or "").strip() in ("", "-"):
                r["prod"] = ("%s %s" % (vendor, product)).strip()
        time.sleep(1.2)
    save(data_path, blob, "vulnrichment")
    print("  Vulnrichment 命中 %d / 请求 %d" % (hit, len(ids)))
    return 0


def main():
    ap = argparse.ArgumentParser(description="官方信源管线（CISA KEV / NVD / CISA Vulnrichment）")
    ap.add_argument("cmd", choices=["kev", "nvd", "vulnrichment", "all"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--since", help="NVD 窗口起（YYYY-MM-DD）")
    ap.add_argument("--until", help="NVD 窗口止（YYYY-MM-DD）")
    ap.add_argument("--ids", help="vulnrichment 指定 CVE，逗号分隔")
    ap.add_argument("--limit", type=int, default=40, help="vulnrichment 单轮上限，默认 40")
    args = ap.parse_args()
    data_path = os.path.abspath(args.data)

    rc = 0
    if args.cmd in ("kev", "all"):
        rc |= cmd_kev(data_path)
    if args.cmd in ("nvd", "all"):
        rc |= cmd_nvd(data_path, args.since, args.until)
    if args.cmd == "vulnrichment":
        rc |= cmd_vulnrichment(data_path, (args.ids or "").split(",") if args.ids else None, args.limit)
    elif args.cmd == "all":
        rc |= cmd_vulnrichment(data_path, None, min(args.limit, 20))
    return rc


if __name__ == "__main__":
    sys.exit(main())