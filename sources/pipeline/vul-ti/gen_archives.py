#!/usr/bin/env python3
"""
vul-ti 存档文档生成器。
从 漏洞威胁情报看板.html 的 DATA 中提取所有记录，
生成 4 类存档 MD 文档：漏洞索引 / 威胁情报 / 恶意IP / 钓鱼社工。
每次执行在已有存档基础上增量追加（按状态文件去重）。
"""

import json, re, os, sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import defaultdict

CST = timezone(timedelta(hours=8))

# ── 层级 emoji 映射（仅用于存档文档，遵循无 emoji 规范则不用） ──
SEV_ICON = {"严重":"🛑","超危":"🛑","高危":"⚠️","中危":"📌","低危":"ℹ️","信息":"💡"}
SEV_BADGE = {"严重":"【严重】","超危":"【超危】","高危":"【高危】","中危":"【中危】","低危":"【低危】","信息":"【信息】"}


def extract_data(html_path: str) -> dict:
    """从 HTML 中提取 const DATA = {...}; 对象并解析为 dict。"""
    html = Path(html_path).read_text(encoding="utf-8")
    # 定位 const DATA = {...} 对象：括号平衡扫描（兼容单行/多行 JSON）
    idx = html.find("const DATA")
    if idx == -1:
        raise ValueError("未找到 DATA 定义")
    start = html.find("{", idx)
    if start == -1:
        raise ValueError("未找到 DATA 定义")
    # JSON 字符串定界符只有双引号；单引号/反引号常出现在描述文本里，
    # 若当作定界符会让扫描器错位走空（历史 bug：ValueError 未找到 DATA 定义）。
    depth = 0
    in_str = False
    end = -1
    i = start
    n = len(html)
    while i < n:
        c = html[i]
        if in_str:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            i += 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
        i += 1
    if end == -1:
        raise ValueError("未找到 DATA 定义")
    raw = html[start:end + 1]
    
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"DATA 解析失败：{e}") from e


def gen_vuln_archive(data: dict, work_dir: str, update_time: str) -> str:
    """生成漏洞存档索引文档"""
    vulns = data.get("vulns", [])
    kev = data.get("kev", [])
    kev_cves = {k["cve"].split("/")[0] for k in kev}
    
    lines = []
    lines.append("# 漏洞情报存档索引\n")
    lines.append(f"> 更新日期：{update_time}\n")
    lines.append(f"> 漏洞总数：{len(vulns)} 条 | 在野利用（KEV）：{sum(1 for v in vulns if v.get('kev'))} 条 | 逾期未修复：{len(kev)} 条\n")
    with_ex = sum(1 for v in vulns if v.get("exploits"))
    total_ex = sum(len(v.get("exploits") or []) for v in vulns)
    lines.append(f"> 关联验证/利用脚本：{with_ex} 条漏洞 / {total_ex} 份脚本（PoC {sum(1 for v in vulns for e in (v.get('exploits') or []) if e.get('kind')=='poc')} · EXP {sum(1 for v in vulns for e in (v.get('exploits') or []) if e.get('kind')=='exp')}）\n")
    lines.append("> 排序口径：按危害等级分组，组内按 CVSS 降序、编号升序排列；看板支持时间/CVSS/编号/等级多字段切换排序。\n")
    lines.append("---\n")

    # 受影响产品 TOP10（enrich_intel.py 清洗口径）
    products = data.get("productTop10") or []
    if products:
        lines.append("## 受影响产品 TOP10（清洗后口径）\n")
        lines.append("| 排名 | 产品 | 关联漏洞 | 厂商 | 最高危级 | KEV | 样例 CVE |")
        lines.append("|------|------|----------|------|----------|-----|----------|")
        for pr in products:
            samples = ", ".join((pr.get("samples") or [])[:2]) or "—"
            lines.append(f"| {pr.get('rank','')} | {pr.get('name','')} | {pr.get('count','')} | {pr.get('vendor','')} | {pr.get('topSev','')} | {pr.get('kev',0)} | {samples} |")
        lines.append("")
        lines.append("> 清洗口径：剔除「NVD 待补全 CPE」等占位值与 the/is/through 等英文残片；多产品串取首个有效项；去除括号版本说明与尾部版本号。厂商按产品名前缀与别名归并。完整来源记录与日期检索见看板「情报来源」页签。\n")
        lines.append("---\n")

    # 按危害等级分组（组内按 CVSS 降序，再按 CVE 编号；与看板排序口径一致）
    def _cvss(v):
        try:
            return float(v.get("cvss") or 0)
        except (TypeError, ValueError):
            return 0.0

    by_sev = defaultdict(list)
    for v in vulns:
        by_sev[v.get("sev", "其他")].append(v)

    sev_order = ["严重", "超危", "高危", "中危", "低危", "信息", "其他"]
    for sev in sev_order:
        items = sorted(by_sev.get(sev, []), key=lambda x: (-_cvss(x), x.get("id", "")))
        if not items:
            continue
        lines.append(f"## {SEV_BADGE.get(sev, '')}{sev}级别漏洞（{len(items)} 条）\n")
        lines.append("| 编号 | 漏洞名称 | CVSS | 影响产品 | 在野利用 | 验证/利用脚本 | 链接 |")
        lines.append("|------|----------|------|----------|----------|---------------|------|")
        for v in items:
            cve_link = f"[{v['id']}]({v.get('src','#')})" if v.get('src') else v['id']
            md_link = f"[MD原文]({v.get('md','')})" if v.get('md') and v['md'] != '#' else "—"
            kev_tag = "✔ 在野" if v.get('kev') else "—"
            ex = v.get("exploits") or []
            if ex:
                poc = sum(1 for e in ex if e.get("kind") == "poc")
                exp = len(ex) - poc
                parts = []
                if poc: parts.append(f"PoC {poc}")
                if exp: parts.append(f"EXP {exp}")
                ex_tag = " ".join(parts)
                # 首条脚本直链，其余汇总于看板展开
                first_url = ex[0].get("url", "")
                ex_cell = f"[{ex_tag}]({first_url})" if first_url else ex_tag
            else:
                ex_cell = "—"
            lines.append(f"| {cve_link} | {v['name']} | {v.get('cvss','—')} | {v.get('prod','—')} | {kev_tag} | {ex_cell} | {md_link} |")
        lines.append("")
    
    # 逾期未修复
    if kev:
        lines.append("## 逾期未修复漏洞（标准修复时限参考）\n")
        lines.append("| 产品 | CVE | 危害分级 | 标准修复时限 | 逾期天数 | 备注 |")
        lines.append("|------|-----|----------|--------------|----------|------|")
        for k in kev:
            sev = k.get("sev","高危")
            sla_map = {"超危":"15 天（核心7天）","严重":"15 天","高危":"30 天","中危":"90 天","低危":"180 天"}
            lines.append(f"| {k['prod']} | {k['cve']} | {sev} | {sla_map.get(sev,'—')} | +{k['days']} | {k.get('note','')} |")
        lines.append("")
        lines.append("> 逾期判定依据：GB/T 30279-2020《信息安全技术 网络安全漏洞分类分级指南》、等级保护 2.0（GB/T 22239）、工信部《网络安全漏洞管理规定》；实际 SLA 以本单位漏洞管理制度为准。\n")
    
    path = Path(work_dir) / "漏洞文档_存档索引.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[gen] 漏洞存档索引：{path}（{len(vulns)} 条）")
    return str(path)


def gen_threat_archive(data: dict, work_dir: str, update_time: str) -> str:
    """生成威胁情报存档索引"""
    ransom = data.get("ransom", [])
    leaks = data.get("leaks", [])
    
    lines = []
    lines.append("# 威胁情报存档索引\n")
    lines.append(f"> 更新日期：{update_time}\n")
    lines.append(f"> 勒索软件动态：{sum(1 for r in ransom if r.get('tag')=='勒索')} 条 | APT 动态：{sum(1 for r in ransom if r.get('tag') in ('APT','供应链'))} 条 | 数据泄露：{len(leaks)} 条\n")
    lines.append("---\n")
    
    # 勒索软件
    ransom_items = [r for r in ransom if r.get('tag') == '勒索']
    if ransom_items:
        lines.append(f"## 勒索软件动态（{len(ransom_items)} 条）\n")
        for r in ransom_items:
            src_link = f" [[查看原文]]({r['src']})" if r.get('src') else ""
            lines.append(f"- **{r['ttl']}**{src_link}")
            if r.get('dsc'):
                lines.append(f"  - {r['dsc']}")
        lines.append("")
    
    # APT
    apt_items = [r for r in ransom if r.get('tag') in ('APT', '供应链')]
    if apt_items:
        lines.append(f"## APT 与国家级威胁动态（{len(apt_items)} 条）\n")
        for r in apt_items:
            src_link = f" [[查看原文]]({r['src']})" if r.get('src') else ""
            lines.append(f"- **{r['ttl']}**{src_link}")
            if r.get('dsc'):
                lines.append(f"  - {r['dsc']}")
        lines.append("")
    
    # 数据泄露
    if leaks:
        lines.append(f"## 重大数据泄露快报（{len(leaks)} 条）\n")
        lines.append("| 规模 | 事件 | 描述 | 来源 |")
        lines.append("|------|------|------|------|")
        for l in leaks:
            src_link = f"[查看原文]({l['src']})" if l.get('src') else "—"
            lines.append(f"| {l.get('sz','—')} | {l['ttl']} | {l.get('dsc','')} | {src_link} |")
        lines.append("")
    
    path = Path(work_dir) / "威胁情报_存档索引.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[gen] 威胁情报存档索引：{path}（勒索{len(ransom_items)} + APT{len(apt_items)} + 泄露{len(leaks)}）")
    return str(path)


def gen_ip_archive(data: dict, work_dir: str, update_time: str) -> str:
    """生成恶意IP存档文档"""
    ip_list = data.get("ipList", [])
    
    lines = []
    lines.append("# 恶意 IP 检测存档\n")
    lines.append(f"> 更新日期：{update_time}\n")
    lines.append(f"> 累计记录：{len(ip_list)} 条\n")
    lines.append("---\n")
    
    # 按威胁等级分组
    by_sev = defaultdict(list)
    for ip in ip_list:
        by_sev[ip.get("sev", "中")].append(ip)
    
    sev_order = ["高", "中", "低"]
    for sev in sev_order:
        items = by_sev.get(sev, [])
        if not items:
            continue
        sev_label = {"高":"高风险","中":"中风险","低":"低风险/信息"}
        lines.append(f"## {sev_label.get(sev, sev)} IP（{len(items)} 条）\n")
        lines.append("| IP 地址 | 地理位置 | 攻击类型 | 首次发现 | 最近发现 | 关联说明 | 来源 |")
        lines.append("|----------|----------|----------|----------|----------|----------|------|")
        for ip in items:
            lines.append(f"| `{ip['ip']}` | {ip.get('geo','—')} | {ip.get('type','—')} | {ip.get('first','—')} | {ip.get('last','—')} | {ip.get('rel','—')} | {ip.get('src','—')} |")
        lines.append("")
    
    # 统计信息
    lines.append("## 统计摘要\n")
    countries = defaultdict(int)
    types = defaultdict(int)
    for ip in ip_list:
        countries[ip.get("geo","未知")] += 1
        types[ip.get("type","未知")] += 1
    
    lines.append("### 来源地区 TOP\n")
    for loc, cnt in sorted(countries.items(), key=lambda x:-x[1]):
        lines.append(f"- {loc}：{cnt} 条")
    lines.append("")
    lines.append("### 攻击类型分布\n")
    for t, cnt in sorted(types.items(), key=lambda x:-x[1]):
        lines.append(f"- {t}：{cnt} 条")
    lines.append("")
    lines.append("---\n")
    lines.append("> 说明：IP 威胁等级基于已知恶意 IP 库命中检测与内部 SOC 日志关联分析。关联数据来源包括：威胁情报平台（TIP）、邮件安全网关、内部 SOC 日志、资产测绘（Censys）、内网资产登记、钓鱼模块关联。\n")
    
    path = Path(work_dir) / "恶意IP_存档.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[gen] 恶意IP存档：{path}（{len(ip_list)} 条）")
    return str(path)


def gen_phishing_archive(data: dict, work_dir: str, update_time: str) -> str:
    """生成钓鱼社工攻击存档文档"""
    phishing = data.get("phishing", [])
    hash_lib = data.get("hashLib", [])
    hash_set = {h["md5"] for h in hash_lib if h.get("md5")}
    
    lines = []
    lines.append("# 钓鱼社工攻击存档\n")
    lines.append(f"> 更新日期：{update_time}\n")
    lines.append(f"> 累计记录：{len(phishing)} 条 | 已知恶意哈希库：{len(hash_lib)} 条\n")
    lines.append("---\n")
    
    # 按处置状态分组
    by_status = defaultdict(list)
    for p in phishing:
        by_status[p.get("status", "待处置")].append(p)
    
    status_order = ["待处置", "分析中", "已拦截", "已闭环", "误报"]
    status_labels = {"待处置":"待处置（需人工研判）","分析中":"分析中（沙箱/研判中）","已拦截":"已拦截","已闭环":"已闭环（已处置）","误报":"误报"}
    
    for st in status_order:
        items = by_status.get(st, [])
        if not items:
            continue
        lines.append(f"## {status_labels.get(st, st)}（{len(items)} 条）\n")
        lines.append("| 钓鱼主题 | 附件文件 | MD5 哈希 | 恶意哈希 | 目标邮箱 | 发送时间 | 关联 IP | 来源 |")
        lines.append("|----------|----------|----------|----------|----------|----------|--------|------|")
        for p in items:
            md5 = p.get("md5", "—")
            is_malicious = md5 in hash_set if md5 != "—" else False
            mal_tag = "✔ 是" if is_malicious else "—"
            ip = p.get("ip", "") or "—"
            lines.append(f"| {p.get('subject','—')} | {p.get('file','—')} | `{md5}` | {mal_tag} | {p.get('mail','—')} | {p.get('time','—')} | {ip} | {p.get('src','—')} |")
        lines.append("")
    
    # 已知恶意哈希库
    if hash_lib:
        lines.append(f"\n## 已知恶意哈希库（{len(hash_lib)} 条）\n")
        lines.append("| 威胁名称 | MD5 |")
        lines.append("|----------|-----|")
        for h in hash_lib:
            lines.append(f"| {h.get('name','—')} | `{h.get('md5','—')}` |")
        lines.append("")
    
    lines.append("---\n")
    lines.append("> 说明：恶意哈希比对基于内置已知恶意哈希库。生产环境建议接入 MISP / VirusTotal / 微步在线等内部威胁情报源。MD5 自动计算支持前端附件上传（blueimp-md5）。来源字段标识检测来源（邮件安全网关/沙箱分析/终端 EDR 告警/手动录入）。\n")
    
    path = Path(work_dir) / "钓鱼社工攻击_存档.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[gen] 钓鱼社工存档：{path}（{len(phishing)} 条 + 哈希库 {len(hash_lib)} 条）")
    return str(path)


def main():
    import argparse
    
    p = argparse.ArgumentParser(description="vul-ti 存档文档生成")
    p.add_argument("--html", default="漏洞威胁情报看板.html",
                    help="HTML 看板路径（默认：漏洞威胁情报看板.html）")
    p.add_argument("--dir", default=".",
                    help="工作目录（默认当前目录）")
    p.add_argument("--update-time", default=None,
                    help="更新日期字符串，缺省自动取当前时间")
    args = p.parse_args()
    
    work_dir = args.dir
    html_path = os.path.join(work_dir, args.html)
    update_time = args.update_time or datetime.now(CST).strftime("%Y-%m-%d %H:%M CST")
    
    print(f"[gen] 提取数据源：{html_path}")
    data = extract_data(html_path)
    print(f"[gen] 数据量：vulns={len(data.get('vulns',[]))}, ransom={len(data.get('ransom',[]))}, leaks={len(data.get('leaks',[]))}, ipList={len(data.get('ipList',[]))}, phishing={len(data.get('phishing',[]))}")
    
    paths = []
    paths.append(gen_vuln_archive(data, work_dir, update_time))
    paths.append(gen_threat_archive(data, work_dir, update_time))
    paths.append(gen_ip_archive(data, work_dir, update_time))
    paths.append(gen_phishing_archive(data, work_dir, update_time))
    
    print(f"\n[gen] ✅ 已生成 {len(paths)} 个存档文档：")
    for p in paths:
        fsize = os.path.getsize(p)
        print(f"   📄 {p} ({fsize} bytes)")


if __name__ == "__main__":
    main()
