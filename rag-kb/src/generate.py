"""生成：云端 DeepSeek（OpenAI 兼容），答案带 [n] 引用。无 API key 时返回 None，CLI 走“仅检索”模式。

- 本地模式（web=False）：基于【知识库上下文】回答。
- 联网模式（web=True，Phase 6）：基于【联网检索结果】回答，引用来源 URL，不编造。
"""
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from .config import CONFIG

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你是基于检索知识的问答助手。只依据【上下文】回答；若上下文不足以回答，请明确说明“知识库中没有相关信息”。"
            "回答使用中文，并在支撑句末用 [1][2] 标注引用编号（对应上下文的条目序号）。",
        ),
        ("human", "【上下文】\n{context}\n\n【问题】\n{question}"),
    ]
)

WEB_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你是基于【联网检索结果】回答的助手。综合下列检索结果用中文回答，并在支撑句末用 [1][2] 标注引用编号"
            "（对应检索结果条目序号，来源为 URL）。若检索结果不足以回答，请说明“未能从联网检索中找到相关信息”。"
            "只能依据给出的检索结果，不要编造或补充结果之外的信息。",
        ),
        ("human", "【检索结果】\n{context}\n\n【问题】\n{question}"),
    ]
)


def build_llm():
    c = CONFIG["llm"]
    return ChatOpenAI(
        model=c["model"],
        api_key=c.get("api_key", ""),
        base_url=c["base_url"],
        temperature=c.get("temperature", 0.0),
        max_tokens=c.get("max_tokens", 1024),
    )


def generate(query: str, ranked: list, web: bool = False):
    if not CONFIG["llm"].get("api_key"):
        return None
    llm = build_llm()
    context = "\n\n".join(
        f"[{i + 1}] ({d['meta'].get('source', '')}) {d['text']}" for i, d in enumerate(ranked)
    )
    prompt = WEB_PROMPT if web else PROMPT
    chain = prompt | llm
    resp = chain.invoke({"context": context, "question": query})
    return resp.content
