# Phase 1 MVP 执行报告（个人 RAG 知识库 · Agent 学习主题）

> 按敲定方案（RAG知识库方案.docx V2.0）执行，未偏离选型与阶段。
> 生成时间：2026-08-14 · 状态：MVP 最小闭环跑通 ✅

## 一、锁定技术栈（已落地）
| 模块 | 选型 | 运行状态 |
|------|------|----------|
| 框架 | LangChain | ✅ |
| Embedding | 本地 BGE-M3 | ✅ 权重已落地 `models/BAAI/bge-m3` |
| 向量库 | 本地 Chroma（持久化） | ✅ 索引存 `data/chroma` |
| 重排 | 本地 bge-reranker-v2-m3 | ✅ 权重已落地 `models/BAAI/bge-reranker-v2-m3` |
| 生成 LLM | 云端 DeepSeek（OpenAI 兼容） | ⏳ 已接线，待 `DEEPSEEK_API_KEY` |

## 二、已实现能力（对齐方案 Phase 1）
- 解析 + 分块：标题层级优先、代码块/表格保整、每块带元数据（source/type/title）。
- 混合检索：BM25（jieba 中文分词）+ 向量召回，Reciprocal Rank Fusion 融合。
- 重排：本地 bge-reranker-v2-m3 重排 Top 候选。
- Top-k token 预算约束 + 元数据过滤前置。
- 文档级 hash 去重（增量建索引，已验证“无新增/变更”时直接加载）。
- 结构化日志（query / 命中 / 满意度）。

## 三、验证结果
### 1) 离线检索评估（不调 LLM，10 题）
```
Recall@1 = 0.7
Recall@3 = 0.9   ← 方案验收线 Top-3 ≥ 0.8 ✅
Recall@5 = 1.0
```
明细：`logs/eval_offline.json`

### 2) CLI 全链路样例（问题：ReAct 框架的核心思想是什么？）
重排后 Top 命中正确指向 `react_paper.pdf` 与 `react_agent_example.py`，
证明检索 + 重排质量达标。生成因本环境无 DeepSeek key 跳过（代码已接好）。

## 四、如何运行
```bash
cd rag-kb
# 普通机器：直接跑（模型自动从 HuggingFace 下载）
.venv/Scripts/pip.exe install -r requirements.txt
.venv/Scripts/python.exe -m src.eval_offline
set DEEPSEEK_API_KEY=sk-...
.venv/Scripts/python.exe -m src.cli "ReAct 的核心思想是什么？"

# 本沙箱（HF 官方源不可达，已手动下载到 models/）：
set RAG_EMBEDDING_MODEL=models/BAAI/bge-m3
set RAG_RERANKER_MODEL=models/BAAI/bge-reranker-v2-m3
```
详见 `README.md`。

## 五、下一步（待用户确认后进入）
- Phase 2 全量 ingestion（四类源统一 + 父-子检索默认开启 + 增量更新强化）
- Phase 3 评估（RAGAS 少量端到端）
- Phase 4 交互（可选 Streamlit）/ Phase 5 迭代
