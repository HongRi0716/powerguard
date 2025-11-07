#!/bin/bash
# PowerGuard V2 - Linux/Mac 模型权重下载脚本

echo "============================================================"
echo "PowerGuard V2 - 模型权重下载"
echo "============================================================"
echo

# 切换到项目根目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

# 检查 Python
if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到 Python3，请先安装 Python 3.9+"
    exit 1
fi

echo "开始下载模型权重..."
echo

# 运行下载脚本
python3 scripts/download_all_weights.py

if [ $? -ne 0 ]; then
    echo
    echo "下载过程中出现错误！"
    exit 1
fi

echo
echo "============================================================"
echo "下载完成！"
echo "============================================================"
echo
echo "接下来你可以："
echo "1. 运行 scripts/start_server.sh 启动服务器"
echo "2. 查看 QUICKSTART.md 了解快速开始指南"
echo

exit 0

