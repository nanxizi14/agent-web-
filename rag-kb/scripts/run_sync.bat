@echo off
REM Phase 5 增量同步（每 1-2 周运行一次）
cd /d "E:\workbuddygongzuokongjian\4.日常办公\rag-kb"
call .venv\Scripts\activate.bat
python -m src.sync
