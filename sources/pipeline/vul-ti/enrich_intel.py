#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vul-ti 情报视图增强器

在 data.json 的 DATA 上幂等计算并写入以下**可选**字段，不改动任何既有字段：
  - productTop10 : 清洗后的受影响产品 TOP10（含 count/厂商/最高危级/样例 CVE）
  - vendorTop10  : 厂商维度 TOP10
  - sourceRecords: 全情报池来源记录（域名/类型/关联条数/首末日期/类别分布）
  - itemMeta     : 每条情报的日期索引 {"d": "YYYY-MM-DD", "s": "日期依据"}
  - intelStats   : 覆盖率与生成时间等元信息

日期依据优先级（vuln）：
  published(NVD披露日) > _inc_YYYYMMDD.py(真实收录日) > SNAPSHOTS(快照首次见载日) > 无
其它情报池：正文/时间字段中的日期。

用法：
  python3 enrich_intel.py --data data.json [--workdir .] [--backup]
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime
from urllib.parse import urlparse

# ---------------------------------------------------------------- 产品清洗
JUNK_EXACT = {
    "the", "is", "through", "part", "before", "versions", "provides", "has",
    "unknown", "n/a", "na", "none", "null", "identified", "various", "multiple",
    "a", "an", "and", "or", "of", "in", "on", "for", "with", "to", "by", "from",
    "as", "at", "it", "its", "this", "that", "which", "where", "when", "been",
    "are", "was", "were", "be", "can", "may", "not", "no", "all", "any", "other",
    "networks labs identified", "vendors", "products", "software", "application",
}
JUNK_PREFIX = ("nvd 待补全", "待补全", "unknown ", "n/a")
SEV_RANK = {"超危": 6, "严重": 5, "高危": 4, "中危": 3, "低危": 2, "信息": 1}

VENDORS = [
    "Microsoft", "Oracle", "IBM", "Cisco", "SAP", "Adobe", "Fortinet", "Ivanti",
    "VMware", "Broadcom", "HPE", "Dell", "Samsung", "Apache", "Google", "Apple",
    "Linux", "WordPress", "Citrix", "Veeam", "F5", "Juniper", "Palo Alto", "Zabbix",
    "GitLab", "Atlassian", "Symantec", "Trend Micro", "Kaspersky", "Sophos",
    "Check Point", "NetApp", "Huawei", "ZTE", "PHP", "Node.js", "Python", "Ruby",
    "OpenSSL", "FFmpeg", "AVideo", "Perforce", "Vanderbilt", "BerriAI", "Fleet",
    "BISHENG", "Splunk", "Incus", "DrayTek", "ThinkPHP", "Nginx", "Debian", "Ubuntu",
    "Red Hat", "Joomla", "Drupal", "Magento", "Moodle", "Roundcube", "Exim",
    "Postfix", "OpenSSH", "Samba", "Firefox", "Chrome", "Edge", "Android",
    "Hitachi", "Fujitsu", "NVIDIA", "Intel", "AMD", "Qualcomm", "MediaTek",
    "Siemens", "Schneider Electric", "Rockwell", "Yokogawa", "Mitsubishi",
    "Tencent", "Alibaba", "Baidu", "ByteDance", "Kingsoft", "Qi-Anxin",
]

# 产品名不带厂商前缀时的别名归并
VENDOR_ALIAS = [
    ("windows", "Microsoft"), ("sharepoint", "Microsoft"), ("office", "Microsoft"),
    ("exchange", "Microsoft"), ("azure", "Microsoft"), ("active directory", "Microsoft"),
    ("sql server", "Microsoft"), (" outlook", "Microsoft"), ("microsoft", "Microsoft"),
    ("siebel", "Oracle"), ("hyperion", "Oracle"), ("weblogic", "Oracle"),
    ("websphere", "IBM"), ("lotus", "IBM"), ("notes", "IBM"),
    ("firepower", "Cisco"), ("ios xe", "Cisco"), ("asa ", "Cisco"),
    ("Magento", "Adobe"), ("coldfusion", "Adobe"),
]

VERSION_TAIL = re.compile(
    r"\s+(?:v?\d+(?:\.\d+){0,4})(?:\s*[-~—]\s*(?:v?\d+(?:\.\d+){0,4}))?\s*$", re.I
)
CONSTRAINT = re.compile(r"\s*(?:>=|<=|<|>|=|~|\^)\s*[\w.\-+]+.*$")


def clean_product(raw):
    """从 prod 原文中提取第一个可用的规范产品名；全噪声返回 None。"""
    if not raw:
        return None
    s = str(raw).strip()
    if s.lower().startswith(JUNK_PREFIX):
        return None
    # 多产品串：按中文分号/竖线/顿号/斜杠切分
    parts = re.split(r"[；;|、]|(?:\s+/\s+)", s)
    for p in parts:
        p = re.sub(r"[（(][^）)]*[）)]", "", p)          # 去括号版本说明
        p = CONSTRAINT.sub("", p)                          # 去 < 2.1.3 之类约束
        p = re.sub(r"\s+versions?\b.*$", "", p, flags=re.I)
        p = VERSION_TAIL.sub("", p)                        # 去尾部版本号
        p = re.sub(r"\s{2,}", " ", p).strip(" ,.-:;（(）)")
        if len(p) < 4 or p.lower() in JUNK_EXACT:
            continue
        if re.fullmatch(r"[\d.\-+]+", p):
            continue
        words = re.findall(r"[A-Za-z]+", p)
        if words and len(words) <= 3 and all(w.lower() in JUNK_EXACT for w in words):
            continue
        return p
    return None


def guess_vendor(product):
    low = " " + product.lower()
    for key, ven in VENDOR_ALIAS:
        if key.strip() in low:
            return ven
    for v in VENDORS:
        if low.lstrip().startswith(v.lower()):
            return v
    first = product.split()[0]
    return first if re.match(r"^[A-Za-z][\w.\-]*$", first) else "其他"


# ---------------------------------------------------------------- 来源归集
VENDOR_DOMAINS = (
    "microsoft.com", "ibm.com", "cisco.com", "adobe.com", "oracle.com", "sap.com",
    "fortinet.com", "ivanti.com", "vmware.com", "broadcom.com", "hpe.com", "dell.com",
    "samsung.com", "citrix.com", "veeam.com", "ffmpeg.org", "apache.org", "github.com",
)
AGENCY_DOMAINS = (
    "cisa.gov", "nvd.nist.gov", "nist.gov", "mitre.org", "gov.cn", "cert.org.cn",
    "cnvd.org.cn", "cnnvd.org.cn", "caict.ac.cn", "ncsc", "enisa.europa.eu",
)
EXPLOIT_DOMAINS = (
    "exploit-db.com", "gitlab.com", "rapid7.com", "projectdiscovery.io",
    "metasploit.com", "nuclei", "exploitdb", "raw.githubusercontent.com",
)
MEDIA_DOMAINS = (
    "thehackernews.com", "bleepingcomputer.com", "securityweek.com", "cvebrief.com",
    "breachnews.com", "ismalicious.com", "threataft.com", "securityaffairs",
    "therecord.media", "darkreading.com", "weixin.qq.com", "sogou.com", "buaq.net",
    "freebuf.com", "safe6sec.com", "seebug.org", "360.cn", "qianxin.com",
)


def source_of(raw):
    """返回 (key, label, type, sample_url)。"""
    if not raw:
        return ("local::未标注来源", "未标注来源", "其他", "")
    s = str(raw).strip()
    if not s or s in ("#", "—", "-"):
        return ("local::未标注来源", "未标注来源", "其他", "")
    if "://" not in s:
        label = s[:90]
        if any(k in s for k in ("TIP", "情报平台", "邮件安全网关", "本地")):
            stype = "内部/本地"
        elif any(k in s for k in ("公众号", "微信")):
            stype = "安全媒体"
        else:
            stype = "其他"
        return ("local::" + label[:70], label, stype, "")
    try:
        u = urlparse(s)
        host = (u.netloc or "").lower().split(":")[0]
    except Exception:
        host = ""
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return ("local::" + s[:70], s[:90], "其他", s)
    key_host = host
    if any(g in host for g in ("github.com", "gitlab.com", "raw.githubusercontent.com")):
        seg = [x for x in (u.path or "").split("/") if x][:2]
        if seg:
            key_host += "/" + "/".join(seg)
    if any(g in key_host for g in EXPLOIT_DOMAINS):
        stype = "利用脚本库"
    elif any(g in key_host for g in AGENCY_DOMAINS):
        stype = "官方/情报机构"
    elif any(g in key_host for g in VENDOR_DOMAINS):
        stype = "厂商SRC"
    elif any(g in key_host for g in MEDIA_DOMAINS):
        stype = "安全媒体"
    else:
        stype = "其他来源"
    return ("dom::" + key_host, key_host, stype, s)


# ---------------------------------------------------------------- 日期解析
DATE_FULL = re.compile(r"(20\d{2})[-/年.](\d{1,2})[-/月.](\d{1,2})")
DATE_SHORT = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)")
INC_FILE = re.compile(r"_(?:inc|add_intel)_(\d{8})(?:_\d+)?\.py$")


def norm_date(y, m, d):
    try:
        dt = datetime(int(y), int(m), int(d))
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return None


def parse_date(text, default_year=None):
    """从任意文本中取第一个合法日期。"""
    if not text:
        return None
    s = str(text)
    m = DATE_FULL.search(s)
    if m:
        return norm_date(*m.groups())
    m = DATE_SHORT.search(s)
    if m and default_year:
        mo, da = int(m.group(1)), int(m.group(2))
        return norm_date(default_year if mo <= 12 else default_year, mo, da)
    return None


# ---------------------------------------------------------------- 主流程
def main():
    ap = argparse.ArgumentParser(description="vul-ti 情报视图增强器")
    ap.add_argument("--data", required=True, help="data.json 路径")
    ap.add_argument("--workdir", default=None, help="增量脚本/快照所在工作目录，默认 data.json 所在目录")
    ap.add_argument("--backup", action="store_true", help="写回前备份 data.json")
    ap.add_argument("--top", type=int, default=10, help="Top N，默认 10")
    args = ap.parse_args()

    data_path = os.path.abspath(args.data)
    workdir = os.path.abspath(args.workdir or os.path.dirname(data_path))
    with open(data_path, encoding="utf-8") as f:
        blob = json.load(f)
    D = blob["DATA"]
    year_hint = int((D.get("updateTime") or "2026")[0:4] or 2026)

    if args.backup:
        bak = data_path + ".bak_enrich_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(data_path, bak)
        print("backup ->", bak)

    # ---- 1. 产品 / 厂商 TOP N -------------------------------------------
    prod_counter = Counter()
    prod_meta = defaultdict(lambda: {"count": 0, "kev": 0, "sev": "信息", "samples": []})
    vendor_counter = Counter()
    vendor_products = defaultdict(set)
    noise = Counter()
    for v in D.get("vulns", []):
        name = clean_product(v.get("prod"))
        if not name:
            noise[str(v.get("prod", ""))[:40]] += 1
            continue
        m = prod_meta[name]
        m["count"] += 1
        if v.get("kev"):
            m["kev"] += 1
        if SEV_RANK.get(v.get("sev", ""), 0) > SEV_RANK.get(m["sev"], 0):
            m["sev"] = v.get("sev", "信息")
        if len(m["samples"]) < 3:
            m["samples"].append(v.get("id", ""))
        prod_counter[name] += 1
        ven = guess_vendor(name)
        vendor_counter[ven] += 1
        vendor_products[ven].add(name)

    product_top = [
        {"rank": i + 1, "name": n, "count": c, "vendor": guess_vendor(n),
         "kev": prod_meta[n]["kev"], "topSev": prod_meta[n]["sev"],
         "samples": prod_meta[n]["samples"]}
        for i, (n, c) in enumerate(prod_counter.most_common(args.top))
    ]
    vendor_top = [
        {"rank": i + 1, "name": n, "count": c, "products": len(vendor_products[n])}
        for i, (n, c) in enumerate(vendor_counter.most_common(args.top))
    ]

    # ---- 2. 日期索引 -----------------------------------------------------
    item_meta = {}
    inc_date = {}
    for fp in sorted(glob.glob(os.path.join(workdir, "_inc_*.py")) + glob.glob(os.path.join(workdir, "_add_intel_*.py"))):
        m = INC_FILE.search(os.path.basename(fp))
        if not m:
            continue
        ds = m.group(1)
        dt = norm_date(ds[0:4], ds[4:6], ds[6:8])
        if not dt:
            continue
        try:
            with open(fp, encoding="utf-8", errors="replace") as f:
                txt = f.read()
        except Exception:
            continue
        for cid in re.findall(r"['\"]id['\"]\s*:\s*['\"]([^'\"]+)['\"]", txt):
            if cid.startswith(("CVE-", "CNVD-", "CNNVD-")) and cid not in inc_date:
                inc_date[cid] = dt

    # 快照首次见载日（按日期升序）
    snap_first = {}
    for s in sorted(blob.get("SNAPSHOTS", []), key=lambda x: x.get("date", "")):
        sd = s.get("date", "")
        if not sd:
            continue
        for v in (s.get("snapshot") or {}).get("vulns", []):
            cid = v.get("id")
            if cid and cid not in snap_first:
                snap_first[cid] = sd

    date_basis = Counter()
    for v in D.get("vulns", []):
        cid = v.get("id", "")
        d = pub_d = parse_date(v.get("published"))
        basis = "NVD披露日" if d else ""
        if not d and cid in inc_date:
            d, basis = inc_date[cid], "增量收录日"
        if not d and cid in snap_first:
            d, basis = snap_first[cid], "快照见载日"
        if d:
            item_meta["v:" + cid] = {"d": d, "s": basis}
            date_basis[basis] += 1

    POOLS = [("ransom", "r"), ("leaks", "l"), ("kev", "k"), ("ipList", "ip"),
             ("phishing", "p"), ("hashLib", "h"), ("wechat", "w")]
    for pool, pre in POOLS:
        for i, item in enumerate(D.get(pool, [])):
            d = None
            if pool == "wechat":
                d = parse_date(item.get("date"), year_hint)
            elif pool == "phishing":
                d = parse_date(item.get("time"), year_hint)
            elif pool == "ipList":
                d = parse_date(item.get("first"), year_hint)
            elif pool in ("ransom", "leaks"):
                for f in ("dsc", "summary", "info", "ttl"):
                    d = parse_date(item.get(f), year_hint)
                    if d:
                        break
            elif pool == "kev":
                d = parse_date(item.get("note"), year_hint)
            if d:
                item_meta[f"{pre}:{i}"] = {"d": d, "s": "情报正文日期"}
                date_basis["情报正文日期"] += 1

    # ---- 3. 来源记录 -----------------------------------------------------
    src_records = {}
    src_key_cache = {}

    def add_src(raw, item_key, pool, date_str, is_kev=False, is_exp=False):
        if raw in src_key_cache:
            key, label, stype, sample = src_key_cache[raw]
        else:
            key, label, stype, sample = source_of(raw)
            src_key_cache[raw] = (key, label, stype, sample)
        rec = src_records.get(key)
        if rec is None:
            rec = src_records[key] = {
                "id": key, "label": label, "type": stype, "count": 0,
                "pools": {}, "firstDate": None, "lastDate": None,
                "sampleUrl": sample, "kev": 0, "exploits": 0, "items": [],
            }
        rec["count"] += 1
        rec["pools"][pool] = rec["pools"].get(pool, 0) + 1
        if is_kev:
            rec["kev"] += 1
        if is_exp:
            rec["exploits"] += 1
        # 全量保留关联键，保证来源下钻可覆盖该来源的全部情报（总量约 4k，开销可忽略）
        rec["items"].append(item_key)
        if date_str:
            if not rec["firstDate"] or date_str < rec["firstDate"]:
                rec["firstDate"] = date_str
            if not rec["lastDate"] or date_str > rec["lastDate"]:
                rec["lastDate"] = date_str

    for v in D.get("vulns", []):
        cid = v.get("id", "")
        k = "v:" + cid
        d = (item_meta.get(k) or {}).get("d")
        add_src(v.get("src"), k, "vulns", d, bool(v.get("kev")))
        for e in (v.get("exploits") or []):
            add_src(e.get("url") or e.get("source"), k, "exploits", d, False, True)
    for pool, pre in POOLS:
        for i, item in enumerate(D.get(pool, [])):
            k = f"{pre}:{i}"
            d = (item_meta.get(k) or {}).get("d")
            add_src(item.get("src"), k, pool, d)
            if pool == "wechat":
                add_src(item.get("url"), k, "wechat", d)

    source_records = sorted(src_records.values(), key=lambda r: (-r["count"], r["label"]))

    # ---- 4. 写回 ---------------------------------------------------------
    total_items = len(D.get("vulns", [])) + sum(len(D.get(p, [])) for p, _ in POOLS)
    D["productTop10"] = product_top
    D["vendorTop10"] = vendor_top
    D["sourceRecords"] = source_records
    D["itemMeta"] = item_meta
    D["intelStats"] = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M CST"),
        "totalItems": total_items,
        "datedItems": len(item_meta),
        "undatedItems": total_items - len(item_meta),
        "sourceCount": len(source_records),
        "dateBasis": dict(date_basis),
        "noiseProducts": sum(noise.values()),
        "productCandidates": len(prod_counter),
    }

    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(blob, f, ensure_ascii=False)

    print("productTop10 :", ", ".join(f"{p['name']}({p['count']})" for p in product_top[:5]))
    print("vendorTop10  :", ", ".join(f"{p['name']}({p['count']})" for p in vendor_top[:5]))
    print("sources      :", len(source_records), "| dated items:", len(item_meta), "/", total_items)
    print("date basis   :", dict(date_basis))
    print("noisy prod   :", sum(noise.values()), "| distinct clean products:", len(prod_counter))
    print("DONE ->", data_path)


if __name__ == "__main__":
    main()
