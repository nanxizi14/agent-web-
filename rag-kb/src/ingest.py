"""Phase 2 解析 + 分块（small-to-big 父-子策略，默认开启）。

分块策略（对齐方案）：
- 先切“父块”（粗粒度，保留完整语境，用于喂给 LLM 生成答案）。
- 再把父块切“子块”（细粒度，用于 embedding 与检索，命中更准）。
- 子块元数据携带 parent_id，检索命中后可回溯到父块文本。
- 标题层级优先：Markdown 按 #/##/###/#### 切父块，标题路径写入元数据。
- 代码块/表格保整：代码按语言分块器切，避免切断函数。
- 每块带元数据：source / type / title / parent_id / child_idx / id。
- 文档级 hash 去重在 store.py 统一处理（增量更新）。

返回结构：load_file(path) -> (children: List[Document], parents: Dict[parent_id, {...}])
"""
import hashlib
import re
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
    Language,
)
from langchain_community.document_loaders import PyPDFLoader

from .config import CONFIG

HEADERS_TO_SPLIT = [
    ("#", "h1"),
    ("##", "h2"),
    ("###", "h3"),
    ("####", "h4"),
]

# 代码类扩展名 -> 用语言分块器
CODE_EXT = {
    ".py": Language.PYTHON,
    ".js": Language.JS,
    ".ts": Language.TS,
    ".go": Language.GO,
    ".java": Language.JAVA,
    ".cpp": Language.CPP,
    ".c": Language.C,
}

TEXT_SEPS = ["\n```", "\n\n", "\n", "。", "；", "，", " ", ""]

_CH = CONFIG["chunking"]
CHILD_SIZE = _CH["chunk_size"]
CHILD_OVERLAP = _CH["chunk_overlap"]
PARENT_SIZE = _CH["parent_size"]


def file_hash(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(path: str) -> str:
    """按父目录名或扩展名判定文档类型：doc / note / paper / code。"""
    p = Path(path)
    parent = p.parent.name.lower()
    if parent == "papers":
        return "paper"
    if parent == "notes":
        return "note"
    if parent == "code":
        return "code"
    if parent == "docs":
        return "doc"
    if parent == "web":
        return "web"
    ext = p.suffix.lower()
    if ext == ".pdf":
        return "paper"
    if ext in CODE_EXT:
        return "code"
    if ext in (".md", ".markdown"):
        return "doc"
    return "note"


def _child_splitter():
    return RecursiveCharacterTextSplitter(
        separators=TEXT_SEPS,
        chunk_size=CHILD_SIZE,
        chunk_overlap=CHILD_OVERLAP,
        keep_separator=True,
    )


def _split_into_children(parent_text: str, source: str, doc_type: str, title: str, pid: str):
    """把一个父块切成若干子块，子块带 parent_id。"""
    base_meta = {"source": source, "type": doc_type, "title": title}
    pieces = _child_splitter().split_text(parent_text) if len(parent_text) > CHILD_SIZE else [parent_text]
    children = []
    for ci, piece in enumerate(pieces):
        cid = f"{pid}::c{ci}"
        meta = {**base_meta, "parent_id": pid, "child_idx": ci, "id": cid}
        children.append(Document(page_content=piece, metadata=meta))
    return children


def _load_markdown(path: str, source: str, doc_type: str):
    """Markdown：父块=标题段落；子块=父块再细切。"""
    text = Path(path).read_text(encoding="utf-8")
    md_splitter = MarkdownHeaderTextSplitter(headers_to_split_on=HEADERS_TO_SPLIT)
    sections = md_splitter.split_text(text)
    children, parents = [], {}
    for pi, d in enumerate(sections):
        heading = " / ".join(v for k, v in d.metadata.items() if k.startswith("h"))
        ptext = d.page_content
        pid = f"{source}::p{pi}"
        parents[pid] = {
            "text": ptext,
            "source": source,
            "type": doc_type,
            "title": heading or Path(source).stem,
        }
        children.extend(_split_into_children(ptext, source, doc_type, heading or Path(source).stem, pid))
    return children, parents


def _load_code(path: str, source: str):
    """代码：父块=语言粗切（parent_size）；子块=语言细切（chunk_size），不切断函数。"""
    lang = CODE_EXT.get(Path(source).suffix.lower(), Language.PYTHON)
    text = Path(path).read_text(encoding="utf-8")
    parent_splitter = RecursiveCharacterTextSplitter.from_language(
        language=lang, chunk_size=PARENT_SIZE, chunk_overlap=CHILD_OVERLAP
    )
    child_splitter = RecursiveCharacterTextSplitter.from_language(
        language=lang, chunk_size=CHILD_SIZE, chunk_overlap=CHILD_OVERLAP
    )
    children, parents = [], {}
    parents_text = parent_splitter.split_text(text)
    for pi, ptext in enumerate(parents_text):
        pid = f"{source}::p{pi}"
        title = f"{Path(source).name} (段 {pi + 1})"
        parents[pid] = {"text": ptext, "source": source, "type": "code", "title": title}
        pieces = child_splitter.split_text(ptext)
        for ci, piece in enumerate(pieces):
            cid = f"{pid}::c{ci}"
            children.append(
                Document(
                    page_content=piece,
                    metadata={"source": source, "type": "code", "title": title, "parent_id": pid, "child_idx": ci, "id": cid},
                )
            )
    return children, parents


def _load_plain(path: str, source: str, doc_type: str):
    """PDF / txt / 笔记等：父块=粗切(parent_size)；子块=细切(chunk_size)。"""
    if doc_type == "paper":
        pages = PyPDFLoader(str(path)).load()
        text = "\n".join(d.page_content for d in pages)
    else:
        text = Path(path).read_text(encoding="utf-8", errors="ignore")
    parent_splitter = RecursiveCharacterTextSplitter(
        separators=TEXT_SEPS, chunk_size=PARENT_SIZE, chunk_overlap=CHILD_OVERLAP, keep_separator=True
    )
    children, parents = [], {}
    parents_text = parent_splitter.split_text(text)
    for pi, ptext in enumerate(parents_text):
        pid = f"{source}::p{pi}"
        title = f"{Path(source).stem} (段 {pi + 1})"
        parents[pid] = {"text": ptext, "source": source, "type": doc_type, "title": title}
        children.extend(_split_into_children(ptext, source, doc_type, title, pid))
    return children, parents


def load_file(path: str):
    """统一入口：返回 (children, parents_map)。"""
    p = Path(path)
    doc_type = classify(str(p))
    if doc_type == "code":
        return _load_code(str(p), str(p))
    if p.suffix.lower() in (".md", ".markdown"):
        return _load_markdown(str(p), str(p), doc_type)
    return _load_plain(str(p), str(p), doc_type)


def iter_raw_files() -> list:
    raw = Path(CONFIG["paths"]["raw_dir"])
    exts = (".md", ".markdown", ".pdf", ".txt", ".py", ".js", ".ts", ".go", ".java", ".cpp", ".c")
    return [str(p) for p in sorted(raw.rglob("*")) if p.suffix.lower() in exts]
