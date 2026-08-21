# 个人 RAG 问答知识库（Agent 学习主题）— Phase 0–6 已落地

按敲定方案（RAG知识库方案.docx，V2.0）执行：Phase 0 锁栈 → Phase 1 MVP → Phase 2 全量管线 → Phase 3 评估 → Phase 4 交互与运行 → Phase 5 迭代（增量同步 + 季度评估）→ Phase 6 联网兜底（库外问题自动搜索并入库）。

## 锁定技术栈
- 框架：LangChain
- Embedding：本地 BGE-M3（低配降级 bge-small-zh-v1.5）
- 向量库：本地 Chroma（持久化）
- 重排：本地 bge-reranker-v2-m3
- 生成：云端 DeepSeek（经火山引擎方舟 Ark 的 OpenAI 兼容端点）
- 运行模式：本地 embedding + 本地向量库，云端 LLM

## 目录
- `config.yaml` 技术栈配置
- `src/ingest.py` 解析 + 分块（标题层级优先 / 代码表格保整 / 每块带元数据）
- `src/embed.py` 本地 BGE-M3
- `src/store.py` Chroma 持久化 + 文档级 hash 去重
- `src/retrieve.py` 混合检索（BM25 jieba + 向量，RRF 融合，token 预算）+ `expand_parents` 父块展开
- `src/rerank.py` 本地重排
- `src/generate.py` DeepSeek 生成（带引用）
- `src/cli.py` CLI 问答 + 结构化日志（query/命中/满意度；支持 --type/--source 过滤、--no-parent、--rebuild）
- `src/backup.py` 向量库备份（带时间戳归档 + 保留策略；`python -m src.backup`）
- `app.py` 可选 Streamlit 交互界面（`streamlit run app.py`）
- `src/sync.py` Phase 5 增量同步（先备份后增量重建，报告落 `logs/sync_history/`）
- `src/quarterly_eval.py` Phase 5 季度全量评估（复用离线+端到端，报告落 `logs/eval_history/`）
- `scripts/run_sync.bat` / `scripts/run_quarterly_eval.bat` Windows 一键调度脚本
- `src/eval_offline.py` 离线检索评估（Recall@k）
- `data/raw/{docs,notes,papers,code,web}` 知识源（web 为 Phase 6 自动入库目录）
- `eval/questions.json` 10 道评估题

## 运行

API Key / 端点统一放项目根 `.env`（已含方舟 key 与本地模型路径，密钥勿提交），`src/config.py` 会自动读取。
```bash
# 1) 装依赖（已装可跳过）
.venv/Scripts/pip.exe install -r requirements.txt
python download_models.py        # 预下载 BGE-M3 / reranker / 小模型（联网；离线可用 models/ 已下好的）

# 2) 离线检索评估（不调 LLM，先验证检索）
.venv/Scripts/python.exe -m src.eval_offline

# 3) 建索引并问答（.env 已配好 key，直接跑即可）
.venv/Scripts/python.exe -m src.cli "ReAct 的核心思想是什么？"

# 元数据过滤：只看代码源
.venv/Scripts/python.exe -m src.cli "ReAct 怎么循环？" --type code

# 关闭父-子展开（直接用子块喂 LLM，用于对比）
.venv/Scripts/python.exe -m src.cli "ReAct 是什么？" --no-parent

# 强制全量重建索引
.venv/Scripts/python.exe -m src.cli --rebuild

# 4) Phase 3 端到端评估（RAGAS 指标，真实调用 DeepSeek 裁判）
.venv/Scripts/python.exe -m src.eval_ragas
#   输出：logs/ragas_eval.json（报告） + logs/failure_cases.jsonl（失败案例快照）

# 5) Phase 4 交互与运行
# 5a) 可选 Streamlit 界面（复用全链路；答案带 [n] 引用，界面可点 👍/👎 记满意度）
.venv/Scripts/python.exe -m streamlit run app.py
#   浏览器打开 http://localhost:8501

# 5b) 结构化日志：每次问答写入 logs/qa.log（query / 命中 / 满意度）。
#     交互模式问答后或界面点击反馈后，满意度（1-5）回写最近一条同 query 记录。

# 5c) 定期备份向量库：data/chroma -> backups/chroma_YYYYMMDD-HHMMSS.tar.gz，保留最近 5 份
.venv/Scripts/python.exe -m src.backup          # 立即备份一次
#     用 Windows 任务计划程序 / cron 每日调用此命令，即实现“定期备份”。

# 5d) Docker 可选：见仓库 Dockerfile + .dockerignore（模型与向量库建议挂载，不入库）。

# 6) Phase 5 迭代：增量同步 + 季度评估（方案收尾）
# 6a) 增量同步（每 1–2 周，把新增/变更文档放入 data/raw 对应子目录后运行）：
.venv/Scripts/python.exe -m src.sync              # 先备份再增量重建
.venv/Scripts/python.exe -m src.sync --rebuild     # 全量重建（如切换分块策略后）
#     报告：logs/sync_history/sync_<ts>.json + latest.json（含新增/变更/删除清单、块计数）

# 6b) 季度全量评估（每季度一次，真实调用 LLM 裁判）：
.venv/Scripts/python.exe -m src.quarterly_eval             # 评估当前索引
.venv/Scripts/python.exe -m src.quarterly_eval --sync-first  # 评估前先增量同步
#     报告：logs/eval_history/quarterly_<YYYYQn>.json + latest.json（Recall@k + RAGAS 四指标 + 趋势）

# 6c) 定期调度（Windows 任务计划程序，schtasks 命令行示例）：
#     每 2 周同步一次（周二 03:00）
schtasks /create /tn "RAG_Sync_Biweekly" /tr "E:\workbuddygongzuokongjian\4.日常办公\rag-kb\scripts\run_sync.bat" /sc weekly /mo 2 /d TUE /st 03:00
#     每 3 个月评估一次（1/4/7/10 月 1 日 04:00）
schtasks /create /tn "RAG_Quarterly_Eval" /tr "E:\workbuddygongzuokongjian\4.日常办公\rag-kb\scripts\run_quarterly_eval.bat" /sc monthly /mo 3 /d 1 /st 04:00
#     也可直接用 scripts/run_sync.bat / run_quarterly_eval.bat 手动双击运行。

# 6d) Phase 6 联网兜底（库内无相关信息时，自动联网搜索 → 回答 → 入库）
#     触发：本地混合检索后，若重排 top1 分数 < fallback_threshold（默认 0.3）即视为“库里没有”，
#           自动调用联网搜索（默认 Tavily，需 key；或设 backend: duckduckgo 免 key），
#           用检索结果生成带 [n] 引用的答案，并把结果写入 data/raw/web/ 后增量重建索引（下次直接命中）。
.venv/Scripts/python.exe -m src.cli "2024年巴黎奥运会中国金牌数？"   # 库里没有 → 联网回答并入库
.venv/Scripts/python.exe -m src.cli "同一个库外问题再问一次"        # 已入库 → 不再联网，直接命中

#     关闭联网兜底（仅用本地知识库）：
.venv/Scripts/python.exe -m src.cli "问题" --no-web
#     临时切换搜索后端（无需改 config，用环境变量）：
set WEB_SEARCH_BACKEND=duckduckgo   # 免 key，国内可用（已验证）；tavily 需先填 WEB_SEARCH_API_KEY
```

`.env` 关键项：`DEEPSEEK_API_KEY`（方舟 key）、`RAG_LLM_BASE_URL`（方舟端点）、`RAG_LLM_MODEL`（模型名）、
`RAG_EMBEDDING_MODEL` / `RAG_RERANKER_MODEL`（本地 BGE 路径）、`WEB_SEARCH_API_KEY`（Tavily 等需 key 的搜索后端）、
`WEB_SEARCH_BACKEND`（临时切后端，如 `duckduckgo` 免 key）。均可被同名环境变量临时覆盖。

未设置 `DEEPSEEK_API_KEY` 时，CLI 仍会完成“检索→重排”并展示命中，仅跳过生成。

> 注：Phase 3 未使用 `ragas` 包本体——`ragas==0.4.3` 在 langchain 1.x 下导入期硬依赖已移除的
> `langchain_community.chat_models.vertexai`。改用锁定栈内同一套 DeepSeek（裁判）+ BGE-M3（embedding）
> 复刻其 4 指标定义（faithfulness/answer_relevancy/context_precision/context_recall），结果可比。
> 详见 `PHASE3_REPORT.md`。

## Phase 2 已具备的能力
- 父-子检索（small-to-big）：子块 embedding/检索，父块文本喂 LLM；父块映射存 `data/chroma/.parents.json`。
- 增量更新：仅重嵌新增/变更文件；已删文件自动从索引裁剪；策略版本变更自动全量重建。
- 元数据过滤前置：`--type` / `--source` 在向量与 BM25 召回前生效。
- 离线评估：Recall@1=0.7 / @3=0.9 / @5=1.0（达标）。
