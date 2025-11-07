#!/bin/bash
# PowerGuard V2 启动脚本 (Linux/Mac)

cd "$(dirname "$0")/../backend"

echo "正在启动 PowerGuard V2 后端服务..."
echo "服务地址: http://localhost:8000"
echo "API文档: http://localhost:8000/docs"
echo ""

python main.py

