"""Phase 3 端到端评估（复刻 RAGAS 指标定义，少量端到端 + 结构化失败案例）。

说明：本环境装的是 langchain 1.x，而 ragas 0.4.3 在导入期硬依赖
langchain_community.chat_models.vertexai（1.x 已移除），无法直接 pip 装进已验证的管线。
为避免降级整个 langchain 栈破坏 Phase 1/2，这里用锁定栈内同一套
  - 裁判 LLM：DeepSeek（方舟，与生成同源）
  - Embedding：本地 BGE-M3（与检索同源）
复刻 RAGAS 四个核心指标的定义，产出与 RAGAS 可比的分数，并把不达标题结构化记入失败案例。

指标（与 RAGAS 定义一致）：
  - faithfulness      答案中事实陈述被检索上下文蕴含的比例
  - answer_relevancy  由答案反推的问题与原问题在向量空间的相似度均值
  - context_precision 检索上下文按排序对回答的相关性的折扣精度
  - context_recall    参考答案中句子可被检索上下文佐证的比例

运行：python -m src.eval_ragas
"""
import json
import re
import numpy as np
from datetime import datetime
from pathlib import Path

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_openai import ChatOpenAI

from .config import CONFIG, BASE_DIR
from .store import ingest_all
from .retrieve import HybridRetriever, expand_parents
from .rerank import rerank
from .generate import generate, build_llm
from .embed import build_embeddings

REFUSAL_MARKERS = ["知识库中没有相关信息", "无法回答", "没有相关信息", "信息不足", "未提供相关信息"]

_embedder = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        _embedder = build_embeddings()
    return _embedder


def _cosine(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def _extract_json(text):
    if text is None:
        return None
    # 去掉可能的 ```json 代码围栏
    t = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE)
    m = re.search(r"\{.*\}", t, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def _judge_llm():
    """裁判 LLM：与生成同源（DeepSeek 方舟），但 token 预算调大避免判定结果被截断。"""
    c = CONFIG["llm"]
    return ChatOpenAI(
        model=c["model"],
        api_key=c.get("api_key", ""),
        base_url=c["base_url"],
        temperature=0.0,
        max_tokens=2048,
    )


def _judge_json(system: str, human: str):
    """用裁判 LLM 产出结构化 JSON；失败返回 None。"""
    try:
        resp = _judge_llm().invoke([SystemMessage(content=system), HumanMessage(content=human)])
    except Exception as e:
        print(f"[ragas] 裁判 LLM 调用失败：{e}")
        return None
    return _extract_json(resp.content)


def _is_refusal(answer: str) -> bool:
    if not answer:
        return False
    return any(mk in answer for mk in REFUSAL_MARKERS)


# ---------- 四个指标（复刻 RAGAS 定义） ----------

def faithfulness(question: str, answer: str, contexts: list):
    if not answer:
        return 1.0, "无答案"
    if _is_refusal(answer):
        return 1.0, "拒答，视为忠实"
    ctx = "\n\n".join(contexts)
    # 1) 抽取事实陈述
    ext = _judge_json(
        "你是严谨的评估员。请从【回答】中抽取所有独立、可验证的事实性陈述，逐条列出。"
        "若回答表示无法回答/无相关信息，返回空列表。只输出 JSON：{\"statements\":[...]}。",
        f"【回答】\n{answer}",
    )
    stmts = (ext or {}).get("statements", []) if ext else []
    if not stmts:
        # 抽不到陈述：用整体判断兜底（避免误杀）
        j = _judge_json(
            "判断【回答】整体是否可由【上下文】推导/支持。只输出 JSON：{\"entailed\":true/false}。",
            f"【上下文】\n{ctx}\n\n【回答】\n{answer}",
        )
        ent = (j or {}).get("entailed", None) if j else None
        if ent is None:
            return 0.0, "无法判定陈述，记 0"
        return 1.0 if ent else 0.0, "整体判定"
    # 2) 逐条判定蕴含：让 LLM 自带回 statement+entailed，天然对齐，避免长度错位
    sys_p = (
        "逐条判断下列【陈述】是否可由【上下文】推导或支持（entailed）。"
        "只输出 JSON：{\"items\":[{\"statement\":str,\"entailed\":true/false},...]}，逐条对应上面的陈述。"
    )
    hum_p = "【上下文】\n" + ctx + "\n\n【陈述】\n" + "\n".join(f"{i+1}. {s}" for i, s in enumerate(stmts))
    j = _judge_json(sys_p, hum_p)
    items = (j or {}).get("items", []) if j else []
    items = [x for x in items if isinstance(x, dict) and "entailed" in x]
    if not items:
        return 0.0, "裁判未返回判定项，记 0"
    entailed = sum(1 for x in items if x.get("entailed") is True)
    return round(entailed / len(items), 3), f"{entailed}/{len(items)} 条被支撑"


def answer_relevancy(question: str, answer: str, contexts: list):
    if not answer or _is_refusal(answer):
        return None, "拒答/无答案，跳过"
    q_emb = _get_embedder().embed_documents([question])[0]
    gen = _judge_json(
        "基于下面的【回答】，生成 3 个最可能引出该回答的用户问题，问题应语义独立。只输出 JSON：{\"questions\":[q1,q2,q3]}。",
        f"【回答】\n{answer}",
    )
    qs = (gen or {}).get("questions", []) if gen else []
    qs = [q for q in qs if isinstance(q, str) and q.strip()]
    if not qs:
        return 0.0, "未能反推问题，记 0"
    g_emb = _get_embedder().embed_documents(qs)
    sims = [_cosine(q_emb, np.asarray(g)) for g in g_emb]
    return round(float(np.mean(sims)), 3), f"反推 {len(qs)} 问，均值 cos={round(float(np.mean(sims)),3)}"


def context_precision(question: str, contexts: list, reference: str):
    if not contexts:
        return 0.0, "无上下文"
    numbered = "\n\n".join(f"[{i+1}] {c}" for i, c in enumerate(contexts))
    j = _judge_json(
        "给定【问题】与有序【上下文片段】（编号即检索排序），逐条判断每个片段对回答该问题是否相关。"
        "只输出 JSON：{\"relevant\":[true/false,...]}，顺序与片段一致。",
        f"【问题】\n{question}\n\n【上下文片段】\n{numbered}",
    )
    rel = (j or {}).get("relevant", []) if j else []
    if len(rel) != len(contexts):
        return 0.0, f"片段数({len(contexts)})与相关性数({len(rel)})不一致，记 0"
    rel_bin = [1 if x is True else 0 for x in rel]
    relevant_count = sum(rel_bin)
    if relevant_count == 0:
        return 0.0, "无相关片段"
    prec = 0.0
    for k in range(1, len(rel_bin) + 1):
        if rel_bin[k - 1] == 1:
            prec_at_k = sum(rel_bin[:k]) / k
            prec += prec_at_k
    prec = prec / relevant_count
    return round(prec, 3), f"相关片段 {relevant_count}/{len(rel_bin)}"


def context_recall(question: str, contexts: list, reference: str):
    if not reference:
        return None, "无参考答案，跳过"
    ctx = "\n\n".join(contexts)
    # 让 LLM 自行把参考答案拆成句子并逐句判定依据，天然对齐，避免中英文切分错位
    sys_p = (
        "将【参考答案】拆分为独立句子，逐句判断每句是否能在【上下文】中找到依据（attributable）。"
        "只输出 JSON：{\"items\":[{\"sentence\":str,\"attributable\":true/false},...]}。"
    )
    hum_p = "【上下文】\n" + ctx + "\n\n【参考答案】\n" + reference
    j = _judge_json(sys_p, hum_p)
    items = (j or {}).get("items", []) if j else []
    items = [x for x in items if isinstance(x, dict) and "attributable" in x]
    if not items:
        return 0.0, "裁判未返回判定项，记 0"
    ok = sum(1 for x in items if x.get("attributable") is True)
    return round(ok / len(items), 3), f"{ok}/{len(items)} 句可佐证"


# ---------- 主流程 ----------

def run_one(q, reference):
    vectordb, parents = ingest_all()
    retriever = HybridRetriever(vectordb)
    fused = retriever.retrieve(q)
    ranked = rerank(q, fused)
    context = expand_parents(ranked, parents)  # 父-子展开，与 CLI 一致
    contexts = [d["text"] for d in context]
    answer = generate(q, context)

    scores = {}
    notes = {}
    f, nf = faithfulness(q, answer, contexts)
    scores["faithfulness"], notes["faithfulness"] = f, nf
    ar, nar = answer_relevancy(q, answer, contexts)
    scores["answer_relevancy"], notes["answer_relevancy"] = (ar if ar is not None else "n/a"), (nar or "")
    cp, ncp = context_precision(q, contexts, reference)
    scores["context_precision"], notes["context_precision"] = cp, ncp
    cr, ncr = context_recall(q, contexts, reference)
    scores["context_recall"], notes["context_recall"] = (cr if cr is not None else "n/a"), (ncr or "")

    return {
        "question": q,
        "answer": answer,
        "contexts": contexts,
        "reference": reference,
        "scores": scores,
        "notes": notes,
    }


def evaluate():
    cfg = CONFIG["eval"]
    thr = cfg.get("ragas_thresholds", {})
    items = json.loads((BASE_DIR / cfg["ragas_file"]).read_text(encoding="utf-8"))
    rows, failures = [], []
    for it in items:
        print(f"[ragas] 评估中：{it['question'][:30]} ...")
        row = run_one(it["question"], it.get("reference", ""))
        # 失败判定
        failed = []
        for m, t in thr.items():
            v = row["scores"].get(m)
            if isinstance(v, (int, float)) and v < t:
                failed.append(m)
        row["failed_metrics"] = failed
        rows.append(row)
        if failed:
            failures.append({
                "time": datetime.now().isoformat(timespec="seconds"),
                "question": it["question"],
                "answer": row["answer"],
                "failed_metrics": failed,
                "scores": row["scores"],
                "reference": it.get("reference", ""),
                "notes": row["notes"],
            })

    metrics = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]
    means = {}
    for m in metrics:
        vals = [r["scores"][m] for r in rows if isinstance(r["scores"][m], (int, float))]
        means[m] = round(float(np.mean(vals)), 3) if vals else None
    all_pass = all((means[m] is None or means[m] >= thr.get(m, 0)) for m in metrics)

    return {
        "n": len(rows),
        "metrics_mean": means,
        "thresholds": thr,
        "passed": all_pass,
        "per_question": rows,
        "failures": failures,
    }


def main():
    rep = evaluate()
    print(f"\n=== Phase 3 端到端评估（复刻 RAGAS，共 {rep['n']} 题）===")
    for m, v in rep["metrics_mean"].items():
        t = rep["thresholds"].get(m)
        flag = "✅" if (v is not None and t is not None and v >= t) else ("—" if v is None else "❌")
        print(f"  {m:16s} = {v}  (阈值 {t}) {flag}")
    print(f"  整体达标：{'是 ✅' if rep['passed'] else '否 ❌'}")
    print(f"  失败案例：{len(rep['failures'])} 条")

    log_dir = Path(CONFIG["paths"]["log_dir"])
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "ragas_eval.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if rep["failures"]:
        fc = log_dir / "failure_cases.jsonl"
        # 每次运行覆盖，作为当次评估快照（避免历史伪失败累积干扰分析）
        with open(fc, "w", encoding="utf-8") as f:
            for rec in rep["failures"]:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"  失败案例已写入：{fc}")
    else:
        fc = log_dir / "failure_cases.jsonl"
        if fc.exists():
            fc.unlink()
        print("  本次无失败案例。")
    print(f"  评估报告：{log_dir / 'ragas_eval.json'}")


if __name__ == "__main__":
    main()
