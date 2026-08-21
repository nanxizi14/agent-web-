"""本地重排：bge-reranker-v2-m3（锁定），云端 Cohere 为方案备选。"""
import numpy as np
from sentence_transformers import CrossEncoder

from .config import CONFIG

_reranker = None


def get_reranker():
    global _reranker
    if _reranker is None:
        dev = CONFIG["embedding"].get("device", "cpu")
        _reranker = CrossEncoder(CONFIG["reranker"]["model"], device=dev)
    return _reranker


def rerank(query: str, candidates: list, top_n: int = None):
    top_n = top_n or CONFIG["reranker"]["top_n"]
    if not candidates:
        return candidates
    ce = get_reranker()
    pairs = [(query, c["text"]) for c in candidates]
    scores = np.asarray(ce.predict(pairs))
    order = np.argsort(-scores)
    # 在候选上附加重排分数，供上层判断“知识库是否覆盖”（top1 分数 < 阈值即视为无相关信息）
    out = []
    for i in order[:top_n]:
        c = dict(candidates[int(i)])
        c["score"] = float(scores[int(i)])
        out.append(c)
    return out
