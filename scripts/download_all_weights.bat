@echo off
REM PowerGuard V2 - Windows 模型权重下载脚本

echo ============================================================
echo PowerGuard V2 - 模型权重下载
echo ============================================================
echo.

REM 切换到项目根目录
cd /d "%~dp0.."

REM 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到 Python，请先安装 Python 3.9+
    pause
    exit /b 1
)

echo 开始下载模型权重...
echo.

REM 运行下载脚本
python scripts\download_all_weights.py

if errorlevel 1 (
    echo.
    echo 下载过程中出现错误！
    pause
    exit /b 1
)

echo.
echo ============================================================
echo 下载完成！
echo ============================================================
echo.
echo 接下来你可以：
echo 1. 运行 scripts\start_server.bat 启动服务器
echo 2. 查看 QUICKSTART.md 了解快速开始指南
echo.

pause

