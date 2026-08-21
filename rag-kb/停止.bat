@echo off
chcp 65001 >nul
setlocal

REM ===== 一键停止个人 RAG 知识库 =====
cd /d "E:\workbuddygongzuokongjian\4.日常办公\rag-kb"

".venv\Scripts\python.exe" -c "import psutil, time; procs=[psutil.Process(c.pid) for c in psutil.net_connections(kind='inet') if c.laddr.port==8501 and c.pid]; [p.terminate() for p in procs]; time.sleep(1); [p.kill() for p in procs if p.is_running()]; print('已停止知识库服务' if procs else '当前没有运行中的知识库服务')"

pause
