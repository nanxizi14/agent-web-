"""CLI 问答：增量建索引 -> 混合检索 -> 重排 -> (父块展开) -> 生成（带引用），写结构化日志。

用法：
  python -m src.cli "你的问题"                 # 单次问答
  python -m src.cli "问题" --type code         # 元数据过滤：只看代码源
  python -m src.cli "问题" --no-parent         # 关闭父-子展开（直接用子块喂 LLM）
  python -m src.cli --rebuild                   # 强制全量重建索引
  python -m src.cli -i                          # 交互模式
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .config import CONFIG
from .store import ingest_all, get_parents
from .retrieve import HybridRetriever, expand_parents
from .rerank import rerank
from .generate import generate
from .websearch import web_search


def _log(q, ranked, context, answer, satisfaction=None, web_fallback=False):
    log_dir = Path(CONFIG["paths"]["log_dir"])
    log_dir.mkdir(parents=True, exist_ok=True)
    rec = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "query": q,
        "hits": [{"id": d["meta"].get("id"), "source": d["meta"].get("source"), "title": d["meta"].get("title")} for d in ranked],
        "answer": answer,
        "satisfaction": satisfaction,
        "web_fallback": web_fallback,
    }
    with open(log_dir / "qa.log", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def record_satisfaction(query: str, satisfaction):
    """把最近一条同 query 且未记满意度的问答补上满意度（1-5；👍/👎 映射 5/1）。

    结构化日志对齐方案 Phase 4（query/命中/满意度）：answer_question 产答案时先写
    satisfaction=None，待用户反馈后再回写，避免阻塞生成。
    """
    log_dir = Path(CONFIG["paths"]["log_dir"])
    log_path = log_dir / "qa.log"
    if not log_path.exists() or satisfaction is None:
        return
    lines = log_path.read_text(encoding="utf-8").splitlines()
    for i in range(len(lines) - 1, -1, -1):
        try:
            rec = json.loads(lines[i])
        except Exception:
            continue
        if rec.get("query") == query and rec.get("satisfaction") is None:
            rec["satisfaction"] = satisfaction
            lines[i] = json.dumps(rec, ensure_ascii=False)
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return


def ask_satisfaction() -> int | None:
    """交互式收集满意度：1-5 分；👍/👎 映射 5/1；回车或无效跳过（管道/EOF 安全）。"""
    try:
        raw = input("[满意度] 1-5 分（回车跳过，👍/👎 也可）：").strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if not raw:
        return None
    if raw in ("👍", "+", "y", "Y", "up"):
        return 5
    if raw in ("👎", "-", "n", "N", "down"):
        return 1
    try:
        return max(1, min(5, int(raw)))
    except Exception:
        return None


def save_web_note(query: str, answer: str, results: list) -> str:
    """把联网搜索结果落盘到 data/raw/web/，供下次增量建索引时直接命中（Phase 6 自动入库）。"""
    import re
    from pathlib import Path

    sd = Path(CONFIG["web_search"]["save_dir"])
    sd.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^\w一-鿿]+", "_", query).strip("_")[:30] or "query"
    fn = sd / f"{ts}_{slug}.md"
    lines = [
        f"# {query}",
        "",
        f"> 来源：联网搜索自动入库（{datetime.now().isoformat(timespec='seconds')}）",
        "",
        "## 答案",
        "",
        answer or "(生成失败)",
        "",
        "## 检索来源",
        "",
    ]
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. [{r.get('title', '')}]({r.get('url', '')}) — {(r.get('snippet') or '')[:200]}")
    fn.write_text("\n".join(lines), encoding="utf-8")
    return str(fn)


def answer_question(q: str, filter_meta: dict = None, use_parent: bool = True, rebuild: bool = False, use_web: bool = None):
    vectordb, parents = ingest_all(rebuild=rebuild)
    retriever = HybridRetriever(vectordb)
    fused = retriever.retrieve(q, filter_meta=filter_meta)
    ranked = rerank(q, fused)

    # 父-子展开：重排后的子块 -> 父块文本喂 LLM（默认开启）
    if use_parent and CONFIG["retrieval"].get("use_parent_context", True):
        context = expand_parents(ranked, parents)
    else:
        context = ranked

    ws = CONFIG.get("web_search", {}) or {}
    web_on = use_web if use_web is not None else ws.get("enabled", False)
    top_score = ranked[0]["score"] if ranked else -1.0
    threshold = ws.get("fallback_threshold", 0.3)
    local_covered = bool(ranked) and top_score >= threshold

    web_used = False
    web_results = []
    if web_on and not local_covered:
        print(f"\n[web] 本地未覆盖（top 重排分 {top_score:.3f} < {threshold}），触发联网搜索…")
        try:
            web_results = web_search(q)
        except Exception as e:
            print(f"[web] 联网搜索失败：{e}")
            web_results = []
        if web_results:
            web_used = True
            web_context = [
                {"text": f"{r.get('title', '')}\n{r.get('snippet', '')}",
                 "meta": {"source": r.get("url", ""), "title": r.get("title", ""), "type": "web"}}
                for r in web_results
            ]
            answer = generate(q, web_context, web=True)
            if ws.get("auto_ingest", True):
                saved = save_web_note(q, answer, web_results)
                print(f"[web] 已写入知识库：{saved}")
                ingest_all()  # 增量重建，使本次结果进入索引（下次同类问题直接命中）
        else:
            answer = None
    else:
        answer = generate(q, context)

    if web_used:
        print("\n=== 联网检索来源 ===")
        for i, r in enumerate(web_results, 1):
            print(f"[{i}] {r.get('title', '')}  <{r.get('url', '')}>")
        print(f"\n🌐 本次由联网搜索回答（{len(web_results)} 条来源），结果已自动入库。")
    else:
        print("\n=== 检索命中（重排后，子块）===")
        for i, d in enumerate(ranked, 1):
            src = d["meta"].get("source", "")
            title = d["meta"].get("title", "")
            print(f"[{i}] {title}  <{src}>")
            print("   ", d["text"][:160].replace("\n", " "))
        if use_parent:
            print(f"\n（已展开为 {len(context)} 个父块喂给 LLM）")
    if answer is None:
        print("\n[提示] 未检测到 DEEPSEEK_API_KEY，已跳过生成。设置 .env 中的 key 后重跑即可获得带引用的答案。")
    else:
        print("\n=== 答案 ===")
        print(answer)
    _log(q, ranked, context, answer, web_fallback=web_used)
    return ranked, context, answer, web_used, web_results


def main():
    ap = argparse.ArgumentParser(description="个人 RAG 知识库问答（Phase 2）")
    ap.add_argument("question", nargs="*", help="问题（交互模式可省略）")
    ap.add_argument("--type", help="元数据过滤：doc/note/paper/code")
    ap.add_argument("--source", help="元数据过滤：按源文件名（子串匹配）")
    ap.add_argument("--no-parent", action="store_true", help="关闭父-子展开，直接用子块喂 LLM")
    ap.add_argument("--rebuild", action="store_true", help="强制全量重建索引")
    ap.add_argument("--web", dest="web", action="store_true", default=None, help="强制开启联网兜底（库内无果时搜索）")
    ap.add_argument("--no-web", dest="web", action="store_false", help="关闭联网兜底")
    ap.add_argument("-i", "--interactive", action="store_true", help="交互模式")
    args = ap.parse_args()

    filter_meta = {}
    if args.type:
        filter_meta["type"] = args.type
    if args.source:
        # source 是子串，检索层用精确匹配；这里交给 retrieve 的 filter 仅支持精确，
        # 故 source 过滤在 answer 层额外处理：简化为精确匹配文件名。
        filter_meta["source"] = str(Path(CONFIG["paths"]["raw_dir"]) / args.source)

    if args.interactive or not args.question:
        if not args.question and not args.interactive:
            print("用法：python -m src.cli \"你的问题\"  |  -i 交互  |  --rebuild 重建")
            return
        print("交互模式（输入问题，exit 退出）：")
        while True:
            try:
                q = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q or q.lower() in ("exit", "quit"):
                break
            answer_question(q, filter_meta=filter_meta or None, use_parent=not args.no_parent, use_web=args.web)
            s = ask_satisfaction()
            if s is not None:
                record_satisfaction(q, s)
        return

    q = " ".join(args.question)
    answer_question(q, filter_meta=filter_meta or None, use_parent=not args.no_parent, rebuild=args.rebuild, use_web=args.web)
    s = ask_satisfaction()
    if s is not None:
        record_satisfaction(q, s)


if __name__ == "__main__":
    main()
