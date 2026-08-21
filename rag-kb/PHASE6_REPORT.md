# Phase 6 报告：联网兜底（库外问题自动搜索并入库）

> 本阶段为方案（V2.0）之外的**功能扩展**，由用户明确新增需求驱动：“知识库中没有的信息，希望联网搜索后回答并存入知识库”。
> 不偏离原方案锁定栈（本地 BGE-M3 + Chroma + 本地重排 + 云端 DeepSeek），仅在“检索无果”时新增一个可插拔的联网分支，并把结果回灌进同一套已验证的摄取/索引管线。

## 1. 目标与设计

- **触发条件（程序化）**：本地混合检索 → 重排后，若 `ranked` 为空 或 重排 `top1 分数 < fallback_threshold`（默认 0.3，bge-reranker 分数）→ 判定“知识库无相关信息”，触发联网兜底。
  - 阈值来自 `config.yaml` 的 `web_search.fallback_threshold`，可微调。
- **联网搜索**：可插拔后端（见 §3），默认 `tavily`（用户选定），支持 `duckduckgo`（免 key）/ `bing` / `serper`。
- **回答**：用检索结果构造上下文，DeepSeek 以 `web=True` 模式生成带 `[n]` 引用的答案（引用来源 URL，且 prompt 约束“不编造”）。
- **自动入库（闭环关键）**：搜索结果写入 `data/raw/web/<时间戳>_<问题>.md`（含答案 + 来源链接），随后调用 `ingest_all()` 增量重建索引。下次同类问题直接从库命中，**不再联网**。
- **可关闭**：CLI `--no-web`、界面“联网兜底”复选框（默认开）；`config.yaml` 的 `web_search.enabled` 总开关。

## 2. 触发与闭环流程

```
问题 → 建索引(增量) → 混合检索 → 重排
   ├─ top1 分数 ≥ 阈值        → 本地覆盖 → 本地生成（带 [n] 引用）
   └─ top1 分数 < 阈值(或无命中)
        → 联网搜索 → web 模式生成（带 [n] 引用 URL）
        → 写入 data/raw/web/*.md → 增量重建索引（入库）
        → 下次同类问题：本地直接命中，不再联网
```

## 3. 新增 / 修改文件

| 文件 | 变更 |
|---|---|
| `src/websearch.py` | **新增**：可插拔搜索后端（tavily / duckduckgo / bing / serper）。`web_search(query, n, backend, api_key)` 返回统一结构 `[{title,url,snippet}]`。key 走 `.env` 的 `WEB_SEARCH_API_KEY`；后端可用 `WEB_SEARCH_BACKEND` 临时覆盖。 |
| `src/rerank.py` | 重排结果每项附加 `score` 字段（供覆盖判断，不破坏下游）。 |
| `src/generate.py` | `generate(query, ranked, web=False)`：新增 `web=True` 的联网检索结果 prompt（引用 URL、不编造）。 |
| `src/cli.py` | `answer_question` 接入兜底分支 + `save_web_note`（落盘 web 笔记）+ `--web/--no-web`；`_log` 增加 `web_fallback` 字段；返回 `(ranked, context, answer, web_used, web_results)`。 |
| `src/ingest.py` | `classify` 支持 `web` 父目录 → type `web`，使自动入库的笔记进入索引。 |
| `src/config.py` | 解析 `web_search.save_dir` 绝对路径 + `WEB_SEARCH_API_KEY` 环境变量覆盖。 |
| `config.yaml` | 新增 `web_search` 段（enabled/backend: tavily/api_key/top_k/fallback_threshold:0.3/auto_ingest:true/save_dir）。 |
| `app.py` | 侧栏“🌐 联网兜底”复选框；web 分支展示真实联网来源；类型过滤增加 `web`。 |
| `requirements.txt` | 加 `ddgs`（DuckDuckGo 后端）、`requests`（tavily/bing/serper 后端）。 |
| `README.md` | 增补 Phase 6 用法（触发、开关、后端切换、入库闭环）。 |

## 4. 验证结果（真实运行）

环境：Windows + 托管 Python 3.13 + 方舟 DeepSeek（真实调用）。默认后端临时切 `duckduckgo`（免 key，验证链路；国内可达）。

**① 首次提问（库外）** — `2024年巴黎奥运会中国代表团获得多少枚金牌？`
- 本地检索 top 重排分 `0.000 < 0.3` → 触发联网 ✅
- DuckDuckGo 返回 5 条来源 ✅
- DeepSeek 生成答案：`中国体育代表团在2024年巴黎奥运会上共获得40枚金牌，创下中国境外参加奥运会的最多金牌纪录 [4]`（带引用）✅
- 写入 `data/raw/web/20260814_144447_2024年巴黎奥运会中国代表团获得多少枚金牌.md` ✅
- 增量重建：`新增/变更 1 个文件（6 子块）` → 自动入库成功 ✅
- `web_used = True` ✅

**② 二次提问（同一问题，验证入库闭环）**
- `web_used = False`（不再联网）✅
- 检索命中直接来自刚入库的 `data/raw/web/*.md` 笔记 ✅
- 答案一致正确：`40枚金牌… [1][4]` ✅

**结论**：联网搜索 → 回答 → 自动入库 → 下次直接命中 的闭环完整可用，符合需求。

## 5. 使用说明

```bash
# 库外问题（自动联网并入库）
.venv\Scripts\python.exe -m src.cli "你库里没有的问题？"

# 仅用本地知识库（关闭联网）
.venv\Scripts\python.exe -m src.cli "问题" --no-web

# 切换后端（免改配置）：duckduckgo 免 key、国内可用；tavily 需在 .env 填 WEB_SEARCH_API_KEY
set WEB_SEARCH_BACKEND=duckduckgo
```

界面：`streamlit run app.py` → 侧栏勾选“🌐 联网兜底”，库外问题会显示联网来源并自动入库。

## 6. 注意事项

- **默认后端 `tavily` 需 key**：在 `.env` 增加 `WEB_SEARCH_API_KEY=<你的 Tavily key>` 即可真实联网。未填 key 时兜底会打印明确错误提示（不静默降级）。
- **想免 key 立刻用**：把 `config.yaml` 的 `web_search.backend` 改为 `duckduckgo`（已验证国内可用，质量一般）；或用 `WEB_SEARCH_BACKEND=duckduckgo` 临时覆盖。
- **质量护栏**：web 模式 prompt 约束“只能依据检索结果、不编造”；`fallback_threshold` 避免对含糊问题误触发联网。
- **入库即永久**：联网结果落盘到 `data/raw/web/`，会进入索引并随 `--rebuild`/备份一起保留，可随时人工复核或删除。
