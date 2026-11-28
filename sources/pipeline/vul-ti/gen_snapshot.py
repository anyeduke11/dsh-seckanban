#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_snapshot.py — 漏洞与威胁情报看板「历史快照」生成器（模板 + 数据注入版）

新版机制（取代「重写 HTML 内 SNAPSHOTS 块」）：
  1. 数据源唯一真源：工作目录 data.json，结构 {"DATA":{...}, "SNAPSHOTS":[...]}。
  2. 本脚本：读取 data.json，将当日 DATA 快照按日期去重、保留最近 N 个，写回 data.json。
  3. 调用 build_dashboard.py 从模板重新生成 HTML（安全，无骨架损坏风险）。

用法：
  python3 gen_snapshot.py <看板HTML路径> [--keep 10]
  （HTML 路径仅用于定位工作目录与兜底从 HTML 重建 data.json；正常情况直接读 data.json）
"""
import sys, os, re, json, subprocess, argparse

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
KEEP = 10

def load_data_json(work_dir):
    """优先读 data.json；缺失则从 HTML 兜底抽取并落盘。"""
    p = os.path.join(work_dir, "data.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    # 兜底：用 node 从 HTML 解析 DATA / SNAPSHOTS
    html = open(os.path.join(work_dir, "漏洞威胁情报看板.html"), encoding="utf-8").read()
    node = subprocess.run(
        ["node", "-e",
         "const fs=require('fs');const h=fs.readFileSync(process.argv[1],'utf8');"
         "function ex(m){const i=h.indexOf(m);const j=h.indexOf('{',i);let d=0;"
         "for(let k=j;k<h.length;k++){const c=h[k];if(c==='{')d++;else if(c==='}'){d--;if(d===0)return h.slice(j,k+1);}}}"
         "function ea(m){const i=h.indexOf(m);const j=h.indexOf('[',i);let d=0;"
         "for(let k=j;k<h.length;k++){const c=h[k];if(c==='[')d++;else if(c===']'){d--;if(d===0)return h.slice(j,k+1);}}}"
         "process.stdout.write(JSON.stringify({DATA:JSON.parse(ex('const DATA =')),SNAPSHOTS:JSON.parse(ea('const SNAPSHOTS ='))}));",
         os.path.join(work_dir, "漏洞威胁情报看板.html")],
        capture_output=True, text=True, timeout=60)
    if node.returncode != 0:
        raise SystemExit("从 HTML 兜底解析失败: " + node.stderr[:200])
    data = json.loads(node.stdout)
    json.dump(data, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    return data

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html_path")
    ap.add_argument("--keep", type=int, default=KEEP)
    a = ap.parse_args()
    work_dir = os.path.dirname(os.path.abspath(a.html_path))
    keep = a.keep

    data = load_data_json(work_dir)
    DATA = data.setdefault("DATA", {})
    SNAPSHOTS = data.setdefault("SNAPSHOTS", [])

    update_time = DATA.get("updateTime", "")
    date = update_time.split(" ")[0] if update_time else ""
    label = update_time or date or "未知"
    if not date:
        print("⚠ 未取到 updateTime，跳过快照写入"); sys.exit(0)

    SNAPSHOTS = [s for s in SNAPSHOTS if s.get("date") != date]
    SNAPSHOTS.append({"date": date, "label": label, "snapshot": DATA})
    SNAPSHOTS = SNAPSHOTS[-keep:]

    data["SNAPSHOTS"] = SNAPSHOTS
    json.dump(data, open(os.path.join(work_dir, "data.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("✓ 历史快照已同步：", date, "｜共", len(SNAPSHOTS), "个（保留最近", keep, "个）")

    # 重新构建 HTML（模板 + 数据注入）
    build = os.path.join(SCRIPT_DIR, "build_dashboard.py")
    r = subprocess.run([sys.executable, build, "--data", os.path.join(work_dir, "data.json"),
                       "--out", a.html_path], capture_output=True, text=True, timeout=120)
    print(r.stdout.strip())
    if r.returncode != 0:
        print("[build] 失败(非致命):", r.stderr.strip()[:300])

if __name__ == "__main__":
    main()
