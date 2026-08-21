"""Chroma 持久化 + 增量更新（Phase 2 强化）。

- 文档级 hash 去重：仅 embedding 新增/变更文件，未变更跳过。
- 已删除文件裁剪：从 Chroma 与父块映射中移除其 children/parents。
- 父块映射持久化：data/chroma/.parents.json（parent_id -> {text,source,type,title}）。
- 策略版本：small-to-big 切换时自动全量重建。
- 稳定 child id（parent_id::cN），便于增量 add/delete。
"""
import json
import shutil
from pathlib import Path

from langchain_chroma import Chroma
from .config import CONFIG
from .ingest import load_file, file_hash, iter_raw_files
from .embed import build_embeddings

STRATEGY = "parent-child-v1"

_persist = Path(CONFIG["paths"]["persist_dir"])
_hash_path = _persist / ".ingest_hashes.json"
_parent_path = _persist / ".parents.json"


def load_hashes():
    if _hash_path.exists():
        return json.loads(_hash_path.read_text(encoding="utf-8"))
    return {}


def save_hashes(h):
    _persist.mkdir(parents=True, exist_ok=True)
    _hash_path.write_text(json.dumps(h, ensure_ascii=False, indent=2), encoding="utf-8")


def load_parents():
    if _parent_path.exists():
        return json.loads(_parent_path.read_text(encoding="utf-8"))
    return {}


def save_parents(p):
    _persist.mkdir(parents=True, exist_ok=True)
    _parent_path.write_text(json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8")


def get_vectordb(reset=False):
    emb = build_embeddings()
    if reset and _persist.exists():
        shutil.rmtree(_persist)
    return Chroma(persist_directory=str(_persist), embedding_function=emb)


def _ids_for_source(vectordb, source):
    data = vectordb.get(where={"source": source}, include=["ids"])
    return data["ids"]


def ingest_all(rebuild: bool = False):
    """增量建索引；rebuild=True 强制全量重建。"""
    files = iter_raw_files()
    cur_hashes = {f: file_hash(f) for f in files}

    stored = load_hashes()
    need_reset = rebuild or stored.get("__strategy__") != STRATEGY

    if need_reset:
        print(f"[store] 策略变更/强制重建：全量重建索引（{STRATEGY}）。")
        vectordb = get_vectordb(reset=True)
        parents = {}
        to_embed = list(files)
        removed = []
        changed = []
    else:
        vectordb = get_vectordb(reset=False)
        parents = load_parents()
        # 已删除文件 -> 裁剪
        removed = [s for s in stored if s not in cur_hashes and s != "__strategy__"]
        # 变更文件 -> 重嵌
        changed = [f for f in files if stored.get(f) != cur_hashes[f]]
        to_embed = changed

    # 裁剪已删除文件的 children 与 parents
    for f in removed:
        try:
            ids = _ids_for_source(vectordb, f)
            if ids:
                vectordb.delete(ids=ids)
        except Exception:
            pass
        prefix = f + "::"
        parents = {k: v for k, v in parents.items() if not k.startswith(prefix)}

    # 重嵌变更文件：先删旧 children，再加载新 children+parents
    for f in changed:
        try:
            ids = _ids_for_source(vectordb, f)
            if ids:
                vectordb.delete(ids=ids)
        except Exception:
            pass
        prefix = f + "::"
        parents = {k: v for k, v in parents.items() if not k.startswith(prefix)}

    added_children = 0
    for f in to_embed:
        children, new_parents = load_file(f)
        if children:
            vectordb.add_documents(children)
            added_children += len(children)
        parents.update(new_parents)
        stored[f] = cur_hashes[f]

    # 清理已删除文件的 hash 记录
    for f in removed:
        stored.pop(f, None)

    stored["__strategy__"] = STRATEGY
    save_hashes(stored)
    save_parents(parents)

    if to_embed or removed:
        print(f"[store] 新增/变更 {len(to_embed)} 个文件（{added_children} 子块），删除 {len(removed)} 个文件；父块映射 {len(parents)} 条。")
    else:
        print("[store] 无新增/变更/删除，直接加载已有索引。")
    return vectordb, parents


def get_parents():
    return load_parents()
