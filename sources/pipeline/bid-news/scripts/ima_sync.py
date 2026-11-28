#!/usr/bin/env python3
"""
IMA 同步脚本 — 将 Markdown 报告同步到 IMA「招标资讯」笔记本
用法：python3 ima_sync.py --date YYYYMMDD --report /path/to/report.md [--dry-run] [--force-resync] [--max-chars N]

IMA notebook ID、认证环境变量名等配置统一由 ../config.json 管理。

--- v1.7.0（2026-09-22）修复「同一天出现多篇重复标讯」---
旧版行为：内容超过 max_content_len 时固定拆成 2 篇（主报告 + 附表），且每块各自 import_doc
          新建一篇笔记。当报告体积增长到 >90K 后，第二块仍远超单篇上限，上游只能自行切块，
          于是同一份报告被切成 N 个同名碎片卡片，在 IMA 列表里呈现为「一天内多条重复标讯」。

新版行为（三重修复）：
  1. 分块：章节感知的循环贪心切分（优先 '## ' 标题边界，其次段落/换行边界），
     循环装箱直到每块 <= max_content_len；不再固定 2 篇。
  2. 合篇：首块 import_doc 创建笔记并取得 doc_id，其余块用 append_doc **追加到同一篇**，
     最终在 IMA 中仍是一篇完整报告（而非 N 篇碎片）。
  3. 幂等：本地 .ima_sync_state.json 记录 date + content_hash + doc_id，
     同一天重复运行直接跳过，杜绝「重跑一次再多出 N 篇」。
     内容有变化时默认也跳过（避免产生第二篇），需显式 --force-resync 才重建。

降级策略：append_doc 失败时自动降级为该块独立 import_doc（标题带 (i/N) 序号），
          保证内容不丢失且碎片可区分，同时记录全部 doc_id 供手动清理。

--- v1.8.0（2026-10-12）新增「体积门禁」---
2026-10-12 审计：日报报告已累积至 210KB，单篇 IMA 笔记正文约 21 万字，根因是
「全量快照直灌 IMA」。本版新增第 4 重修复：报告字符数超过 size_guard_chars
（config.json → ima.size_guard_chars，v1.9.0 起默认 32000）即**拒绝同步**并提示先跑归档，
迫使上游只把「精简简报」送入 IMA。确需强行同步用 --force-size。
配套改造：archive_manager.py（按结束月份归档）+ gen_md.py（默认全量活跃池 / --brief 简报）。
"""
import os
import sys
import json
import hashlib
import argparse
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

# Skill root directory
SKILL_DIR = Path(__file__).resolve().parent.parent

# 幂等状态文件（记录 date -> content_hash / doc_ids），与 config.json 同级
STATE_PATH = SKILL_DIR / ".ima_sync_state.json"

API_BASE = "https://ima.qq.com/openapi/note/v1"


def load_config():
    """Load config.json from skill root."""
    config_path = SKILL_DIR / "config.json"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def get_ima_config():
    """Extract IMA configuration from config.json (with fallbacks)."""
    cfg = load_config()
    ima_cfg = cfg.get("ima", {})
    return {
        "folder_id": ima_cfg.get("folder_id", "folder501cdca62d6a2952"),
        "env_client_id": ima_cfg.get("env_client_id", "IMA_OPENAPI_CLIENTID"),
        "env_api_key": ima_cfg.get("env_api_key", "IMA_OPENAPI_APIKEY"),
        "max_content_len": ima_cfg.get("max_content_len", 45000),
        # v1.8.0 体积门禁 / v1.9.0 下调至 32000：IMA 只同步「精简简报」（约 15K 字符），
        # 全量活跃池报告（60-70K）应被拦截。
        "size_guard_chars": ima_cfg.get("size_guard_chars", 32000),
    }


# Load IMA config once
IMA_CONFIG = get_ima_config()
MAX_CONTENT_LEN = IMA_CONFIG["max_content_len"]
SIZE_GUARD_CHARS = IMA_CONFIG["size_guard_chars"]


def load_env():
    """Load IMA credentials from environment (requires prior source of ~/.zshrc)."""
    client_id = os.environ.get(IMA_CONFIG["env_client_id"], "")
    api_key = os.environ.get(IMA_CONFIG["env_api_key"], "")
    if not client_id or not api_key:
        print("⚠️  IMA 凭证未找到，尝试 source ~/.zshrc ...")
        # This won't help in a subprocess but clarifies the requirement
        print("   请在运行前执行: source ~/.zshrc")
    return client_id, api_key


# ---------------------------------------------------------------- state (幂等)

def load_state():
    if STATE_PATH.exists():
        try:
            with open(STATE_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_state(state):
    try:
        with open(STATE_PATH, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
    except Exception as e:
        print(f"   ⚠️  幂等状态写入失败（不影响本次同步）: {e}")


def state_key(date_str):
    return f"{date_str}:{IMA_CONFIG['folder_id']}"


# ---------------------------------------------------------------- 分块（核心修复 1）

def split_content(content, max_len):
    """
    章节感知的循环贪心切分。

    优先在 '## ' 标题边界切分，其次 '\n\n' 段落边界，再次单个换行，最后硬切。
    循环装箱，保证每块长度 <= max_len（唯一例外：单个不可分段落本身超限时硬切）。

    返回：[chunk_str, ...]（不含标题前缀）
    """
    if len(content) <= max_len:
        return [content]

    # 预计算所有 '## ' 标题行的起始偏移，作为天然切点
    cuts = []
    pos = 0
    for line in content.split('\n'):
        if line.startswith('## ') and pos > 200:
            cuts.append(pos)
        pos += len(line) + 1

    chunks = []
    start = 0
    n = len(content)

    while start < n:
        # 剩余内容可整块收下
        if n - start <= max_len:
            piece = content[start:].strip('\n')
            if piece:
                chunks.append(piece)
            break

        hard = start + max_len

        # 1) '## ' 标题边界（取最靠后的合法切点，块尽量满）
        cand = [c for c in cuts if start + 500 < c <= hard]
        cut = max(cand) if cand else None

        # 2) 段落边界
        if cut is None:
            c2 = content.rfind('\n\n', start + 1000, hard)
            cut = c2 if c2 > start + 500 else None

        # 3) 单换行边界
        if cut is None:
            c3 = content.rfind('\n', start + 1000, hard)
            cut = c3 if c3 > start + 500 else None

        # 4) 硬切（无法找到合适边界）
        if cut is None:
            cut = hard

        piece = content[start:cut].strip('\n')
        if piece:
            chunks.append(piece)

        start = cut
        while start < n and content[start] == '\n':
            start += 1

    return chunks


# ---------------------------------------------------------------- IMA API

def _post(url, payload, client_id, api_key, timeout=90):
    """统一 POST 封装。返回 (ok, data, error)。"""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers={
            "Content-Type": "application/json",
            "ima-openapi-clientid": client_id,
            "ima-openapi-apikey": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read().decode('utf-8'))
            code = result.get("code", -1)
            if code == 0:
                return True, result.get("data", {}) or {}, None
            return False, None, f"code={code}, msg={result.get('msg', 'unknown')}"
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'ignore') if e.fp else ""
        return False, None, f"HTTP {e.code}: {body[:200]}"
    except Exception as e:
        return False, None, str(e)


def import_doc(content, client_id, api_key):
    """新建一篇笔记。返回 (ok, doc_id, error)。"""
    ok, data, err = _post(
        f"{API_BASE}/import_doc",
        {
            "content_format": 1,
            "content": content,
            "folder_id": IMA_CONFIG["folder_id"],
        },
        client_id, api_key,
    )
    if not ok:
        return False, None, err
    doc_id = data.get("note_id") or data.get("doc_id") or "unknown"
    return True, doc_id, None


def append_doc(doc_id, content, client_id, api_key):
    """追加内容到已有笔记（核心修复 2：多块合一篇）。返回 (ok, error)。"""
    ok, _data, err = _post(
        f"{API_BASE}/append_doc",
        {"doc_id": doc_id, "content_format": 1, "content": content},
        client_id, api_key,
    )
    return ok, err


# ---------------------------------------------------------------- main

def main():
    parser = argparse.ArgumentParser(description="IMA 笔记本同步脚本")
    parser.add_argument("--date", required=True, help="目标日期 YYYYMMDD")
    parser.add_argument("--report", required=True, help="Markdown 报告文件路径")
    parser.add_argument("--dry-run", action="store_true", help="仅预览，不实际发送")
    parser.add_argument("--force-resync", action="store_true",
                        help="忽略幂等闸门强制重新导入（会新建笔记，旧笔记需手动清理）")
    parser.add_argument("--max-chars", type=int, default=MAX_CONTENT_LEN,
                        help=f"单块最大字符数（默认取 config.json: {MAX_CONTENT_LEN}）")
    parser.add_argument("--size-guard", type=int, default=SIZE_GUARD_CHARS,
                        help=f"体积门禁：报告字符数上限（默认 {SIZE_GUARD_CHARS}，0=关闭）")
    parser.add_argument("--force-size", action="store_true",
                        help="突破体积门禁强制同步（不推荐：会造成 IMA 笔记膨胀）")
    args = parser.parse_args()

    # Format date
    date_obj = datetime.strptime(args.date, "%Y%m%d")
    title_line = f"# Workbuddy金融网安标讯-{date_obj.strftime('%Y-%m-%d')}"
    title_prefix = title_line + "\n\n"
    base_title = f"Workbuddy金融网安标讯-{date_obj.strftime('%Y-%m-%d')}"

    # Read report
    report_path = Path(args.report)
    if not report_path.exists():
        print(f"❌ 报告文件不存在: {args.report}")
        sys.exit(1)

    with open(report_path, 'r', encoding='utf-8') as f:
        body = f.read()

    full_content = title_prefix + body
    content_hash = hashlib.sha256(full_content.encode('utf-8')).hexdigest()[:16]

    # ---------------- 体积门禁（核心修复 4，v1.8.0） ----------------
    # 2026-10-12 审计：日报报告已累积至 210KB / 单篇 IMA 笔记 21 万字，根因是
    # 「全量快照」直灌 IMA。改为：报告只承载**活跃池**（未归档标讯），并在此处加硬门禁。
    body_len = len(body)
    if args.size_guard and body_len > args.size_guard and not args.force_size:
        print(f"🚫 体积门禁拦截：报告正文 {body_len:,} 字符 > 上限 {args.size_guard:,}")
        print(f"   文件: {report_path}")
        print("   这通常意味着报告仍是「全量快照」而非「活跃池」。请按以下顺序处理：")
        print("     1) 运行 archive_manager.py --date YYYYMMDD   → 归档已结束标讯，产出 bids_latest.json")
        print("     2) 用 bids_latest.json 重新生成报告（gen_md.py）→ 体积应收敛到活跃池量级")
        print("     3) 如确需强制同步：--force-size（会造成 IMA 笔记膨胀，不推荐）")
        print(f"   如需调整门禁阈值：--size-guard N（当前 config.json: {SIZE_GUARD_CHARS}）")
        sys.exit(2)

    # ---------------- 幂等闸门（核心修复 3） ----------------
    state = load_state()
    key = state_key(args.date)
    prev = state.get(key)

    if prev and not args.force_resync:
        if prev.get("hash") == content_hash:
            print(f"⏭️  {args.date} 内容未变化，此前已同步过 → 跳过（doc_id={prev.get('doc_id')}）")
            print(f"   幂等闸门生效，不会产生重复笔记。")
            return
        print(f"⏭️  {args.date} 此前已同步过（doc_id={prev.get('doc_id')}），但报告内容已变化。")
        print(f"   为避免同一日期产生第二篇笔记，默认跳过。")
        print(f"   如需覆盖式重发：--force-resync（会新建笔记，旧的需手动删除）")
        return

    if prev and args.force_resync:
        print(f"⚠️  --force-resync 已启用：将新建笔记。")
        print(f"   历史 note_id={prev.get('doc_id')} 会残留，需到 IMA 手动清理。")

    # ---------------- 分块 ----------------
    chunks = split_content(full_content, args.max_chars)

    # 首块带标题行，其余块为纯内容
    payloads = [chunks[0]] + chunks[1:]

    print(f"📤 IMA 同步{'（DRY RUN）' if args.dry_run else ''}")
    print(f"   标题:     {base_title}")
    print(f"   笔记本:   {IMA_CONFIG['folder_id']}")
    print(f"   内容长度: {len(full_content)} 字符 / 单块上限 {args.max_chars}")
    print(f"   分块:     {len(chunks)} 块 → {'合并为 1 篇（import + append）' if len(chunks) > 1 else '单篇 import'}")
    if len(chunks) > 1:
        for i, c in enumerate(chunks, 1):
            print(f"      - 块{i}/{len(chunks)}: {len(c):>6} 字符  起始: {c[:34].replace(chr(10), ' ')!r}")
    print(f"   内容指纹: {content_hash}")

    if args.dry_run:
        print("🔍 DRY RUN 完成（未实际发送）")
        return

    # Load credentials
    client_id, api_key = load_env()
    if not client_id or not api_key:
        print("❌ 无法获取 IMA 凭证，请确保已 source ~/.zshrc")
        sys.exit(1)

    # ---------------- 上传：首块 import，余块 append ----------------
    ok, doc_id, err = import_doc(payloads[0], client_id, api_key)
    if not ok:
        print(f"❌ 首块导入失败: {err}")
        if "401" in str(err) or "200002" in str(err):
            print("   💡 如遇 401 code=200002，请前往 https://ima.qq.com/agent-interface 刷新密钥")
        sys.exit(1)

    print(f"   ✅ [1/{len(payloads)}] 笔记已创建 doc_id: {doc_id}")
    doc_ids = [doc_id]
    appended = 0
    degraded = []
    failed = []

    for i, chunk in enumerate(payloads[1:], start=2):
        aok, aerr = append_doc(doc_id, "\n\n" + chunk, client_id, api_key)
        if aok:
            appended += 1
            print(f"   ✅ [{i}/{len(payloads)}] 已追加到同一篇（{len(chunk)} 字符）")
            continue

        # 降级：append 失败则独立建篇（标题带序号，碎片可区分）
        print(f"   ⚠️  [{i}/{len(payloads)}] append 失败（{aerr}），降级为独立笔记")
        # 构造带序号的同级标题，便于在 IMA 列表中区分
        degraded_title = f"# {base_title}（第{i}/{len(payloads)}部分）\n\n"
        iok, idoc, ierr = import_doc(degraded_title + chunk, client_id, api_key)
        if iok:
            doc_ids.append(idoc)
            degraded.append((i, idoc))
            print(f"   ✅ [{i}/{len(payloads)}] 降级建篇成功 doc_id: {idoc}")
        else:
            failed.append((i, ierr))
            print(f"   ❌ [{i}/{len(payloads)}] 降级建篇也失败: {ierr}")

    # ---------------- 落盘幂等状态 ----------------
    if not failed:
        state[key] = {
            "date": args.date,
            "hash": content_hash,
            "doc_id": doc_id,
            "doc_ids": doc_ids,
            "chunks": len(payloads),
            "report": str(report_path),
            "synced_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "degraded": bool(degraded),
        }
        save_state(state)
        print(f"\n✅ IMA 同步完成：1 篇主笔记 + {appended} 次追加"
              + (f"，{len(degraded)} 块降级为独立笔记" if degraded else ""))
        print(f"   主 note_id: {doc_id}")
        print(f"   幂等状态已记录（同日重复运行将自动跳过）")
        if degraded:
            print(f"   ⚠️  降级产生额外笔记 doc_id: {[d[1] for d in degraded]}")
    else:
        print(f"\n❌ IMA 同步存在失败块: {failed}")
        print(f"   未写入幂等状态，可重跑修复。")
        sys.exit(1)


if __name__ == "__main__":
    main()
