"""混合检索：BM25(jieba 中文分词) + 向量召回，Reciprocal Rank Fusion 融合，
Top-k 做 token 预算约束，支持元数据过滤前置。检索在重排之前。"""
import jieba
import numpy as np
from rank_bm25 import BM25Okapi

from .config import CONFIG

try:
    import tiktoken
    _ENC = tiktoken.get_encoding("cl100k_base")
except Exception:
    _ENC = None


def _count_tokens(text: str) -> int:
    if _ENC:
        return len(_ENC.encode(text))
    return len(text) // 2  # 中文近似


def jieba_tokens(text: str):
    return [t for t in jieba.lcut(text) if t.strip()]


class HybridRetriever:
    def __init__(self, vectordb):
        self.vdb = vectordb
        data = vectordb.get(include=["documents", "metadatas", "embeddings"])
        self.docs = data["documents"]
        self.metas = data["metadatas"]
        self.ids = data["ids"]
        self.embs = np.asarray(data["embeddings"], dtype=np.float32)
        self.ef = vectordb._embedding_function
        self.bm25 = BM25Okapi([jieba_tokens(d) for d in self.docs]) if self.docs else None

    def _filtered_indices(self, filter_meta):
        if not filter_meta:
            return np.arange(len(self.docs))
        out = []
        for i, m in enumerate(self.metas):
            if all(m.get(k) == v for k, v in filter_meta.items()):
                out.append(i)
        return np.array(out, dtype=int)

    def retrieve(self, query: str, k: int = None, filter_meta: dict = None):
        cfg = CONFIG["retrieval"]
        k = k or cfg["final_top_k"]
        idxs = self._filtered_indices(filter_meta)
        if len(idxs) == 0:
            return []

        q = np.asarray(self.ef.embed_query(query), dtype=np.float32)

        # 向量召回（余弦）
        sub = self.embs[idxs]
        dense = (sub @ q) / (np.linalg.norm(sub, axis=1) * np.linalg.norm(q) + 1e-9)
        dense_order = idxs[np.argsort(-dense)]
        dense_rank = {int(g): r for r, g in enumerate(dense_order)}

        # BM25 召回（jieba 分词）
        qt = jieba_tokens(query)
        if self.bm25:
            bm = self.bm25.get_scores(qt)
            bm_sub = bm[idxs]
        else:
            bm_sub = np.zeros(len(idxs))
        bm_order = idxs[np.argsort(-bm_sub)]
        bm_rank = {int(g): r for r, g in enumerate(bm_order)}

        # Reciprocal Rank Fusion
        rrf_k = cfg["rrf_k"]
        fused = {}
        for g in idxs:
            fused[int(g)] = 1.0 / (rrf_k + dense_rank[int(g)]) + 1.0 / (rrf_k + bm_rank[int(g)])
        order = sorted(fused.keys(), key=lambda i: -fused[i])

        # token 预算约束
        results = []
        used = 0
        for i in order:
            results.append({"text": self.docs[i], "meta": {**self.metas[i], "id": self.ids[i]}})
            used += _count_tokens(self.docs[i])
            if len(results) >= k or used >= cfg["token_budget"]:
                break
        return results


def expand_parents(ranked: list, parents_map: dict, token_budget: int = None):
    """small-to-big：把重排后的子块展开为父块文本喂给 LLM（去重、token 预算约束）。
    父块缺失时回退到子块文本，保证不丢信息。"""
    cfg = CONFIG["retrieval"]
    budget = token_budget or cfg.get("token_budget", 3000)
    seen, out, used = set(), [], 0
    for d in ranked:
        pid = d["meta"].get("parent_id")
        p = parents_map.get(pid) if pid else None
        if p:
            ptext, pmeta = p["text"], {k: p[k] for k in ("source", "type", "title")}
            key = pid
        else:
            ptext, pmeta = d["text"], {k: d["meta"][k] for k in ("source", "type", "title") if k in d["meta"]}
            key = d["meta"].get("id")
        if key in seen:
            continue
        seen.add(key)
        out.append({"text": ptext, "meta": pmeta})
        used += _count_tokens(ptext)
        if used >= budget:
            break
    return out
