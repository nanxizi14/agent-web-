@echo off
chcp 65001 >nul
setlocal

REM ===== 一键启动个人 RAG 知识库（Agent 学习主题）=====
REM 关键：必须用项目自带的 .venv Python 启动，不能用系统/其他 Python，
REM       否则读不到 .env 里的 key，界面会报“未检测到 DEEPSEEK_API_KEY”。

cd /d "E:\workbuddygongzuokongjian\4.日常办公\rag-kb"

REM 1) 先释放被占用的 8501 端口（避免旧进程占坑导致新服务读不到 key）
".venv\Scripts\python.exe" -c "import psutil, time; [psutil.Process(c.pid).terminate() for c in psutil.net_connections(kind='inet') if c.laddr.port==8501 and c.pid]; time.sleep(1)"

REM 2) 用项目自带的 .venv Python 启动 Streamlit（独立窗口，关掉该窗口即停止）
start "" /min ".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501 --server.address 127.0.0.1

REM 3) 等待服务就绪后自动打开浏览器
timeout /t 6 >nul
start "" http://localhost:8501

echo 知识库已启动，浏览器正在打开 http://localhost:8501
echo （若浏览器未自动弹出，请手动访问该地址；关闭弹出的 python 窗口即可停止服务）
pause
