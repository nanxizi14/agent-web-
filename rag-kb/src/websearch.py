"""联网搜索后端（Phase 6 扩展：本地无相关信息时的兜底）。

可插拔后端：
- tavily    : RAG 专用 AI 搜索，返回干净结构化结果，最适合“搜索→直接入库”。需 key（WEB_SEARCH_API_KEY）。
- duckduckgo: 免 key，零配置；但国内网络可能不稳/被限流，质量一般。适合先跑通流程。
- bing      : Azure Bing Web Search API，国内可访问。需 key。
- serper    : Google 搜索（Serper.dev），需 key。

返回统一结构：list[{"title": str, "url": str, "snippet": str}]

key 走 config.web_search.api_key，且支持 .env 的 WEB_SEARCH_API_KEY 覆盖（见 src/config.py）。
"""
import os

import requests

from .config import CONFIG

_TIMEOUT = 20


def _search_tavily(query: str, n: int, api_key: str) -> list:
    if not api_key:
        raise RuntimeError("Tavily 需要 API key：在 .env 设置 WEB_SEARCH_API_KEY 后重试。")
    resp = requests.post(
        "https://api.tavily.com/search",
        json={"api_key": api_key, "query": query, "max_results": n, "search_depth": "advanced"},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
        for r in data.get("results", [])
    ]


def _search_serper(query: str, n: int, api_key: str) -> list:
    if not api_key:
        raise RuntimeError("Serper 需要 API key：在 .env 设置 WEB_SEARCH_API_KEY 后重试。")
    resp = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": query, "num": n},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {"title": r.get("title", ""), "url": r.get("link", ""), "snippet": r.get("snippet", "")}
        for r in data.get("organic", [])[:n]
    ]


def _search_bing(query: str, n: int, api_key: str) -> list:
    if not api_key:
        raise RuntimeError("Bing 需要 API key：在 .env 设置 WEB_SEARCH_API_KEY 后重试。")
    resp = requests.get(
        "https://api.bing.microsoft.com/v7.0/search",
        headers={"Ocp-Apim-Subscription-Key": api_key},
        params={"q": query, "count": n},
        timeout=_TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {"title": r.get("name", ""), "url": r.get("url", ""), "snippet": r.get("snippet", "")}
        for r in data.get("webPages", {}).get("value", [])
    ]


def _search_duckduckgo(query: str, n: int, api_key: str = None) -> list:
    try:
        from ddgs import DDGS
    except ImportError:
        raise RuntimeError("未安装 ddgs：运行 .venv\\Scripts\\python.exe -m pip install ddgs 后重试。")
    out = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=n):
            out.append(
                {"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
            )
    return out


BACKENDS = {
    "tavily": _search_tavily,
    "serper": _search_serper,
    "bing": _search_bing,
    "duckduckgo": _search_duckduckgo,
}


def web_search(query: str, n: int = None, backend: str = None, api_key: str = None) -> list:
    """执行联网搜索，返回统一结构的检索结果列表。

    backend / api_key 缺省时读 config.web_search（api_key 再经 .env 的 WEB_SEARCH_API_KEY 覆盖）。
    """
    cfg = CONFIG.get("web_search", {}) or {}
    backend = backend or os.getenv("WEB_SEARCH_BACKEND") or cfg.get("backend", "tavily")
    n = n or cfg.get("top_k", 5)
    if api_key is None:
        api_key = cfg.get("api_key") or os.getenv("WEB_SEARCH_API_KEY", "")
    fn = BACKENDS.get(backend)
    if not fn:
        raise ValueError(f"未知搜索后端: {backend}（支持 {sorted(BACKENDS)}）")
    return fn(query, n, api_key)
