# Phase 2 执行报告（全量 ingestion + 父-子检索 + 增量更新）

按敲定方案（RAG知识库方案.docx V2.0）的 Phase 2 推进，技术栈与运行模式未偏离。

## 一、本阶段落地的能力（对齐方案 Phase 2）
1. **四类源统一**：docs / notes / papers(PDF) / code 统一经 `ingest.load_file` 入库，解析与分块按类型走不同策略。
2. **父-子检索（small-to-big）默认开启**：
   - 先切「父块」（粗粒度，保留完整语境，喂给 LLM 生成答案）；
   - 再把父块切「子块」（细粒度，用于 embedding 与检索，命中更准）；
   - 子块元数据携带 `parent_id`，检索命中后由 `expand_parents` 回溯到父块文本；
   - 父块映射持久化到 `data/chroma/.parents.json`。
3. **增量更新强化（含裁剪）**：
   - 文档级 hash 去重：仅 embedding 新增/变更文件，未变更跳过；
   - **已删除文件自动裁剪**：从 Chroma 与父块映射移除其 children/parents；
   - 策略版本标记 `parent-child-v1`：small-to-big 切换时自动全量重建；
   - 稳定 child id（`parent_id::cN`）便于 `add_documents` / `delete`。
4. **元数据过滤前置**：`--type` / `--source` 在向量与 BM25 召回前生效（`retrieve._filtered_indices`）。
5. **Top-k token 预算约束**：沿用 Phase 1，已作用于父块展开阶段。

## 二、验证结果
- 离线检索评估（父-子，检索在子块上）：`Recall@1=0.7 / @3=0.9 / @5=1.0`，与 Phase 1 持平（small-to-big 不退化检索指标，仅改善喂给 LLM 的上下文质量）。
- 索引规模：5 个样例文件 → 19 子块 / 12 父块映射。
- 父块展开：问「ReAct 框架的核心思想」命中 6 子块，去重展开为 3 个父块喂 LLM，答案带 `[1][3]` 引用。
- 增量跳过：二次运行输出「无新增/变更/删除，直接加载已有索引」。
- 元数据过滤：`--type code` 仅返回 `react_agent_example.py` 命中。
- 裁剪：加入临时文件 → 「新增/变更 1 个文件（父块映射 13）」；删除临时文件 → 「删除 1 个文件（父块映射 12）」，召回不受影响。

## 三、代码变更
- `src/ingest.py`：重写为父-子分块，返回 `(children, parents_map)`。
- `src/store.py`：增量 + 父块映射持久化 + 删除裁剪 + 策略版本重建。
- `src/retrieve.py`：新增 `expand_parents`。
- `src/cli.py`：argparse 化，暴露 `--type/--source/--no-parent/--rebuild`，重排后接父块展开。
- `config.yaml`：新增 `chunking.parent_strategy/parent_size`、`retrieval.use_parent_context`。

## 四、下一步（Phase 3/4/5）
- Phase 3：在离线检索评估基础上，跑少量 RAGAS 端到端（需 LLM）。
- Phase 4：可选 Streamlit 界面；结构化日志已就位。
- Phase 5：1–2 周同步源、增量重建；季度全量评估。
