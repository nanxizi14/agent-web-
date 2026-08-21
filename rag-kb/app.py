"""Phase 4 可选 Streamlit 界面。

复用锁定栈全链路（src.cli.answer_question）：增量建索引 -> 混合检索 -> 重排 -> 父-子展开 -> DeepSeek 生成。
不引入新模型/新依赖栈，符合方案「可选 Streamlit」意图。

用法：
  streamlit run app.py
然后浏览器打开 http://localhost:8501
"""
import streamlit as st

from src.cli import answer_question, record_satisfaction

st.set_page_config(page_title="Agent 学习知识库", page_icon="📚", layout="wide")
st.title("📚 Agent 学习主题 · 个人 RAG 知识库")

with st.sidebar:
    st.caption("本地 BGE-M3 embedding + 本地 Chroma + 本地 bge-reranker 重排；云端 DeepSeek 生成（带引用）。")
    st.caption("日志写入 logs/qa.log（含 query / 命中 / 满意度），可用 `python -m src.backup` 定期备份向量库。")
    use_web = st.checkbox("🌐 联网兜底（库内无果时搜索并入库）", value=True)

with st.form("qa_form"):
    query = st.text_input("你的问题", placeholder="例如：ReAct 的核心思想是什么？Agent 和 LLM 的区别？")
    c1, c2 = st.columns(2)
    with c1:
        type_filter = st.selectbox("按类型过滤（可选）", ["全部", "doc", "note", "paper", "code", "web"])
    with c2:
        use_parent = st.checkbox("父-子展开（small-to-big）", value=True)
    submitted = st.form_submit_button("提问", use_container_width=True)

if "last_q" not in st.session_state:
    st.session_state.last_q = None

if submitted and query:
    filter_meta = None if type_filter == "全部" else {"type": type_filter}
    with st.spinner("检索 + 重排 + 生成中…"):
        ranked, context, answer, web_used, web_results = answer_question(
            query, filter_meta=filter_meta, use_parent=use_parent, use_web=use_web
        )
    st.session_state.last_q = query

    if web_used:
        st.info("🌐 本次由联网搜索回答，结果已自动入库（下次同类问题将直接从知识库命中）。")
        st.subheader("🌐 联网检索来源")
        for i, r in enumerate(web_results, 1):
            st.markdown(f"**[{i}] {r.get('title', '')}**  `<{r.get('url', '')}>`")
    else:
        st.subheader("🔎 检索命中（重排后，子块）")
        for i, d in enumerate(ranked, 1):
            st.markdown(f"**[{i}] {d['meta'].get('title', '')}**  `<{d['meta'].get('source', '')}>`")
            st.caption(d["text"][:200].replace("\n", " "))

    st.subheader("💡 答案")
    if answer is None:
        st.warning("未检测到 DEEPSEEK_API_KEY，仅展示检索命中。在 .env 配置 key 后重跑即可获得带 [n] 引用的答案。")
    else:
        st.markdown(answer)
        if not web_used:
            st.caption(f"（已展开为 {len(context)} 个父块喂给 LLM）")

# 满意度反馈（用上一次提问的 query，按钮 rerun 后仍可定位）
q = st.session_state.last_q
if q:
    st.divider()
    st.subheader("⭐ 满意度反馈")
    b1, b2 = st.columns(2)
    if b1.button("👍 有用", key="up"):
        record_satisfaction(q, 5)
        st.toast("已记录：👍 有用")
    if b2.button("👎 没用", key="down"):
        record_satisfaction(q, 1)
        st.toast("已记录：👎 没用")
