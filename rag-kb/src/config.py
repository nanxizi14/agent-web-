"""加载锁定技术栈配置，并解析为绝对路径 / 环境变量覆盖。"""
import os
from pathlib import Path
import yaml

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv():
    """从项目根 .env 读取运行期变量（不引入额外依赖）；已存在的环境变量不覆盖。"""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


def load_config(path=None):
    _load_dotenv()
    path = Path(path) if path else (BASE_DIR / "config.yaml")
    with open(path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # 环境变量覆盖（不改变方案，仅运行期灵活）
    cfg["embedding"]["model"] = os.getenv("RAG_EMBEDDING_MODEL", cfg["embedding"]["model"])
    cfg["reranker"]["model"] = os.getenv("RAG_RERANKER_MODEL", cfg["reranker"]["model"])
    cfg["llm"]["api_key"] = os.getenv("DEEPSEEK_API_KEY", cfg["llm"].get("api_key", ""))
    cfg["llm"]["base_url"] = os.getenv("RAG_LLM_BASE_URL", cfg["llm"].get("base_url"))
    cfg["llm"]["model"] = os.getenv("RAG_LLM_MODEL", cfg["llm"].get("model"))

    # 联网搜索 key 覆盖（不落明文）
    if "web_search" in cfg:
        if not cfg["web_search"].get("api_key"):
            cfg["web_search"]["api_key"] = os.getenv("WEB_SEARCH_API_KEY", "")
        if "save_dir" in cfg["web_search"]:
            cfg["web_search"]["save_dir"] = str(BASE_DIR / cfg["web_search"]["save_dir"])

    # 解析为绝对路径
    cfg["paths"]["raw_dir"] = str(BASE_DIR / cfg["paths"]["raw_dir"])
    cfg["paths"]["persist_dir"] = str(BASE_DIR / cfg["paths"]["persist_dir"])
    cfg["paths"]["log_dir"] = str(BASE_DIR / cfg["paths"]["log_dir"])
    cfg["paths"]["eval_file"] = str(BASE_DIR / cfg["paths"]["eval_file"])
    return cfg


CONFIG = load_config()
