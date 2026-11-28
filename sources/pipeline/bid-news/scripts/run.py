#!/usr/bin/env python3
"""
网安标讯采集主流程入口
用法：python3 run.py --date YYYYMMDD [--skip-ima] [--skip-excel] [--dry-run]

此脚本为流程编排脚本，实际采集工作由 WorkBuddy AI 执行。
脚本负责：参数校验 → 目录准备 → 输出路径计算 → 引导 AI 按 SKILL.md 步骤执行。

所有默认路径统一由 ../config.json 管理，更换环境只需修改该文件。
"""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Skill root directory (one level up from scripts/)
SKILL_DIR = Path(__file__).resolve().parent.parent


def load_config():
    """Load config.json from skill root; fall back to defaults if missing."""
    config_path = SKILL_DIR / "config.json"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    print("⚠️  config.json 未找到，使用内置默认值")
    return {}


def resolve_path(raw):
    """Resolve '~' and relative paths to absolute."""
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def get_defaults():
    """Compute defaults from config.json (with fallbacks)."""
    cfg = load_config()
    output_dir = resolve_path(cfg.get("output_dir", "~/WorkBuddy/Claw"))
    auto_cfg = cfg.get("automation", {})
    auto_memory = resolve_path(auto_cfg.get("memory_path", ""))
    memory_dir = resolve_path(auto_cfg.get("memory_dir", ""))
    return output_dir, auto_memory, memory_dir


# Load defaults ONCE at module level
DEFAULT_OUTPUT_DIR, AUTOMATION_MEMORY, MEMORY_DIR = get_defaults()


def validate_date(date_str):
    """Validate and parse YYYYMMDD format."""
    try:
        dt = datetime.strptime(date_str, "%Y%m%d")
        if dt.year < 2020 or dt.year > 2030:
            raise ValueError(f"日期年份异常: {dt.year}")
        return dt
    except ValueError as e:
        print(f"❌ 日期格式错误: {e}")
        print("   正确格式: YYYYMMDD (如 20260525)")
        sys.exit(1)


def ensure_dir(path):
    """Ensure output directory exists."""
    path = Path(path)
    if not path.exists():
        print(f"📁 创建输出目录: {path}")
        path.mkdir(parents=True, exist_ok=True)
    return path


def compute_paths(date_str, output_dir):
    """Compute all output file paths for a given date (v1.9.1: 对齐单文件/简报架构)."""
    date_obj = validate_date(date_str)
    start_date = date_obj - timedelta(days=5)
    date_fmt = date_obj.strftime("%Y%m%d")
    date_display = date_obj.strftime("%Y-%m-%d")

    output_dir = ensure_dir(output_dir)

    # 报告文件名优先取 config.json → report_display，缺失时回退内置模板
    disp_cfg = load_config().get("report_display", {}) or {}
    report_tpl = disp_cfg.get("report_name", "金融行业网络安全标讯收集报告_{date}.md")
    brief_tpl = disp_cfg.get("brief_report_name", "金融行业网络安全标讯简报_{date}.md")

    return {
        "date": date_str,
        "date_display": date_display,
        "start_date": start_date.strftime("%Y-%m-%d"),
        "end_date": date_display,
        # 唯一数据源（覆盖式）：Step 4.5/5 产出，Step 6/7/8 统一以它为输入
        "bids_latest": str(output_dir / "bids_latest.json"),
        # Step 6a 全量活跃池报告（本地留档，不同步 IMA）
        "md_report": str(output_dir / report_tpl.format(date=date_fmt)),
        # Step 6b 精简简报（IMA 同步专用）
        "brief_report": str(output_dir / brief_tpl.format(date=date_fmt)),
        # Step 7 单文件 · 多月 sheet（覆盖式，不再每日新增快照）
        "excel_report": str(output_dir / "金融行业网络安全标讯数据报告.xlsx"),
        # Step 6b 看板 + 日报（覆盖式）
        "dashboard": str(output_dir / "标讯看板.html"),
        "daily_report": str(output_dir / f"标讯跟踪日报_{date_display}.md"),
        "archive_dir": str(output_dir / "archive"),
        "output_dir": str(output_dir),
        "memory_daily": str(MEMORY_DIR / f"{date_fmt[:4]}-{date_fmt[4:6]}-{date_fmt[6:]}.md") if MEMORY_DIR else None,
        "automation_memory": str(AUTOMATION_MEMORY) if AUTOMATION_MEMORY else None,
    }


def print_execution_plan(paths, flags):
    """Print execution plan summary."""
    print("=" * 60)
    print("  网安标讯采集 — 执行计划")
    print("=" * 60)
    print(f"  目标日期: {paths['date_display']}")
    print(f"  采集周期: {paths['start_date']} ~ {paths['end_date']}")
    print(f"  输出目录: {paths['output_dir']}")
    print(f"  活跃池:   {paths['bids_latest']}")
    print(f"  全量报告: {paths['md_report']}")
    print(f"  IMA简报:  {paths['brief_report']}")
    print(f"  Excel:    {paths['excel_report']}")
    print(f"  看板:     {paths['dashboard']}")
    print(f"  日报:     {paths['daily_report']}")
    if paths.get('memory_daily'):
        print(f"  记忆:     {paths['memory_daily']}")
    if paths.get('automation_memory'):
        print(f"  自动化:   {paths['automation_memory']}")
    print(f"  IMA同步:  {'❌ 跳过' if flags.get('skip_ima') else '✅ 执行'}")
    print(f"  Excel:    {'❌ 跳过' if flags.get('skip_excel') else '✅ 执行'}")
    print(f"  模式:     {'🔍 DRY RUN' if flags.get('dry_run') else '🚀 正式执行'}")
    print("=" * 60)


def print_step_guide():
    """Print the 9-step execution guide for the AI (v1.9.1)."""
    print("""
📋 请按以下 9 步流程执行采集（v1.9.1）：

  Step 1 — 确定日期范围（当日 + 前5天）
  Step 2 — 多渠道搜索采集（40+渠道，四线关键词体系）
  Step 3 — 信息提取与分类（12字段 + 4分类）
  Step 4 — 链接核实（目标 ≥ 85%）
  Step 4.5 — ★每日增量合并（merge_daily.py：打标+归档+覆盖写活跃池）
  Step 5 — 生命周期标注与月度归档 → bids_latest.json（archive_manager.py）
  Step 6 — 生成 Markdown 报告：6a 全量留档（8段式）/ 6b 精简简报 --brief（IMA 用）
  Step 6b — 生成看板与跟踪日报（build_dashboard.py）
  Step 7 — 生成 Excel 报告（单文件 · 多月 sheet，gen_excel.py --by-month）
  Step 8 — 同步 IMA 笔记本（同步**简报**，体积门禁 32000 字符，ima_sync.py）
  Step 9 — ★采集健康度自检（health_check.py，退出码 0/1/2）

⚠️  Step 4.5 / 5 必须先于 Step 6/7/8 —— 归档标讯不得再进入 MD 与 IMA 产出。
⚠️  严禁自建 merge_YYYYMMDD.py，严禁产出 bids_YYYYMMDD.json（根目录纪律）。
⚠️  Step 9 出现 P0（当日无新增 / 归档分片损坏）须中断发布并告警。

详细步骤见 SKILL.md 和 references/ 目录。
""")


def main():
    parser = argparse.ArgumentParser(
        description="网安标讯采集主流程 — 金融行业网络安全标讯每日采集",
        epilog="详细文档见 SKILL.md"
    )
    parser.add_argument("--date", required=True, help="目标日期 YYYYMMDD（如 20260525）")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="输出目录")
    parser.add_argument("--skip-ima", action="store_true", help="跳过 IMA 同步")
    parser.add_argument("--skip-excel", action="store_true", help="跳过 Excel 生成")
    parser.add_argument("--dry-run", action="store_true", help="仅打印计划，不实际执行")
    args = parser.parse_args()

    # Validate and compute
    paths = compute_paths(args.date, args.output_dir)
    flags = {
        "skip_ima": args.skip_ima,
        "skip_excel": args.skip_excel,
        "dry_run": args.dry_run,
    }

    # Print plan
    print_execution_plan(paths, flags)

    if args.dry_run:
        print("\n🔍 DRY RUN 模式 — 仅打印计划，不执行采集")
        print_step_guide()
        return

    # Print guide
    print_step_guide()

    # Print config source for transparency
    cfg_path = SKILL_DIR / "config.json"
    if cfg_path.exists():
        print(f"\n📋 配置来源: {cfg_path}")

    # Return paths for AI to use
    print("\n📌 AI 请使用以下路径变量：")
    for key, val in paths.items():
        print(f"   {key} = {val}")

    print("\n✅ 准备就绪，开始执行采集...")


if __name__ == "__main__":
    main()
