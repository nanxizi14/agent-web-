# 可选：将知识库打包为容器（方案 Phase 4 标注「Docker 可选」）。
# 关键点：BGE 模型（models/，GB 级）与向量库（data/chroma）默认不入库，
#         生产可用挂载卷或预下载，避免镜像过大、便于增量更新。
FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# 模型从镜像站下载（离线可挂载本地 models/）；失败不阻断镜像构建
ENV HF_ENDPOINT=https://hf-mirror.com
RUN python download_models.py || true

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
