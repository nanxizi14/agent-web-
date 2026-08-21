@echo off
REM Phase 5 季度全量评估（每季度运行一次）
cd /d "E:\workbuddygongzuokongjian\4.日常办公\rag-kb"
call .venv\Scripts\activate.bat
python -m src.quarterly_eval --sync-first
