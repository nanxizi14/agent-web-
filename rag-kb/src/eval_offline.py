"""离线检索评估：Recall@k（不调 LLM），验证检索质量。

评估集 eval/questions.json 每条：
  { "question": "...", "relevant": ["文件名1", "文件名2"] }
relevant 用“源文件名”匹配——只要 Top-k 命中块里 source 命中任一相关文件即算召回。
"""
import json
from pathlib import Path

from .config import CONFIG
from .store import ingest_all
from .retrieve import HybridRetriever


def evaluate():
    vectordb, _ = ingest_all()
    retriever = HybridRetriever(vectordb)
    qs = json.loads(Path(CONFIG["paths"]["eval_file"]).read_text(encoding="utf-8"))

    ks = CONFIG["eval"]["ks"]
    per_k = {k: 0 for k in ks}
    records = []

    for item in qs:
        q = item["question"]
        relevant = set(item.get("relevant", []))
        hits = retriever.retrieve(q, k=max(ks))
        hit_sources = [h["meta"].get("source", "") for h in hits]
        row = {"question": q, "recall": {}}
        for k in ks:
            topk = hit_sources[:k]
            ok = any(any(rf in s for rf in relevant) for s in topk)
            per_k[k] += int(ok)
            row["recall"][k] = ok
        row["hit_sources"] = [Path(s).name for s in hit_sources]
        records.append(row)

    n = max(len(qs), 1)
    summary = {k: round(per_k[k] / n, 3) for k in ks}
    return {"n": len(qs), "recall_at_k": summary, "details": records}


def main():
    rep = evaluate()
    print(f"离线检索评估：共 {rep['n']} 题")
    for k, v in rep["recall_at_k"].items():
        print(f"  Recall@{k} = {v}")
    out = Path(CONFIG["paths"]["log_dir"]) / "eval_offline.json"
    Path(CONFIG["paths"]["log_dir"]).mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"明细已写入：{out}")


if __name__ == "__main__":
    main()
