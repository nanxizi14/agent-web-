import os
from sentence_transformers import SentenceTransformer, CrossEncoder

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "0")

MODELS = {
    "dense": ["BAAI/bge-m3", "BAAI/bge-small-zh-v1.5"],
    "reranker": ["BAAI/bge-reranker-v2-m3"],
}

for name in MODELS["dense"]:
    print("DOWNLOADING", name, flush=True)
    SentenceTransformer(name)
    print("OK", name, flush=True)

for name in MODELS["reranker"]:
    print("DOWNLOADING", name, flush=True)
    CrossEncoder(name)
    print("OK", name, flush=True)

print("ALL_MODELS_READY", flush=True)
