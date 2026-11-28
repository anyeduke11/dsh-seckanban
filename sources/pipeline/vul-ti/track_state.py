#!/usr/bin/env python3
"""
vul-ti state tracker — 记录 vul-ti Skill 每次执行的成果，
支持增量追加（不覆盖已有数据）。

用法（由 WorkBuddy 编排调用）：

  1) 读取状态：
     python3 track_state.py read --dir 漏洞情报_2026W28/

  2) 写入状态（自动更新 collected 集合）：
     python3 track_state.py write --dir 漏洞情报_2026W28/ --json '{"last_week":"2026W29"}'

  3) 批量追加 CVEs / WeChat URLs / 勒索键 / APT键 / 泄露键：
     python3 track_state.py append --dir 漏洞情报_2026W28/ --cve '["CVE-2026-99999"]'
     python3 track_state.py append --dir 漏洞情报_2026W28/ --wechat '["https://..."]'

  4) 检查哪些 CVE / WeChat 尚未收集（增量过滤）：
     python3 track_state.py diff --dir 漏洞情报_2026W28/ --all-cves '[...]' --all-wechat '[...]'
     返回 {"new_cves":[...], "new_wechat":[...]}

  5) 合并数据：给定 DATA 对象和当前 vulns/ransom/leaks/kev/wechat 数组，
     返回去重合并后的新 DATA（vulns 按 cveId, wechat 按 url, 其他按 ttl+tag）。
     python3 track_state.py merge --dir 漏洞情报_2026W28/ --json '{"existing":...,"new":...}'
"""

import json, sys, os, argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path

CST = timezone(timedelta(hours=8))
STATE_FILENAME = ".vul_ti_state.json"

DEFAULT_STATE = {
    "version": 1,
    "last_run": None,             # ISO 8601 含时区
    "last_week": None,            # e.g. "2026W28"
    "collected_cves": [],         # str[]
    "collected_wechat_urls": [],  # str[]  URL
    "collected_ransom_keys": [],  # str[]  ttl+tag hash
    "collected_apt_keys": [],
    "collected_leak_keys": [],
    "latest_vuln_count": 0,
    "latest_wechat_count": 0,
    "initial_run": True,
}

# ── 工具函数 ──────────────────────────────────────────────

def _state_path(work_dir: str) -> str:
    return str(Path(work_dir).resolve() / STATE_FILENAME)


def read_state(work_dir: str) -> dict:
    """读取状态文件，不存在时返回默认空状态。"""
    fp = _state_path(work_dir)
    if not os.path.exists(fp):
        s = dict(DEFAULT_STATE)
        s["last_run"] = None
        return s
    try:
        with open(fp, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[warn] 状态文件损坏({e})，重置为空状态", file=sys.stderr)
        s = dict(DEFAULT_STATE)
        s["last_run"] = None
        return s


def write_state(work_dir: str, state: dict):
    """将 state 写入状态文件。"""
    fp = _state_path(work_dir)
    # 保证父目录存在
    Path(fp).parent.mkdir(parents=True, exist_ok=True)
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    print(f"[ok] 状态已写入 {fp}")


def _set_list(li: list) -> set:
    """去重并返回 set，用于 dedup 比较。"""
    return set(li)


# ── 增量 Diff ─────────────────────────────────────────────

def diff_cves(state: dict, all_cves: list) -> list:
    """返回 all_cves 中未在 collected_cves 里的新 CVE ID。"""
    collected = _set_list(state.get("collected_cves", []))
    return [c for c in all_cves if c not in collected]


def diff_wechat(state: dict, all_wechat: list) -> list:
    """返回未收集的微信文章（按 URL 去重）。"""
    collected = _set_list(state.get("collected_wechat_urls", []))
    return [w for w in all_wechat if w.get("url") not in collected]


def diff_ransom(state: dict, all_items: list) -> list:
    collected = _set_list(state.get("collected_ransom_keys", []))
    return [i for i in all_items if _item_key(i, "ransom") not in collected]

def diff_apt(state: dict, all_items: list) -> list:
    collected = _set_list(state.get("collected_apt_keys", []))
    return [i for i in all_items if _item_key(i, "apt") not in collected]

def diff_leak(state: dict, all_items: list) -> list:
    collected = _set_list(state.get("collected_leak_keys", []))
    return [i for i in all_items if _item_key(i, "leak") not in collected]


def _item_key(item: dict, kind: str) -> str:
    """为威胁情报条目生成唯一 key（ttl + tag 或 ttl + sz）。"""
    ttl = item.get("ttl", "")
    tag = item.get("tag", "") or item.get("sz", "")
    return f"{kind}::{ttl}::{tag}"


def full_diff(state: dict, all_cves: list = None, all_wechat: list = None,
              all_ransom: list = None, all_apt: list = None, all_leak: list = None) -> dict:
    """计算所有类目的增量。"""
    return {
        "new_cves": diff_cves(state, all_cves or []),
        "new_wechat": diff_wechat(state, all_wechat or []),
        "new_ransom": diff_ransom(state, all_ransom or []),
        "new_apt": diff_apt(state, all_apt or []),
        "new_leak": diff_leak(state, all_leak or []),
    }


# ── 合并 ──────────────────────────────────────────────────

def merge_vulns(existing: list, new_items: list) -> list:
    """合并漏洞列表，按 id 去重。"""
    ids = {v.get("id", "") for v in existing}
    merged = list(existing)
    for v in new_items:
        if v.get("id", "") not in ids:
            merged.append(v)
            ids.add(v.get("id", ""))
    return merged


def merge_wechat(existing: list, new_items: list) -> list:
    """合并微信文章列表，按 url 去重。"""
    urls = {w.get("url", "") for w in existing}
    merged = list(existing)
    for w in new_items:
        if w.get("url", "") not in urls:
            merged.append(w)
            urls.add(w.get("url", ""))
    return merged


def merge_intel(existing: list, new_items: list, kind: str) -> list:
    """合并威胁情报（勒索/APT/泄露），按 _item_key 去重。"""
    keys = {_item_key(i, kind) for i in existing}
    merged = list(existing)
    for i in new_items:
        k = _item_key(i, kind)
        if k not in keys:
            merged.append(i)
            keys.add(k)
    return merged


# ── CLI ───────────────────────────────────────────────────

def cmd_read(args):
    state = read_state(args.dir)
    print(json.dumps(state, ensure_ascii=False, indent=2))


def cmd_write(args):
    state = read_state(args.dir)
    updates = json.loads(args.json)
    # 自动更新 last_run
    if "last_run" not in updates:
        updates["last_run"] = datetime.now(CST).isoformat()
    # 第一次写入时清除 initial_run
    if state.get("initial_run"):
        updates["initial_run"] = False
    state.update(updates)
    write_state(args.dir, state)


def cmd_append(args):
    state = read_state(args.dir)
    now = datetime.now(CST).isoformat()
    updated = False

    if args.cve:
        new_cves = json.loads(args.cve)
        existing = _set_list(state.get("collected_cves", []))
        added = [c for c in new_cves if c not in existing]
        if added:
            state["collected_cves"] = list(existing | set(added))
            print(f"[+] 新增 CVE: {len(added)} 条", file=sys.stderr)
            updated = True

    if args.wechat:
        new_wechat = json.loads(args.wechat)
        existing = _set_list(state.get("collected_wechat_urls", []))
        added = [u for u in new_wechat if u not in existing]
        if added:
            state["collected_wechat_urls"] = list(existing | set(added))
            print(f"[+] 新增 WeChat URL: {len(added)} 条", file=sys.stderr)
            updated = True

    if args.intel:
        # intel 格式: {"kind":"ransom","keys":["key1","key2"]}
        intel = json.loads(args.intel)
        kind = intel.get("kind", "ransom")
        new_keys = intel.get("keys", [])
        state_key = f"collected_{kind}_keys"
        existing = _set_list(state.get(state_key, []))
        added = [k for k in new_keys if k not in existing]
        if added:
            state[state_key] = list(existing | set(added))
            print(f"[+] 新增 {kind} key: {len(added)} 条", file=sys.stderr)
            updated = True

    if args.counts:
        counts = json.loads(args.counts)
        state.update(counts)

    if updated:
        state["last_run"] = now
    write_state(args.dir, state)


def cmd_diff(args):
    state = read_state(args.dir)
    all_cves = json.loads(args.all_cves) if args.all_cves else []
    all_wechat = json.loads(args.all_wechat) if args.all_wechat else []
    all_ransom = json.loads(args.all_ransom) if args.all_ransom else []
    all_apt = json.loads(args.all_apt) if args.all_apt else []
    all_leak = json.loads(args.all_leak) if args.all_leak else []
    result = full_diff(state, all_cves, all_wechat, all_ransom, all_apt, all_leak)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_merge(args):
    data = json.loads(args.json)
    existing = data.get("existing", {})
    new_items = data.get("new", {})

    result = {}
    for key in ["vulns", "ransom", "leaks", "kev"]:
        ex = existing.get(key, [])
        nw = new_items.get(key, [])
        if key == "vulns":
            result[key] = merge_vulns(ex, nw)
        elif key == "kev":
            result[key] = merge_vulns(ex, nw)  # KEV 也按 id 去重
        elif key in ("ransom", "leaks"):
            # 区分勒索和泄露
            kind = "ransom" if key == "ransom" else "leak"
            result[key] = merge_intel(ex, nw, kind)
        else:
            result[key] = ex + [x for x in nw if x not in ex]
    result["wechat"] = merge_wechat(existing.get("wechat", []), new_items.get("wechat", []))
    # 保留其他字段
    for k in existing:
        if k not in result:
            result[k] = existing[k]
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser(description="vul-ti 状态跟踪")
    sub = p.add_subparsers(dest="command")

    # read
    r = sub.add_parser("read", help="读取状态")
    r.add_argument("--dir", required=True)

    # write
    w = sub.add_parser("write", help="写入/更新状态")
    w.add_argument("--dir", required=True)
    w.add_argument("--json", required=True, help="要更新的字段（JSON 对象）")

    # append
    a = sub.add_parser("append", help="追加收集记录")
    a.add_argument("--dir", required=True)
    a.add_argument("--cve", help='新 CVE 数组 JSON: ["CVE-xxx"]')
    a.add_argument("--wechat", help='新 WeChat URL 数组 JSON')
    a.add_argument("--intel", help='新威胁情报 keys: {"kind":"ransom","keys":["k1"]}')
    a.add_argument("--counts", help='更新统计字段 JSON: {"latest_vuln_count":5}')

    # diff
    d = sub.add_parser("diff", help="计算增量差异")
    d.add_argument("--dir", required=True)
    d.add_argument("--all-cves", help="全部 CVE 数组 JSON")
    d.add_argument("--all-wechat", help="全部 WeChat 数组 JSON（含 url 字段）")
    d.add_argument("--all-ransom", help="全部勒索条目数组 JSON")
    d.add_argument("--all-apt", help="全部 APT 条目数组 JSON")
    d.add_argument("--all-leak", help="全部泄露条目数组 JSON")

    # merge
    m = sub.add_parser("merge", help="合并现有与新数据（去重）")
    m.add_argument("--dir", required=True)
    m.add_argument("--json", required=True, help='{"existing":{...},"new":{...}}')

    args = p.parse_args()
    if args.command == "read":
        cmd_read(args)
    elif args.command == "write":
        cmd_write(args)
    elif args.command == "append":
        cmd_append(args)
    elif args.command == "diff":
        cmd_diff(args)
    elif args.command == "merge":
        cmd_merge(args)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
