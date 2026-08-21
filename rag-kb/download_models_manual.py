"""手动下载 BGE 模型到本地（绕开 huggingface_hub 在镜像上的 ./ 路径 404 问题）。

下载到 models/<repo>/ 原始目录结构，sentence-transformers / CrossEncoder 可直接从本地目录加载。
用法：python download_models_manual.py
"""
import json
import os
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
OUT = BASE / "models"
MIRROR = "https://hf-mirror.com"
ENDPOINT_API = f"{MIRROR}/api/models"

REPOS = ["BAAI/bge-m3", "BAAI/bge-reranker-v2-m3", "BAAI/bge-small-zh-v1.5"]
SKIP_PREFIX = ("onnx/", "imgs/")
SKIP_NAME = (".gitattributes", "README.md")


def list_files(repo: str):
    u = f"{ENDPOINT_API}/{repo}"
    d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "python"}), timeout=30).read())
    return [s["rfilename"] for s in d.get("siblings", [])]


def fetch(url, dest, retries=5):
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "python"})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                total = int(r.headers.get("Content-Length", 0) or 0)
                got = 0
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        pct = got * 100 // total
                        print(f"\r    {pct:3d}% {got//1e6}/{total//1e6}MB", end="", flush=True)
            print()
            return True
        except Exception as e:
            print(f"\n  [retry {attempt}/{retries}] {e}")
    return False


def download_repo(repo: str):
    dest_root = OUT / repo
    print(f"\n=== {repo} -> {dest_root} ===")
    files = list_files(repo)
    needed = [f for f in files if not f.startswith(SKIP_PREFIX) and f not in SKIP_NAME]
    for f in needed:
        url = f"{MIRROR}/{repo}/resolve/main/{f}"
        d = dest_root / f
        d.parent.mkdir(parents=True, exist_ok=True)
        if d.exists() and d.stat().st_size > 0:
            print(f"  skip {f} (exists)")
            continue
        print(f"  GET {f}")
        if not fetch(url, d):
            raise SystemExit(f"下载失败: {f}")


if __name__ == "__main__":
    for repo in REPOS:
        download_repo(repo)
    print("\nALL MODELS DOWNLOADED to", OUT)
