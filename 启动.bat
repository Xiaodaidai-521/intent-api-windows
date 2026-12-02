@echo off
chcp 65001 >nul
cd /d %~dp0
echo 正在启动意图网络智能体，请稍候，浏览器会自动打开控制台...
where python >nul 2>nul
if %errorlevel%==0 (set PY=python) else (set PY=py)
%PY% -c "import smolagents" 2>nul
if %errorlevel% neq 0 (echo 首次运行：正在安装智能体框架 smolagents，需联网一次... & %PY% -m pip install "smolagents[openai]")
%PY% server.py
pause
