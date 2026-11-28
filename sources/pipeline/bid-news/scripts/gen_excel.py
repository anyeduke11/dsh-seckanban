#!/usr/bin/env python3
"""
金融行业网络安全标讯 Excel 数据报告生成器
用法：python3 gen_excel.py --date YYYYMMDD --bids bids.json [--output /path/to/output.xlsx]
"""
import json
import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.chart import BarChart, Reference
    from openpyxl.chart.series import DataPoint
    from openpyxl.utils import get_column_letter
except ImportError:
    print("❌ 需要安装 openpyxl: pip3 install openpyxl")
    sys.exit(1)


# ===== Color & Style Constants =====
HEADER_FILL = PatternFill(start_color="1F3864", end_color="1F3864", fill_type="solid")
HEADER_FONT = Font(name="微软雅黑", bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(name="微软雅黑", bold=True, size=14, color="1F3864")
SUBTITLE_FONT = Font(name="微软雅黑", bold=True, size=12, color="2E75B6")
NORMAL_FONT = Font(name="微软雅黑", size=10)
BOLD_FONT = Font(name="微软雅黑", bold=True, size=10)
RED_FONT = Font(name="微软雅黑", size=10, color="FF0000")
GREEN_FONT = Font(name="微软雅黑", size=10, color="008000")
NEW_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
RESULT_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
CUTOFF_FILL = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
ONGOING_FILL = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
THIN_BORDER = Border(
    left=Side(style='thin', color='D9D9D9'),
    right=Side(style='thin', color='D9D9D9'),
    top=Side(style='thin', color='D9D9D9'),
    bottom=Side(style='thin', color='D9D9D9'),
)
WRAP_ALIGN = Alignment(wrap_text=True, vertical='center', horizontal='left')
CENTER_ALIGN = Alignment(horizontal='center', vertical='center')


def apply_row_style(ws, row, style_fill=None):
    """Apply font, border, alignment to all 16 columns of a row."""
    for col in range(1, 17):
        cell = ws.cell(row=row, column=col)
        cell.font = NORMAL_FONT
        cell.border = THIN_BORDER
        cell.alignment = WRAP_ALIGN if col in [3, 4, 5, 14, 16] else CENTER_ALIGN
        if style_fill:
            cell.fill = style_fill


def safe_float(val):
    """
    Robust amount parser — handles diverse input formats.

    IMPORTANT: This skill uses 万元 as the standard unit. Input strings
    like "98.07万", "631.895万" are already in 万元 — NO multiplication.

    - int/float → as-is (assumed already 万元)
    - "98.07万" / "98.07万元" / "631.895万" → 98.07 / 631.895
    - "约500万" → 500.0
    - "1,063.00" → 1063.0
    - "￥100万" / "¥100万" → 100.0
    - "未公开" / "以最终合同为准" / "—" / "" / None → None
    """
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    # Remove common non-numeric prefixes/suffixes, keep digits, dot, minus
    s_clean = s.replace(',', '').replace('，', '').replace('¥', '').replace('￥', '')
    s_clean = s_clean.replace('约', '').replace('万', '').replace('元', '')
    # Extract numeric part
    import re
    m = re.search(r'[\d.]+', s_clean)
    if not m:
        return None
    try:
        return float(m.group())
    except ValueError:
        return None


def parse_date(date_str):
    """Parse YYYYMMDD to date object."""
    return datetime.strptime(date_str, "%Y%m%d")


def pick_fill_by_type(btype):
    """Determine fill color by bid type."""
    if "新增" in btype or "🆕" in btype:
        return NEW_FILL
    if "结果" in btype or "✅" in btype:
        return RESULT_FILL
    if "截止" in btype or "⚠️" in btype or "⚠" in btype:
        return CUTOFF_FILL
    if "跟进" in btype or "🔄" in btype:
        return ONGOING_FILL
    return None


def _clean(v):
    """Coerce None/non-string values to a clean display string."""
    if v is None:
        return ""
    return v


def build_bid_row(bid, idx):
    """Convert bid dict to 16-column row list."""
    return [
        idx,
        _clean(bid.get("type_tag", "")),
        _clean(bid.get("project", "")),
        _clean(bid.get("bidder", "")),   # 招标采购方（第4列，紧跟项目名称）
        _clean(bid.get("summary", "")),
        _clean(bid.get("service_type", "")),
        _clean(bid.get("org_type", "")),
        _clean(bid.get("pub_date", "")),
        _clean(bid.get("deadline", "")),
        _clean(bid.get("amount", "")),
        _clean(bid.get("procurement", "")),
        _clean(bid.get("status", "")),
        _clean(bid.get("winner", "")),
        _clean(bid.get("url", "")),
        _clean(bid.get("verified", "")),
        _clean(bid.get("notes", "")),
    ]


def infer_stats(bids):
    """Compute aggregate statistics from bid data."""
    total = len(bids)
    new_count = sum(1 for b in bids if "新增" in b.get("type_tag", "") or "🆕" in b.get("type_tag", ""))
    result_count = sum(1 for b in bids if "结果" in b.get("type_tag", "") or "✅" in b.get("type_tag", ""))
    cutoff_count = sum(1 for b in bids if "截止" in b.get("type_tag", "") or "⚠️" in b.get("type_tag", ""))
    ongoing_count = sum(1 for b in bids if "跟进" in b.get("type_tag", "") or "🔄" in b.get("type_tag", ""))

    # Count by org type
    org_dist = {}
    for b in bids:
        t = b.get("org_type", "其他")
        org_dist[t] = org_dist.get(t, 0) + 1

    # Count by service type (count + amount aggregation)
    svc_dist = {}
    svc_amounts = {}
    for b in bids:
        t = b.get("service_type", "其他")
        svc_dist[t] = svc_dist.get(t, 0) + 1
        amt = safe_float(b.get("amount"))
        if amt is not None:
            svc_amounts[t] = svc_amounts.get(t, 0) + amt

    # Verified count
    verified = sum(1 for b in bids if "已核实" in b.get("verified", ""))
    verify_rate = f"{verified/total*100:.1f}%" if total > 0 else "0%"

    # Known amount sum
    total_amount = 0
    for b in bids:
        amt = safe_float(b.get("amount", ""))
        if amt is not None:
            total_amount += amt

    return {
        "total": total,
        "new_count": new_count,
        "result_count": result_count,
        "cutoff_count": cutoff_count,
        "ongoing_count": ongoing_count,
        "org_dist": org_dist,
        "svc_dist": svc_dist,
        "svc_amounts": svc_amounts,
        "verified": verified,
        "verify_rate": verify_rate,
        "total_amount": total_amount,
    }


def build_detail_sheet(wb, bids, date_str, sheet_name="标讯明细", subtitle=None):
    """
    Build a detail sheet (16 columns).

    sheet_name: 工作表名（多月模式下为 '活跃池' / '2026-09' 等）
    subtitle:   副标题（默认显示采集周期；多月模式传入池说明）
    """
    ws = wb.active if wb.active.max_row == 1 and wb.active.title == "Sheet" else wb.create_sheet(sheet_name)
    ws.title = sheet_name

    date_obj = parse_date(date_str)
    start_date = date_obj - timedelta(days=5)

    headers = [
        "序号", "类型", "项目名称", "招标采购方", "内容总结", "服务类型", "机构类型",
        "发布时间", "截止/公示日期", "金额(万元)", "采购方式", "状态", "中标方/候选人",
        "原文链接", "链接核实", "备注"
    ]

    # Title row
    ws.merge_cells('A1:P1')
    ws['A1'] = f"金融行业网络安全标讯数据报告（{date_obj.strftime('%Y-%m-%d')}）"
    ws['A1'].font = TITLE_FONT
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 35

    # Subtitle row
    ws.merge_cells('A2:P2')
    ws['A2'] = subtitle or (
        f"采集周期: {start_date.strftime('%Y-%m-%d')} ~ {date_obj.strftime('%Y-%m-%d')} | "
        f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')} | "
        f"总条数: {len(bids)}"
    )
    ws['A2'].font = Font(name="微软雅黑", size=9, color="666666")
    ws['A2'].alignment = Alignment(horizontal='center')
    ws.row_dimensions[2].height = 22

    # Header row
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col, value=h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = CENTER_ALIGN
        cell.border = THIN_BORDER
    ws.row_dimensions[3].height = 30

    # Data rows
    for i, bid in enumerate(bids):
        row = i + 4
        row_data = build_bid_row(bid, i + 1)
        for col, val in enumerate(row_data, 1):
            # Column 14 = 原文链接 — write as =HYPERLINK() formula if URL
            if col == 14 and isinstance(val, str) and val.startswith("http"):
                ws.cell(row=row, column=col).value = f'=HYPERLINK("{val}", "{val}")'
            else:
                ws.cell(row=row, column=col, value=val)
        fill = pick_fill_by_type(bid.get("type_tag", ""))
        apply_row_style(ws, row, fill)

    # Column widths
    col_widths = [5, 8, 38, 22, 40, 18, 14, 12, 16, 12, 12, 16, 26, 55, 10, 35]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.freeze_panes = 'A4'
    return ws


def build_stats_sheet(wb, bids, stats, date_str):
    """Build Sheet 2: 统计分析."""
    ws = wb.create_sheet("统计分析")

    # Title
    ws.merge_cells('A1:F1')
    ws['A1'] = f"金融行业网络安全标讯统计分析（{parse_date(date_str).strftime('%Y-%m-%d')}）"
    ws['A1'].font = TITLE_FONT
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 35

    # Section 1: Summary
    row = 3
    ws.merge_cells(f'A{row}:F{row}')
    ws[f'A{row}'] = "一、采集概况统计"
    ws[f'A{row}'].font = SUBTITLE_FONT

    row += 1
    summary_data = [
        ["总采集条数", stats['total'], "本期重大更新", stats['new_count']],
        ["持续跟进项目", stats['ongoing_count'], "已截止待公布", stats['cutoff_count']],
        ["结果公示汇总", stats['result_count'], "链接核实率", stats['verify_rate']],
        ["已知金额合计(万元)", f"约{stats['total_amount']:.0f}", "", ""],
    ]
    for s_row in summary_data:
        for j, val in enumerate(s_row):
            cell = ws.cell(row=row, column=j * 2 + 1, value=val)
            cell.font = BOLD_FONT
            cell.border = THIN_BORDER
        row += 1

    # Section 2: Org Type Distribution
    row += 1
    ws.merge_cells(f'A{row}:F{row}')
    ws[f'A{row}'] = "二、按机构类型分布"
    ws[f'A{row}'].font = SUBTITLE_FONT

    row += 1
    org_header_row = row
    for j, h in enumerate(["机构类型", "条数"], 1):
        cell = ws.cell(row=row, column=j, value=h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = THIN_BORDER
        cell.alignment = CENTER_ALIGN
    row += 1

    org_by_count = sorted(stats['org_dist'].items(), key=lambda x: x[1], reverse=True)
    for org_name, cnt in org_by_count:
        ws.cell(row=row, column=1, value=org_name).font = NORMAL_FONT
        ws.cell(row=row, column=1).border = THIN_BORDER
        ws.cell(row=row, column=1).alignment = CENTER_ALIGN
        ws.cell(row=row, column=2, value=cnt).font = NORMAL_FONT
        ws.cell(row=row, column=2).border = THIN_BORDER
        ws.cell(row=row, column=2).alignment = CENTER_ALIGN
        row += 1

    # Chart
    chart_data_end = row - 1
    chart1 = BarChart()
    chart1.type = "col"
    chart1.title = "机构类型分布"
    chart1.y_axis.title = "标讯条数"
    chart1.style = 10
    chart1.width = 22
    chart1.height = 14

    data_ref = Reference(ws, min_col=2, min_row=org_header_row, max_row=chart_data_end)
    cats_ref = Reference(ws, min_col=1, min_row=org_header_row + 1, max_row=chart_data_end)
    chart1.add_data(data_ref, titles_from_data=True)
    chart1.set_categories(cats_ref)

    colors = ["4472C4", "ED7D31", "A5A5A5", "FFC000", "5B9BD5", "70AD47", "264478", "9B59B6", "E74C3C"]
    series = chart1.series[0]
    for idx, color in enumerate(colors[:len(org_by_count)]):
        pt = DataPoint(idx=idx)
        pt.graphicalProperties.solidFill = color
        series.data_points.append(pt)

    chart_row = row + 1
    ws.add_chart(chart1, f"C{chart_row}")

    # Calculate row for next section (leave space for chart)
    row = chart_row + 18  # enough space for chart

    # Section 3: Service Type Distribution (with amount aggregation)
    ws.merge_cells(f'A{row}:F{row}')
    ws[f'A{row}'] = "三、按服务类型分布"
    ws[f'A{row}'].font = SUBTITLE_FONT

    row += 1
    svc_header_row = row
    svc_headers = ["服务类型", "条数", "金额(万元)"]
    for j, h in enumerate(svc_headers, 1):
        cell = ws.cell(row=row, column=j, value=h)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = THIN_BORDER
        cell.alignment = CENTER_ALIGN
    row += 1

    svc_data_start = row
    svc_by_count = sorted(stats['svc_dist'].items(), key=lambda x: x[1], reverse=True)
    for svc_name, cnt in svc_by_count:
        svc_amt = stats.get('svc_amounts', {}).get(svc_name, 0)
        ws.cell(row=row, column=1, value=svc_name).font = NORMAL_FONT
        ws.cell(row=row, column=1).border = THIN_BORDER
        ws.cell(row=row, column=1).alignment = CENTER_ALIGN
        ws.cell(row=row, column=2, value=cnt).font = NORMAL_FONT
        ws.cell(row=row, column=2).border = THIN_BORDER
        ws.cell(row=row, column=2).alignment = CENTER_ALIGN
        amt_cell = ws.cell(row=row, column=3)
        amt_cell.value = round(svc_amt, 2) if svc_amt > 0 else "—"
        amt_cell.font = NORMAL_FONT
        amt_cell.border = THIN_BORDER
        amt_cell.alignment = CENTER_ALIGN
        row += 1

    svc_data_end = row - 1

    # SVC Chart
    chart2 = BarChart()
    chart2.type = "col"
    chart2.title = "服务类型分布（条数）"
    chart2.y_axis.title = "标讯条数"
    chart2.style = 10
    chart2.width = 22
    chart2.height = 14

    data_ref2 = Reference(ws, min_col=2, min_row=svc_header_row, max_row=svc_data_end)
    cats_ref2 = Reference(ws, min_col=1, min_row=svc_data_start, max_row=svc_data_end)
    chart2.add_data(data_ref2, titles_from_data=True)
    chart2.set_categories(cats_ref2)

    svc_colors = ["4472C4", "ED7D31", "A5A5A5", "FFC000", "5B9BD5", "70AD47", "264478", "9B59B6", "E74C3C",
                   "1ABC9C", "E67E22", "3498DB"]
    series2 = chart2.series[0]
    for idx, color in enumerate(svc_colors[:len(svc_by_count)]):
        pt = DataPoint(idx=idx)
        pt.graphicalProperties.solidFill = color
        series2.data_points.append(pt)

    ws.add_chart(chart2, f"D{svc_data_start + 1}")

    # Set column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 20
    ws.column_dimensions['D'].width = 14

    return ws


# ================================================================
# 多月模式（v1.8.0 新增）：单文件 xlsx + 按月 sheet
#
# 背景：旧逻辑每日产出一份「全量快照」xlsx，142 份文件、21KB→225KB 线性膨胀、
#       重复率 >98%。改为**单文件覆盖式**输出，归档标讯按 end_month 分入独立 sheet，
#       便于人工在 Excel 中直接调整某一月份的数据。
#
# sheet 结构：
#   [归档总览]  月度统计表（月份/条数/已知金额/核实数/结果态）
#   [活跃池]    active + closed_pending + 当月 ended（下游 MD/IMA 同源）
#   [YYYY-MM]   该月已归档标讯明细，逐月一页
#   [统计分析]  基于活跃池
# ================================================================

MONTH_SHEET_MIN_ROWS = 1


def build_overview_sheet(wb, active_bids, month_buckets, date_str):
    """Sheet「归档总览」：月度归档统计 + 口径说明。"""
    ws = wb.create_sheet("归档总览")

    ws.merge_cells('A1:F1')
    ws['A1'] = f"标讯归档总览（{parse_date(date_str).strftime('%Y-%m-%d')}）"
    ws['A1'].font = TITLE_FONT
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 35

    ws.merge_cells('A2:F2')
    ws['A2'] = ("归档口径：出结果公示即结束；结束月份 < 当前月份 → 跨月自动归档。"
                "归档标讯不再进入后续 MD 报告与 IMA 同步。")
    ws['A2'].font = Font(name="微软雅黑", size=9, color="666666")
    ws['A2'].alignment = Alignment(horizontal='left')

    row = 4
    ws.merge_cells(f'A{row}:F{row}')
    ws[f'A{row}'] = "一、分月归档统计"
    ws[f'A{row}'].font = SUBTITLE_FONT
    row += 1

    headers = ["归属月份", "条数", "已知金额(万元)", "已核实", "结果态", "归档日期"]
    for j, h in enumerate(headers, 1):
        c = ws.cell(row=row, column=j, value=h)
        c.font = HEADER_FONT
        c.fill = HEADER_FILL
        c.border = THIN_BORDER
        c.alignment = CENTER_ALIGN
    row += 1

    total_cnt = 0
    total_amt = 0.0
    for month in sorted(month_buckets.keys()):
        bids = month_buckets[month]
        cnt = len(bids)
        amt = sum(v for v in (safe_float(b.get("amount")) for b in bids) if v is not None)
        ver = sum(1 for b in bids if "已核实" in str(b.get("verified") or ""))
        res = sum(1 for b in bids if "结果" in str(b.get("type_tag") or ""))
        total_cnt += cnt
        total_amt += amt
        for j, v in enumerate([month, cnt, round(amt, 2), ver, res,
                               datetime.now().strftime("%Y-%m-%d")], 1):
            c = ws.cell(row=row, column=j, value=v)
            c.font = NORMAL_FONT
            c.border = THIN_BORDER
            c.alignment = CENTER_ALIGN if j != 1 else CENTER_ALIGN
        row += 1

    for j, v in enumerate(["合计", total_cnt, round(total_amt, 2), "", ""], 1):
        c = ws.cell(row=row, column=j, value=v)
        c.font = BOLD_FONT
        c.border = THIN_BORDER
        c.alignment = CENTER_ALIGN
    row += 2

    ws.merge_cells(f'A{row}:F{row}')
    ws[f'A{row}'] = "二、活跃池构成"
    ws[f'A{row}'].font = SUBTITLE_FONT
    row += 1
    lc = {}
    for b in active_bids:
        k = b.get("lifecycle", "active")
        lc[k] = lc.get(k, 0) + 1
    label = {
        "active": "在招/征集中（未截止）",
        "closed_pending": "已截止待结果",
        "ended": "本月已出结果公示（当月留存复盘）",
        "stale": "超期待结果（兜底归档）",
    }
    for k, v in sorted(lc.items(), key=lambda x: -x[1]):
        ws.cell(row=row, column=1, value=label.get(k, k)).font = NORMAL_FONT
        ws.cell(row=row, column=1).border = THIN_BORDER
        ws.cell(row=row, column=2, value=v).font = NORMAL_FONT
        ws.cell(row=row, column=2).border = THIN_BORDER
        ws.cell(row=row, column=2).alignment = CENTER_ALIGN
        row += 1
    ws.cell(row=row, column=1, value="活跃池合计").font = BOLD_FONT
    ws.cell(row=row, column=2, value=len(active_bids)).font = BOLD_FONT
    ws.cell(row=row, column=2).alignment = CENTER_ALIGN

    for col, w in zip("ABCDEF", [16, 12, 20, 12, 12, 16]):
        ws.column_dimensions[col].width = w
    return ws


def generate_monthly_excel(active_bids, month_buckets, date_str, output_path):
    """
    生成单文件多月工作簿（覆盖式）。返回 (活跃池条数, 归档条数, sheet 列表)。
    """
    wb = openpyxl.Workbook()
    # 首个默认 sheet 将被 build_detail_sheet 复用为「活跃池」
    build_overview_sheet(wb, active_bids, month_buckets, date_str)

    build_detail_sheet(
        wb, active_bids, date_str, sheet_name="活跃池",
        subtitle=(f"活跃池（未归档）· 共 {len(active_bids)} 条 · "
                  f"含 在招/征集中 + 已截止待结果 + 本月结果公示 · "
                  f"生成时间 {datetime.now().strftime('%Y-%m-%d %H:%M')}"),
    )

    for month in sorted(month_buckets.keys()):
        bids = month_buckets[month]
        if len(bids) < MONTH_SHEET_MIN_ROWS:
            continue
        build_detail_sheet(
            wb, bids, date_str, sheet_name=month[:31],
            subtitle=(f"归档分片 {month} · 共 {len(bids)} 条 · "
                      f"（结束月份归属本月，已出结果公示）· 可手动调整后另存"),
        )

    stats = infer_stats(active_bids)
    build_stats_sheet(wb, active_bids, stats, date_str)

    # 重排 sheet：归档总览 → 活跃池 → 各月归档 → 统计分析
    order = ["归档总览", "活跃池"] + \
            [m for m in sorted(month_buckets.keys())] + ["统计分析"]
    idx = {name: i for i, name in enumerate(order)}
    wb._sheets.sort(key=lambda s: idx.get(s.title, 999))

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return len(active_bids), sum(len(v) for v in month_buckets.values()), wb.sheetnames


def load_month_buckets(archive_dir):
    """读取 archive/bids_archive_YYYY-MM.json 全部分片，返回 {month: [bids]}。"""
    buckets = {}
    d = Path(archive_dir)
    if not d.exists():
        return buckets
    for p in sorted(d.glob("bids_archive_*.json")):
        month = p.stem.replace("bids_archive_", "")
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            print(f"   ⚠️  跳过 {p.name}: {e}")
            continue
        buckets[month] = data.get("bids", []) if isinstance(data, dict) else data
    return buckets


def generate_excel(bids, date_str, output_path):
    """Main entry: generate complete Excel report."""
    wb = openpyxl.Workbook()
    stats = infer_stats(bids)
    build_detail_sheet(wb, bids, date_str)
    build_stats_sheet(wb, bids, stats, date_str)
    wb.save(output_path)
    print(f"✅ Excel报告已生成: {output_path}")
    print(f"   总条数: {stats['total']} | 核实率: {stats['verify_rate']} | 金额合计: 约{stats['total_amount']:.0f}万")


def main():
    parser = argparse.ArgumentParser(description="金融行业网络安全标讯 Excel 报告生成")
    parser.add_argument("--date", required=True, help="目标日期 YYYYMMDD")
    parser.add_argument("--bids", required=True, help="标讯数据 JSON 文件路径（--by-month 时传活跃池 bids_latest.json）")
    parser.add_argument("--output", default=None, help="输出路径（默认自动生成）")
    parser.add_argument("--by-month", action="store_true",
                        help="多月模式：生成单文件多月 sheet 工作簿（覆盖式），替代每日全量快照")
    parser.add_argument("--archive-dir", default=None,
                        help="归档目录（默认取 config.json archive.dir 相对 output_dir）")
    args = parser.parse_args()

    # Load bids
    with open(args.bids, 'r', encoding='utf-8') as f:
        bids_data = json.load(f)

    # Allow both list and dict with 'bids' key
    if isinstance(bids_data, dict):
        bids = bids_data.get("bids", bids_data.get("data", []))
    else:
        bids = bids_data

    if not bids:
        print("❌ 标讯数据为空，无法生成 Excel")
        sys.exit(1)

    # Determine output path
    if args.output:
        output_path = args.output
    elif args.by_month:
        output_path = str(Path(args.bids).resolve().parent / "金融行业网络安全标讯数据报告.xlsx")
    else:
        date_obj = parse_date(args.date)
        output_path = f"金融行业网络安全标讯数据报告_{date_obj.strftime('%Y%m%d')}.xlsx"

    if args.by_month:
        if args.archive_dir:
            archive_dir = args.archive_dir
        else:
            cfg_path = Path(__file__).resolve().parent.parent / "config.json"
            cfg = {}
            if cfg_path.exists():
                with open(cfg_path, 'r', encoding='utf-8') as f:
                    cfg = json.load(f)
            out_dir = Path(cfg.get("output_dir", ".")).expanduser()
            archive_dir = str(out_dir / cfg.get("archive", {}).get("dir", "archive"))
        buckets = load_month_buckets(archive_dir)
        n_active, n_arch, sheets = generate_monthly_excel(bids, buckets, args.date, output_path)
        print(f"✅ 多月工作簿已生成（覆盖式）: {output_path}")
        print(f"   活跃池 {n_active} 条 | 归档 {n_arch} 条 / {len(buckets)} 个月分片")
        print(f"   sheets: {', '.join(sheets)}")
    else:
        generate_excel(bids, args.date, str(Path(output_path).resolve()))


if __name__ == "__main__":
    main()
