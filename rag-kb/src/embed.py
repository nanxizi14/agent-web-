"""本地 embedding：BGE-M3（锁定），失败自动降级 bge-small（方案允许）。"""
from langchain_community.embeddings import HuggingFaceEmbeddings
from .config import CONFIG


def build_embeddings():
    e = CONFIG["embedding"]
    try:
        return HuggingFaceEmbeddings(
            model_name=e["model"],
            model_kwargs={"device": e["device"]},
            encode_kwargs={"normalize_embeddings": e["normalize"]},
        )
    except Exception as ex:  # 模型缺失/加载失败 -> 低配降级
        print(f"[embed] 主模型 {e['model']} 加载失败：{ex}")
        print(f"[embed] 降级到 {e['fallback']}")
        return HuggingFaceEmbeddings(
            model_name=e["fallback"],
            model_kwargs={"device": e["device"]},
            encode_kwargs={"normalize_embeddings": e["normalize"]},
        )
