#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
标讯看板 + 跟踪日报生成器（参数化通用版，v1.8.0 / 2026-10-12）

【替代】工作目录中逐日复制的 build_YYYYMMDD.py（审计时 29 份，累计 106 份中间脚本）。
本脚本一次编写、每日复用，读 `bids_latest.json`（活跃池），覆盖式产出：
    {output_dir}/标讯看板.html                 自包含离线看板
    {output_dir}/标讯跟踪日报_YYYY-MM-DD.md    跟踪日报（机械章节全自动）

用法：
    python3 build_dashboard.py --date YYYYMMDD [--input bids_latest.json] [--skip-md]
"""
import argparse
import html
import json
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent


def load_config():
    p = SKILL_DIR / "config.json"
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


CFG = load_config()
OUTPUT_DIR = Path(CFG.get("output_dir", ".")).expanduser()

DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def pdate(s):
    if not s:
        return None
    m = DATE_RE.search(str(s))
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None


def cat(b):
    t = b.get("type_tag", "") or ""
    if "已截止" in t:
        return "closed"
    if "结果" in t:
        return "result"
    return "ongoing"


def fmt_amt(v):
    if v is None:
        return "未公开"
    if isinstance(v, (int, float)):
        return f"{v}万"
    return str(v).strip() or "未公开"


def match_group(svc):
    s = svc or ""
    if any(k in s for k in ["等保", "密评", "密改", "密码"]):
        return "等保/密评"
    if any(k in s for k in ["攻防", "重保", "护网", "演练"]):
        return "攻防演练/重保"
    if any(k in s for k in ["安服", "咨询", "评估", "运营", "驻场", "渗透", "扫描", "检测"]):
        return "安服/咨询"
    return "安全产品/其他"


def _days_left(b, run_date):
    """截止倒计天数；无有效截止日返回 None。"""
    d = pdate(b.get("deadline"))
    return None if d is None else (d - run_date).days


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


# ================================================================ HTML

CSS = """
* { box-sizing: border-box; }
body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif; margin:0; background:#f4f6fa; color:#1a2233; }
header { background:linear-gradient(135deg,#2E5B9e,#3a7bd5); color:#fff; padding:22px 28px; }
header h1 { margin:0; font-size:22px; }
header .sub { opacity:.9; font-size:13px; margin-top:4px; }
.wrap { max-width:1320px; margin:0 auto; padding:18px; }
.kpis { display:flex; flex-wrap:wrap; gap:14px; margin-bottom:18px; }
.kpi { flex:1; min-width:140px; background:#fff; border-radius:12px; padding:16px; box-shadow:0 1px 4px rgba(0,0,0,.06); border-left:4px solid #3a7bd5; }
.kpi .n { font-size:26px; font-weight:700; }
.kpi .l { font-size:12px; color:#667; margin-top:4px; }
.kpi.red { border-color:#e74c3c; } .kpi.green { border-color:#27ae60; }
.kpi.orange { border-color:#e67e22; } .kpi.blue { border-color:#2980b9; }
.kpi.grey { border-color:#95a5a6; }
section { background:#fff; border-radius:12px; padding:16px 18px; margin-bottom:18px; box-shadow:0 1px 4px rgba(0,0,0,.06); }
section h2 { font-size:16px; margin:0 0 12px; border-bottom:2px solid #eef; padding-bottom:8px; }
.flex { display:flex; flex-wrap:wrap; gap:10px; }
.chip { background:#eef4fb; border-radius:20px; padding:6px 14px; font-size:13px; }
.chip b { color:#2E5B9e; }
.filters { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:12px; }
.filters select, .filters input { padding:7px 10px; border:1px solid #d4dcea; border-radius:8px; font-size:13px; background:#fff; }
.filters input { min-width:220px; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { padding:8px 9px; border-bottom:1px solid #eef; text-align:left; vertical-align:top; }
th { background:#f0f4fa; position:sticky; top:0; }
tbody tr:hover { background:#f7fbff; }
.st-ongoing { color:#2980b9; font-weight:600; }
.st-closed { color:#e67e22; font-weight:600; }
.st-result { color:#27ae60; font-weight:600; }
.urgent { background:#fdecea !important; }
.urgent td:first-child { box-shadow: inset 3px 0 0 #e74c3c; }
a { color:#2E5B9e; text-decoration:none; } a:hover { text-decoration:underline; }
.amt { font-variant-numeric:tabular-nums; }
.tag-verify { font-size:11px; color:#999; }
.foot { text-align:center; color:#99a; font-size:12px; padding:10px; }
.count-note { font-size:12px; color:#667; margin-bottom:8px; }
.archive-note { background:#fff8e6; border-left:4px solid #e6a23c; padding:10px 14px; border-radius:8px; font-size:13px; color:#6b5200; margin-bottom:16px; }
"""

JS = """
const BIDS = __BIDS__;
const ORG_COUNTS = __ORG__;
const SVC_COUNTS = __SVC__;
const TODAY = new Date(__Y__, __M__, __D__);

function esc(s){ return (s==null?'':String(s)).replace(/[&<>"]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function pdate(s){ const m=String(s).match(/(\\d{4}-\\d{2}-\\d{2})/); if(!m) return null; const [y,mo,d]=m[1].split('-').map(Number); return new Date(y,mo-1,d); }
function cat(b){ const t=b.type_tag||''; if(t.includes('已截止'))return 'closed'; if(t.includes('结果'))return 'result'; return 'ongoing'; }
function cls(b){ return {ongoing:'st-ongoing',closed:'st-closed',result:'st-result'}[cat(b)]; }
function daysLeft(b){ const d=pdate(b.deadline); if(!d) return 9999; return Math.round((d-TODAY)/86400000); }

const oc=document.getElementById('orgChips');
Object.entries(ORG_COUNTS).sort((a,b)=>b[1]-a[1]).forEach(([k,v])=>{ const s=document.createElement('span'); s.className='chip'; s.innerHTML=esc(k)+' <b>'+v+'</b>'; oc.appendChild(s); });
const sc=document.getElementById('svcChips');
Object.entries(SVC_COUNTS).sort((a,b)=>b[1]-a[1]).slice(0,18).forEach(([k,v])=>{ const s=document.createElement('span'); s.className='chip'; s.innerHTML=esc(k)+' <b>'+v+'</b>'; sc.appendChild(s); });

const tb=document.getElementById('tbody');
const cnt=document.getElementById('cnt');
function render(){
  const fo=document.getElementById('fOrg').value;
  const fs=document.getElementById('fSvc').value;
  const fst=document.getElementById('fSt').value;
  const furg=document.getElementById('fUrg').value;
  const ftxt=document.getElementById('fTxt').value.trim().toLowerCase();
  let rows=''; let n=0;
  BIDS.forEach(b=>{
    const c=cat(b);
    if(fo && b.org_type!=fo) return;
    if(fs && (b.service_type||'')!=fs) return;
    if(fst && c!=fst) return;
    const dl=daysLeft(b);
    if(furg==='urgent' && !(dl>=0 && dl<=3)) return;
    if(ftxt && !((b.project||'')+' '+(b.bidder||'')+' '+(b.service_type||'')).toLowerCase().includes(ftxt)) return;
    const isUrg = (c==='ongoing' && dl>=0 && dl<=3);
    const link = (b.url&&b.url.startsWith('http')) ? '<a href="'+esc(b.url)+'" target="_blank">链接</a>' : '暂无';
    rows += '<tr class="'+(isUrg?'urgent':'')+'">'
      + '<td class="'+cls(b)+'">'+esc(b.type_tag||'')+'</td>'
      + '<td>'+esc(b.project||'')+'</td>'
      + '<td>'+esc(b.bidder||'')+'</td>'
      + '<td>'+esc(b.org_type||'')+'</td>'
      + '<td>'+esc(b.service_type||'')+'</td>'
      + '<td class="amt">'+esc(b.amount||'')+'</td>'
      + '<td class="amt">'+esc(b.deadline||'')+'</td>'
      + '<td class="tag-verify">'+esc(b.verified||'')+'</td>'
      + '<td>'+link+'</td></tr>';
    n++;
  });
  tb.innerHTML=rows;
  cnt.textContent='当前显示 '+n+' / '+BIDS.length+' 条';
}
['fOrg','fSvc','fSt','fUrg'].forEach(id=>document.getElementById(id).addEventListener('change',render));
document.getElementById('fTxt').addEventListener('input',render);
render();
"""


def build_html(bids, run_date, archive_info):
    disp = run_date.strftime("%Y-%m-%d")
    from datetime import timedelta
    start_disp = (run_date - timedelta(days=5)).strftime("%Y-%m-%d")

    ongoing = [b for b in bids if cat(b) == "ongoing"]
    closed = [b for b in bids if cat(b) == "closed"]
    results = [b for b in bids if cat(b) == "result"]
    verified = sum(1 for b in bids if "已核实" in (b.get("verified") or ""))
    verify_rate = f"{verified/len(bids)*100:.1f}%" if bids else "0%"
    urgent = [b for b in ongoing if _days_left(b, run_date) is not None and 0 <= _days_left(b, run_date) <= 3]

    org_counts = Counter(b.get("org_type", "未分类") for b in bids)
    svc_counts = Counter(b.get("service_type", "其他") for b in bids)

    embed = json.dumps(bids, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    org_opts = "".join(f'<option value="{esc(k)}">{esc(k)} ({v})</option>' for k, v in sorted(org_counts.items(), key=lambda x: -x[1]))
    svc_opts = "".join(f'<option value="{esc(k)}">{esc(k)} ({v})</option>' for k, v in sorted(svc_counts.items(), key=lambda x: -x[1]))

    archive_note = ""
    if archive_info["total"]:
        detail = "、".join(f"{m} {n} 条" for m, n in archive_info["months"])
        archive_note = (f'<div class="archive-note">📦 已归档 {archive_info["total"]} 条（出结果公示且结束月份在本月之前）：'
                        f'{detail}。归档标讯 <strong>不在本看板展示</strong>，明细见 archive/bids_archive_YYYY-MM.json 或对应月份 xlsx sheet。</div>')

    js = (JS.replace("__BIDS__", embed)
            .replace("__ORG__", json.dumps(dict(org_counts), ensure_ascii=False))
            .replace("__SVC__", json.dumps(dict(svc_counts), ensure_ascii=False))
            .replace("__Y__", str(run_date.year)).replace("__M__", str(run_date.month - 1)).replace("__D__", str(run_date.day)))

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>金融网安标讯看板 · {disp}</title>
<style>{CSS}</style>
</head>
<body>
<header>
  <h1>金融行业网络安全标讯看板</h1>
  <div class="sub">采集周期 {start_disp} ~ {disp}（当日+前5天） · 最后同步：{datetime.now().strftime('%Y-%m-%d %H:%M')} · 活跃池口径</div>
</header>
<div class="wrap">
  {archive_note}
  <div class="kpis">
    <div class="kpi blue"><div class="n">{len(bids)}</div><div class="l">活跃池条数</div></div>
    <div class="kpi"><div class="n">{len(ongoing)}</div><div class="l">持续跟进（招标中）</div></div>
    <div class="kpi orange"><div class="n">{len(closed)}</div><div class="l">已截止待结果</div></div>
    <div class="kpi green"><div class="n">{len(results)}</div><div class="l">本月结果公示</div></div>
    <div class="kpi red"><div class="n">{len(urgent)}</div><div class="l">3日内紧迫</div></div>
    <div class="kpi grey"><div class="n">{archive_info['total']}</div><div class="l">已归档</div></div>
  </div>

  <section><h2>机构类型分布</h2><div class="flex" id="orgChips"></div></section>
  <section><h2>服务类型分布（Top）</h2><div class="flex" id="svcChips"></div></section>

  <section>
    <h2>标讯明细（可筛选 · 3日内截止标红）</h2>
    <div class="filters">
      <select id="fOrg"><option value="">全部机构类型</option>{org_opts}</select>
      <select id="fSvc"><option value="">全部服务类型</option>{svc_opts}</select>
      <select id="fSt">
        <option value="">全部状态</option>
        <option value="ongoing">招标中/征集</option>
        <option value="closed">已截止待结果</option>
        <option value="result">结果公示</option>
      </select>
      <select id="fUrg"><option value="">全部紧迫度</option><option value="urgent">仅3日内紧迫</option></select>
      <input id="fTxt" placeholder="搜索项目 / 招标方 / 服务类型…">
      <span class="count-note" id="cnt"></span>
    </div>
    <div style="max-height:640px; overflow:auto;">
    <table id="tbl">
      <thead><tr>
        <th>状态</th><th>项目</th><th>招标方</th><th>机构类型</th><th>服务类型</th>
        <th>金额</th><th>截止/公示</th><th>核实</th><th>原文</th>
      </tr></thead>
      <tbody id="tbody"></tbody>
    </table>
    </div>
  </section>

  <div class="foot">自包含离线看板 · 活跃池 {len(bids)} 条 + 已归档 {archive_info['total']} 条 · WorkBuddy 标讯自动化</div>
</div>
<script>{js}</script>
</body>
</html>
"""


# ================================================================ 日报 MD

def build_daily_md(bids, run_date, archive_info, majors):
    disp = run_date.strftime("%Y-%m-%d")
    start_disp = (run_date - __import__("datetime").timedelta(days=5)).strftime("%Y-%m-%d")
    ongoing = sorted([b for b in bids if cat(b) == "ongoing"],
                     key=lambda b: pdate(b.get("deadline")) or date.max)
    closed = [b for b in bids if cat(b) == "closed"]
    results = [b for b in bids if cat(b) == "result"]
    verified = sum(1 for b in bids if "已核实" in (b.get("verified") or ""))
    verify_rate = f"{verified/len(bids)*100:.1f}%" if bids else "0%"
    total_amount = sum(b.get("amount") for b in bids if isinstance(b.get("amount"), (int, float)))
    urgent = [b for b in ongoing if _days_left(b, run_date) is not None and 0 <= _days_left(b, run_date) <= 3]
    extreme = [b for b in urgent if _days_left(b, run_date) <= 1]
    mg = Counter(match_group(b.get("service_type", "")) for b in ongoing)
    core = sum(v for k, v in mg.items() if k != "安全产品/其他")

    L = []
    L.append(f"# 标讯跟踪日报（{disp}）")
    L.append("")
    L.append(f"> 采集周期：**{start_disp} ~ {disp}**（当日+前5天）  |  生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append(f"> 活跃池 **{len(bids)}** 条（已归档 {archive_info['total']} 条不计入） ｜ 持续跟进 **{len(ongoing)}** ｜ 已截止 **{len(closed)}** ｜ 本月结果公示 **{len(results)}** ｜ 3日内紧迫 **{len(urgent)}**（极紧 {len(extreme)}） ｜ 核实率 **{verify_rate}** ｜ 已知金额合计 约{total_amount:.0f}万元")
    L.append("")
    L.append(f"## 一、当日新增（本周期 {len(majors)} 条）")
    L.append("")
    if majors:
        for g, title in (("ongoing", "新增在招/征集"), ("result", "新增结果公示"), ("closed", "新增已截止")):
            grp = [b for b in majors if cat(b) == g]
            if not grp:
                continue
            L.append(f"**{title}（{len(grp)} 条）**")
            L.append("")
            for b in grp:
                icon = {"ongoing": "🆕", "result": "✅", "closed": "⚠️"}[g]
                L.append(f"- {icon} **{b.get('project','')}** ｜ {b.get('org_type','')} ｜ {b.get('service_type','')} ｜ {fmt_amt(b.get('amount'))} ｜ 截止 {b.get('deadline','') or '—'} ｜ 核实：{b.get('verified','')}")
                if b.get("summary"):
                    L.append(f"  - {b['summary'][:140]}")
            L.append("")
    else:
        L.append("本周期无新增（`_major` + `_run_date` 未标记）。")
        L.append("")
    L.append("## 二、持续跟进 Top（按截止临近排序，前 12）")
    L.append("")
    L.append("| 序号 | 项目 | 机构类型 | 服务类型 | 金额 | 截止 | 状态 | 原文 |")
    L.append("|------|------|------|------|:------:|------|------|------|")
    for i, b in enumerate(ongoing[:12], 1):
        link = f"[链接]({b.get('url')})" if str(b.get("url") or "").startswith("http") else "暂无"
        L.append(f"| {i} | {b.get('project','')} | {b.get('org_type','')} | {b.get('service_type','')} | {fmt_amt(b.get('amount'))} | {b.get('deadline','') or '—'} | {b.get('status','')} | {link} |")
    L.append("")
    L.append("## 三、与自身业务匹配度初判")
    L.append("")
    L.append(f"活跃在招 **{len(ongoing)}** 条，按能力域划分：")
    L.append("")
    L.append(f"- **等保 / 密评（含密改）**：{mg.get('等保/密评',0)} 条")
    L.append(f"- **攻防演练 / 重保 / 护网**：{mg.get('攻防演练/重保',0)} 条")
    L.append(f"- **安服 / 咨询 / 评估 / 运营 / 渗透 / 扫描**：{mg.get('安服/咨询',0)} 条")
    L.append(f"- **安全产品 / 其他（以集成或合作切入）**：{mg.get('安全产品/其他',0)} 条")
    L.append("")
    if ongoing:
        L.append(f"> 核心高匹配（等保/密评 + 攻防 + 安服咨询）= **{core} 条，占 {core/len(ongoing)*100:.0f}%**。")
        L.append("")
    L.append("## 四、重点提示")
    L.append("")
    if extreme:
        L.append(f"- ⚠️⚠️ **极度紧迫（今日/明日截，{len(extreme)} 条）**：" + "；".join(f"{b.get('project','')}（{b.get('deadline','')}）" for b in extreme) + "。")
    else:
        L.append("- ⚠️⚠️ 本期无今日/明日极紧截标项。")
    if urgent:
        L.append(f"- ⚠️ **3日内紧迫（{len(urgent)} 条）**：" + "；".join(f"{b.get('project','')}（{b.get('deadline','')}）" for b in urgent) + "。")
    emp = [b for b in bids if "奇安信网神" in str(b.get("winner") or "") or "奇安信网神" in str(b.get("bidder") or "")]
    if emp:
        L.append(f"- 🔗 **雇主关联命中**：活跃池中含「奇安信网神」的标讯 {len(emp)} 条，建议跟踪最终中标/成交公告。")
    L.append("")
    L.append("## 五、归档状态")
    L.append("")
    if archive_info["total"]:
        detail = "、".join(f"{m} **{n}** 条" for m, n in archive_info["months"])
        L.append(f"- 📦 活跃池 **{len(bids)}** 条 ｜ 已归档 **{archive_info['total']}** 条（{detail}）")
        L.append("- 归档口径：出结果公示即结束；结束月份 < 当前月份 → 跨月自动归档。**归档标讯不再出现在本日报后续各表中。**")
        L.append("- 归档明细：`archive/bids_archive_YYYY-MM.json`，或 `金融行业网络安全标讯数据报告.xlsx` 对应月份 sheet。")
    else:
        L.append("- 📦 本次无新增归档。")
    L.append("")
    L.append(f"- 数据底座：`bids_latest.json`（{len(bids)} 条活跃池）。")
    L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="标讯看板与跟踪日报生成器（参数化通用版）")
    ap.add_argument("--date", required=True, help="运行日期 YYYYMMDD")
    ap.add_argument("--input", default=None, help="输入 JSON（默认 {output_dir}/bids_latest.json）")
    ap.add_argument("--skip-md", action="store_true", help="只生成看板，不生成日报")
    ap.add_argument("--skip-html", action="store_true", help="只生成日报，不生成看板")
    args = ap.parse_args()

    run_date = datetime.strptime(args.date, "%Y%m%d").date()
    src = Path(args.input) if args.input else OUTPUT_DIR / "bids_latest.json"
    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)
    bids = data.get("bids", []) if isinstance(data, dict) else data

    # 归档统计
    months = []
    total = 0
    arch_dir = OUTPUT_DIR / "archive"
    if arch_dir.exists():
        for p in sorted(arch_dir.glob("bids_archive_*.json")):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    d = json.load(f)
                n = len(d.get("bids", []) if isinstance(d, dict) else d)
            except Exception:
                continue
            if n:
                months.append((p.stem.replace("bids_archive_", ""), n))
                total += n
    archive_info = {"total": total, "months": months}

    # v1.9.1 修复：与 gen_md.py 口径对齐 —— 「当日新增」= _run_date == 目标日期的全部记录，
    # _major 仅作排序优先级。原实现要求 _major=True，上游一旦漏打该标记本节即归零。
    majors = [b for b in bids if b.get("_run_date") == args.date]
    if not majors:
        majors = [b for b in bids if b.get("_new_run") and b.get("_major")]
    majors = sorted(majors, key=lambda b: (not bool(b.get("_major")), str(b.get("project", ""))))

    print(f"📥 输入: {src}  ({len(bids)} 条活跃池 / 已归档 {total} 条)")

    if not args.skip_html:
        out = OUTPUT_DIR / "标讯看板.html"
        out.write_text(build_html(bids, run_date, archive_info), encoding="utf-8")
        print(f"✅ 看板已生成: {out} ({out.stat().st_size//1024} KB)")

    if not args.skip_md:
        out = OUTPUT_DIR / f"标讯跟踪日报_{run_date.strftime('%Y-%m-%d')}.md"
        out.write_text(build_daily_md(bids, run_date, archive_info, majors), encoding="utf-8")
        print(f"✅ 日报已生成: {out} ({out.stat().st_size//1024} KB)")


if __name__ == "__main__":
    main()
