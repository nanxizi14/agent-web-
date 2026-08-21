# API 配置说明（在哪里填密钥）

本项目需要两个 API Key 才能联网调用云端模型与搜索。本文件说明它们应该填在哪里、怎么填。

> 出于安全考虑，密钥不要明文写进会被提交或分享的文件。推荐填入 Windows 系统环境变量（本项目已按此方式隐藏密钥）。

---

## 一、需要填的 API Key

| 变量名 | 用途 | 必需 |
| --- | --- | --- |
| DEEPSEEK_API_KEY | 火山引擎方舟（Ark）托管的 DeepSeek 大模型调用密钥 | 是（核心问答） |
| WEB_SEARCH_API_KEY | 联网兜底搜索（Tavily）密钥；config.yaml 中 web_search.backend: tavily | 否（仅在启用联网兜底时） |

> 说明：本项目知识库本身（BGE-M3 向量 / Chroma / 重排器）全部本地运行，不需要联网 API。只有在「知识库没有答案 → 触发联网搜索」以及「调用大模型生成回答」时才用到上面两个 Key。

---

## 二、推荐方式：填到 Windows 系统环境变量（密钥不落项目）

### 步骤
1. 按 Win 键，搜索「编辑系统环境变量」并打开。
2. 点击右下角「环境变量(N)...」。
3. 在下方「系统变量」（对所有用户生效）或上方「用户变量」（仅当前用户）区域，点击「新建...」。
4. 逐条添加（值里只填真实的 key 字符串，不要带引号）：
   - 变量名：DEEPSEEK_API_KEY　　变量值：<你的方舟 Ark Key>
   - 变量名：WEB_SEARCH_API_KEY　变量值：<你的 Tavily Key>
5. 一路「确定」保存。
6. 重要：修改系统环境变量后，需要重启命令行窗口 / 重启启动脚本，新变量才会被程序读到。若服务已在运行，请先停止再启动（见下方「验证」）。

### 填完系统变量后，项目里的 .env 怎么办
- .env 中那两行密钥（DEEPSEEK_API_KEY=...、WEB_SEARCH_API_KEY=...）可以清空或整行删除，避免明文泄露。
- src/config.py 的加载规则是「系统环境变量已存在则不覆盖」（`if k not in os.environ`），所以系统变量优先、.env 不会再顶掉它。
- .env 里的非密钥项（RAG_LLM_BASE_URL、RAG_LLM_MODEL、RAG_EMBEDDING_MODEL、RAG_RERANKER_MODEL）不是秘密，可继续保留，方便本机路径/模型微调。

---

## 三、备选方式：填到项目根目录 .env（仅本机、勿提交）

若不想用系统环境变量，也可直接写在项目根 .env 文件里（路径：rag-kb/.env）：

DEEPSEEK_API_KEY=<你的方舟 Ark Key>
WEB_SEARCH_API_KEY=<你的 Tavily Key>

> 注意：.env 已在 .gitignore 中排除，不要用 git add 强行提交，也不要把它发给他人。此方式密钥仍以明文存于磁盘。

---

## 四、其他可覆盖的运行期变量（非密钥，按需）

这些可以从 .env 或系统变量覆盖，但通常保持默认即可（config.py 读取）：

| 变量名 | 默认值 / 说明 |
| --- | --- |
| RAG_LLM_BASE_URL | https://ark.cn-beijing.volces.com/api/v3（方舟 OpenAI 兼容端点） |
| RAG_LLM_MODEL | deepseek-v4-flash-260425 |
| RAG_EMBEDDING_MODEL | 本地 BGE-M3 路径（已下载到 models/，无需联网） |
| RAG_RERANKER_MODEL | 本地 bge-reranker-v2-m3 路径 |
| WEB_SEARCH_BACKEND | tavily（可选 duckduckgo 免 key / bing / serper） |

---

## 五、验证密钥已生效

启动服务（必须用项目虚拟环境，否则读不到 .env）：

.venv\Scripts\python.exe -c "import os; print('DEEPSEEK_API_KEY=', bool(os.getenv('DEEPSEEK_API_KEY'))); print('WEB_SEARCH_API_KEY=', bool(os.getenv('WEB_SEARCH_API_KEY')))"

- 两行都输出 True → 密钥已正确注入，可正常问答 / 联网兜底。
- 任一为 False → 检查变量名拼写、是否重启了终端、是否用 .venv\Scripts\python.exe 启动。

---

## 六、常见坑

- 用外层托管 Python（不是 .venv\Scripts\python.exe）启动 → 读不到 .env，界面报「未检测到 DEEPSEEK_API_KEY」。
- 改了系统环境变量但没重启终端/服务 → 新值未加载。
- 把 .env 提交到 Git 或发给别人 → 密钥泄露；务必保留 .gitignore 对 .env 的排除。
- 想彻底不留明文：系统环境变量 + 清空 .env 中两行密钥，是最佳实践。
