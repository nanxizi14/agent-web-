"""向量库备份（Phase 4）。

- 将 data/chroma（含 chroma.sqlite3、UUID 段、.parents.json、.ingest_hashes.json）
  打包为带时间戳的 .tar.gz 归档，存到 backups/。
- 保留最近 keep 份（默认 5），超出自动清理最旧的。
- 模型文件（GB 级）与原始源文件不纳入备份，可分别重下 / 自行版本管理。
- 用法：
    python -m src.backup                 # 默认保留 5 份
    python -m src.backup --keep 10
  定期运行（如每日凌晨）：Windows 任务计划程序 / cron 调用上面命令即可。
"""
import argparse
import shutil
from datetime import datetime
from pathlib import Path

from .config import CONFIG

BACKUP_DIR = Path("backups")


def backup_store(keep: int = 5) -> Path:
    """打包当前向量库为带时间戳归档，并按 keep 清理旧备份。返回归档路径。"""
    chroma = Path(CONFIG["paths"]["persist_dir"])
    if not chroma.exists():
        raise FileNotFoundError(f"向量库目录不存在：{chroma}（请先运行一次问答完成建索引）")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest_base = BACKUP_DIR / f"chroma_{ts}"  # make_archive 会自动追加 .tar.gz
    archive = shutil.make_archive(str(dest_base), "gztar", root_dir=str(chroma.parent), base_dir=chroma.name)
    size_mb = Path(archive).stat().st_size / (1024 * 1024)
    print(f"[backup] 已备份向量库 -> {archive}  ({size_mb:.2f} MB)")
    _prune(keep)
    return Path(archive)


def _prune(keep: int):
    if keep <= 0:
        return
    pats = sorted(BACKUP_DIR.glob("chroma_*.tar.gz"), key=lambda p: p.stat().st_mtime)
    excess = pats[:-keep] if len(pats) > keep else []
    for old in excess:
        old.unlink()
        print(f"[backup] 已清理旧备份 -> {old.name}")


def list_backups() -> list:
    return sorted(BACKUP_DIR.glob("chroma_*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)


def main():
    ap = argparse.ArgumentParser(description="备份向量库（Phase 4）")
    ap.add_argument("--keep", type=int, default=5, help="保留最近 N 份（默认 5；0=不清理）")
    args = ap.parse_args()
    backup_store(keep=args.keep)


if __name__ == "__main__":
    main()
