"""Phase 5 增量同步（运维入口）：1–2 周运行一次。

编排：
  1. 备份向量库（防御性，变更前留底；可用 --no-backup 跳过）
  2. 增量重建（复用 store.ingest_all：文档级 hash 去重，仅重嵌新增/变更，
     自动裁剪已删除文件；--rebuild 可强制全量重建）
  3. 写同步报告（含新增/变更/删除清单、子块/父块计数、耗时）

报告落点：
  logs/sync_history/sync_<ts>.json   （每次一份快照）
  logs/sync_history/latest.json       （最近一次，便于快速查看）

用法：
  python -m src.sync                 # 先备份再增量重建
  python -m src.sync --no-backup     # 跳过备份
  python -m src.sync --rebuild       # 全量重建（如切换分块策略后）
"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from .config import CONFIG
from .store import ingest_all, load_hashes
from .ingest import iter_raw_files, file_hash
from .backup import backup_store


def plan_changes():
    """对比当前 raw 目录与已存 hash，算出本次预期的新增/变更/删除清单。"""
    files = iter_raw_files()
    cur = {f: file_hash(f) for f in files}
    stored = load_hashes()
    removed = [s for s in stored if s not in cur and s != "__strategy__"]
    changed = [f for f in files if stored.get(f) != cur[f]]
    added = [f for f in changed if f not in stored]
    modified = [f for f in changed if f in stored]
    return added, modified, removed


def run(no_backup: bool = False, rebuild: bool = False) -> dict:
    log_dir = Path(CONFIG["paths"]["log_dir"])
    hist = log_dir / "sync_history"
    hist.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    t0 = time.time()

    # 0) 防御性备份（变更前留底）
    backup_archive = None
    if not no_backup:
        try:
            backup_archive = str(backup_store(keep=5))
        except FileNotFoundError as e:
            print(f"[sync] 跳过备份：{e}")
    else:
        print("[sync] 已指定 --no-backup，跳过备份。")

    # 1) 计算预期变更清单（供报告审计，ingest_all 内部会再次核算并执行）
    added, modified, removed = plan_changes()

    # 2) 增量重建
    vectordb, parents = ingest_all(rebuild=rebuild)
    n_children = len(vectordb.get(include=[])["ids"])
    n_parents = len(parents)

    elapsed = round(time.time() - t0, 1)
    summary = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "mode": "rebuild" if rebuild else "incremental",
        "backup": backup_archive,
        "added": added,
        "modified": modified,
        "removed": removed,
        "n_added": len(added),
        "n_modified": len(modified),
        "n_removed": len(removed),
        "n_children_total": n_children,
        "n_parents_total": n_parents,
        "elapsed_sec": elapsed,
    }

    # 3) 写报告
    (hist / f"sync_{ts}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (hist / "latest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    verb = "全量重建" if rebuild else "增量同步"
    print(f"\n=== Phase 5 同步完成（{verb}）===")
    print(f"  新增文件：{len(added)}  | 变更文件：{len(modified)}  | 删除文件：{len(removed)}")
    print(f"  索引现状：{n_children} 子块 / {n_parents} 父块")
    print(f"  耗时：{elapsed}s  报告：{hist / f'sync_{ts}.json'}")
    return summary


def main():
    ap = argparse.ArgumentParser(description="Phase 5 增量同步（运维入口）")
    ap.add_argument("--no-backup", action="store_true", help="跳过变更前备份")
    ap.add_argument("--rebuild", action="store_true", help="全量重建索引（而非增量）")
    args = ap.parse_args()
    run(no_backup=args.no_backup, rebuild=args.rebuild)


if __name__ == "__main__":
    main()
