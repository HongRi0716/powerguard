"""
AOT (Associating Objects with Transformers) 核心模块
提供视频目标分割和跟踪的核心算法
"""

import sys
import os
from pathlib import Path

# 确保当前目录在 Python 路径中
current_dir = Path(__file__).parent
if str(current_dir) not in sys.path:
    sys.path.insert(0, str(current_dir))

# 导出核心模块
__all__ = [
    'build_vos_model',
    'build_engine',
    'load_network',
]

# 尝试导入核心功能
try:
    from .networks.models import build_vos_model
    from .networks.engines import build_engine
    from .utils.checkpoint import load_network
except ImportError as e:
    import logging
    logging.warning(f"AOT 核心模块导入失败: {e}")
    build_vos_model = None
    build_engine = None
    load_network = None
