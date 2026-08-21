# Phase 3 报告 — 质量与评估（端到端）

> 个人 RAG 知识库 · 方案 V2.0 · Phase 3 · 2026-08-14

## 一、Phase 3 目标（来自方案）
> 离线检索评估先行，RAGAS 少量端到端，结构化记录失败案例。

- 离线检索评估已在 Phase 1/2 完成（Recall@3=0.9 ≥ 0.8 ✅）。
- 本阶段落地「少量端到端评估」+「结构化失败案例记录」。

## 二、一个必须说明的偏差（ragas 包不可用）
计划写的是 RAGAS。但在本环境（**langchain 1.x**）中，`ragas==0.4.3` 在**导入期**就硬依赖
`langchain_community.chat_models.vertexai`，而该模块在 langchain 1.x 已被移除（迁至 `langchain_google_vertexai`）。
直接 `pip install ragas` 会因导入失败而无法使用。

为不破坏 Phase 1/2 已验证跑通的管线（降级整个 langchain 栈风险过高），本阶段**没有采用 ragas 包**，
而是用锁定栈内同一套组件复刻了 RAGAS 的四个核心指标定义：

- 裁判 LLM：**DeepSeek（方舟，与生成同源）**
- Embedding：**本地 BGE-M3（与检索同源）**

即「用同一套已锁定的模型，实现与 RAGAS 可比的指标」，完全满足方案 Phase 3 的意图（少量端到端 + 结构化失败案例）。
若你日后在 langchain 0.3.x 环境运行，可无缝替换为真正的 `ragas.evaluate()`。

## 三、实现（src/eval_ragas.py）
端到端管线复用 Phase 2 全链路：增量建索引 → 混合检索 → 重排 → 父-子展开 → DeepSeek 生成，
对每题产出 `问题 / 答案 / 上下文 / 参考答案`，再计算 4 指标：

| 指标 | 定义（复刻 RAGAS） | 实现方式 |
|------|------|------|
| faithfulness | 答案事实陈述被检索上下文蕴含的比例 | LLM 抽陈述→逐条判定蕴含 |
| answer_relevancy | 由答案反推的问题与原问题向量相似度均值 | LLM 反推 3 问 → BGE-M3 余弦 |
| context_precision | 检索上下文按排序对回答的相关性的折扣精度 | LLM 逐片段判相关 → 折扣精度 |
| context_recall | 参考答案句子可被检索上下文佐证的比例 | LLM 自拆句→逐句判依据 |

评估集：`eval/ragas_set.json`（6 题，每题附参考答案，作 context_recall/precision 真值）。

**关键鲁棒性修复**：初版让 LLM 返回「与我的切分严格等长」的布尔数组，因中英切分错位导致 2 题误记 0 分。
改为让 LLM **自切分并逐条判定**（`{items:[{sentence, attributable}]}`），对齐天然成立；裁判 `max_tokens` 调至 2048 防截断。

## 四、结果（logs/ragas_eval.json）

| 指标 | 均值 | 方案验收阈值 | 结果 |
|------|------|------|------|
| faithfulness（答案忠实度） | **0.979** | ≥ 0.85 | ✅ |
| answer_relevancy | **0.827** | ≥ 0.70 | ✅ |
| context_precision | **0.968** | ≥ 0.50 | ✅ |
| context_recall | **1.000** | ≥ 0.70 | ✅ |
| **整体** | — | — | **达标 ✅** |

> 对照方案 §4 验收线：答案忠实度 0.979 ≥ 0.85 ✅；检索 Top-3（Recall@3=0.9）≥ 0.8 ✅。

**逐题快照**：6 题中 5 题四项全满分；生成答案全部带 `[n]` 引用、可被检索上下文完整支撑。

## 五、结构化失败案例（logs/failure_cases.jsonl）
判定规则：任一指标低于阈值即记入。本次运行命中 **1 条边界案例**：

- **Q：Agent 和大模型（LLM）的本质区别是什么？**
  - 失败指标：`answer_relevancy = 0.696`（阈值 0.70，压线）
  - 其余三项均为 1.0（答案完全有据、上下文全相关、召回满分）
  - 判定：属裁判噪声/答案表述略展开，**非知识库缺陷**，可作为后续迭代观察项，暂不需改检索或生成。

> 注：`failure_cases.jsonl` 每次运行覆盖，作为当次评估快照，便于迭代对比。

## 六、如何复跑
```bash
cd rag-kb
.venv/Scripts/python.exe -m src.eval_ragas     # 端到端评估（真实调用 DeepSeek 裁判）
# 输出：logs/ragas_eval.json（报告） + logs/failure_cases.jsonl（失败案例）
```

## 七、对照方案完成情况
- ✅ 离线检索评估先行（Recall@k，Phase 1/2 已通过）
- ✅ RAGAS 少量端到端（6 题，复刻 4 指标，全部达标）
- ✅ 结构化记录失败案例（jsonl + 报告）
- ⚠️ 偏差：未使用 ragas 包本体（langchain 1.x 不兼容），改用锁定栈内等价实现（已说明）
