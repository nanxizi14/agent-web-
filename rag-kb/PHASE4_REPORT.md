# Phase 4 报告 — 交互与运行

> 个人 RAG 知识库 · 方案 V2.0 · Phase 4 · 2026-08-14

## 一、Phase 4 目标（来自方案）
> CLI + 可选 Streamlit；结构化日志（query/命中/满意度）；定期备份向量库；Docker 可选。

## 二、实现清单（对照方案逐项）
- ✅ **CLI**：沿用 Phase 1/2 的 `src/cli.py`（`--type`/`--source` 过滤、`--no-parent`、`--rebuild`、`-i` 交互），本次未改动其检索/生成链路。
- ✅ **可选 Streamlit**：新增 `app.py`，复用 `answer_question` 全链路；界面展示答案（带 `[n]` 引用）、检索命中列表、类型过滤、父-子开关，并支持 👍/👎 满意度反馈。不引入新模型/新依赖栈。
- ✅ **结构化日志（query/命中/满意度）**：`qa.log` 本就有 query/命中；本次补齐满意度——答案产出后由交互模式或界面收集 1–5 分（👍/👎 映射 5/1），回写最近一条同 query 记录（不阻塞生成）。
- ✅ **定期备份向量库**：新增 `src/backup.py`，将 `data/chroma`（sqlite + UUID 段 + `.parents.json` + `.ingest_hashes.json`）打包为带时间戳 `.tar.gz` 存 `backups/`，保留最近 5 份；`python -m src.backup`。README 给出 Windows 任务计划程序 / cron 定期运行说明。
- ⚪ **Docker 可选**：提供 `Dockerfile` + `.dockerignore` 模板（模型与向量库建议挂载、不入库），未强制构建（沙箱无 docker，且方案标注可选）。

## 三、文件变更
- 新增：`app.py`、`src/backup.py`、`Dockerfile`、`.dockerignore`
- 修改：`src/cli.py`（满意度收集与回写）、`requirements.txt`（+streamlit）、`README.md`（Phase 4 用法）、`.gitignore`（+backups/）

## 四、验证结果
1. **备份**：生成 `backups/chroma_20260814-133719.tar.gz`（0.13 MB），归档含 `chroma.sqlite3` / `.parents.json` / `.ingest_hashes.json` / UUID 段 ✅
2. **Streamlit 冒烟**：后台启动，`/_stcore/health` 返回 `ok`，日志无 Traceback，显示服务就绪 ✅
3. **满意度回写**：端到端问答「ReAct 的核心思想是什么？」生成带 `[1][2]` 引用答案，`qa.log` 末条 `satisfaction=5` ✅

## 五、对照方案完成情况
| 方案 Phase 4 要求 | 结果 |
|------|------|
| CLI | ✅ |
| 可选 Streamlit | ✅ |
| 结构化日志（含满意度） | ✅ |
| 定期备份向量库 | ✅ |
| Docker 可选 | ⚪ 提供模板（允许可选，未构建） |

## 六、用法速查
```bash
# 界面（浏览器开 http://localhost:8501）
.venv/Scripts/python.exe -m streamlit run app.py
# 立即备份向量库（可用任务计划/cron 定期跑）
.venv/Scripts/python.exe -m src.backup
# 满意度：界面点 👍/👎，或 CLI 问答后输入 1-5
```

## 七、下一步（Phase 5 迭代）
1–2 周同步源、增量重建；季度全量评估（复用 `src.eval_offline` / `src.eval_ragas`）。
