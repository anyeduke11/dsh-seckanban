#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_dashboard.py — 模板 + 数据注入 构建器

设计目标（取代「整页 DATA 重写」这一易损坏骨架的方式）：
  - 数据唯一真源：工作目录下的 data.json，结构 {"DATA":{...}, "SNAPSHOTS":[...]}
  - 模板：本脚本同目录的 vul_ti_template.html，内含占位符
        const DATA = __DATA_PLACEHOLDER__;
        const SNAPSHOTS = __SNAPSHOTS_PLACEHOLDER__;
  - 构建：把 data.json 的 DATA / SNAPSHOTS 以 JSON 字符串替换占位符，写出最终 HTML。
    全程只做「字符串替换 + 写文件」，绝不解析/改写 4MB 级 HTML，骨架零损坏风险。

用法：
  python3 build_dashboard.py --data data.json --out 漏洞威胁情报看板.html
  # 默认：模板取脚本同目录 vul_ti_template.html；--data 默认 ./data.json；--out 默认 ./漏洞威胁情报看板.html
"""
import json, os, sys, argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(SCRIPT_DIR, "vul_ti_template.html")

def build(data_path, out_path, template_path=TEMPLATE):
    if not os.path.exists(template_path):
        raise SystemExit("模板不存在: " + template_path)
    if not os.path.exists(data_path):
        raise SystemExit("数据文件不存在: " + data_path)

    tpl = open(template_path, encoding="utf-8").read()
    data = json.load(open(data_path, encoding="utf-8"))
    DATA = data.get("DATA", {})
    SNAPSHOTS = data.get("SNAPSHOTS", [])

    # 转 JSON 并转义 < 为 \u003c，避免数据中的 </script> 或 < 破坏脚本上下文
    data_js = json.dumps(DATA, ensure_ascii=False).replace("<", "\\u003c")
    snap_js = json.dumps(SNAPSHOTS, ensure_ascii=False).replace("<", "\\u003c")

    if "__DATA_PLACEHOLDER__" not in tpl or "__SNAPSHOTS_PLACEHOLDER__" not in tpl:
        raise SystemExit("模板缺少占位符 __DATA_PLACEHOLDER__ / __SNAPSHOTS_PLACEHOLDER__")

    html = (tpl
            .replace("__DATA_PLACEHOLDER__", data_js)
            .replace("__SNAPSHOTS_PLACEHOLDER__", snap_js))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    open(out_path, "w", encoding="utf-8").write(html)
    print(f"[build] 已生成看板: {out_path}")
    print(f"[build] DATA 漏洞={len(DATA.get('vulns', []))} 快照数={len(SNAPSHOTS)} 体积={os.path.getsize(out_path)//1024}KB")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="模板+数据注入构建漏洞看板")
    p.add_argument("--data", default="data.json", help="data.json 路径（默认 ./data.json）")
    p.add_argument("--out", default="漏洞威胁情报看板.html", help="输出 HTML 路径")
    p.add_argument("--template", default=TEMPLATE, help="模板 HTML 路径")
    a = p.parse_args()
    build(a.data, a.out, a.template)
