"""
DeAOT (Decoupling Features in Hierarchical Propagation for Video Object Segmentation) 模块
提供视频目标跟踪和分割功能
"""

import sys
import os
from pathlib import Path

# 添加 powerGuardV2 目录到 Python 路径（确保 deot.aot.* 绝对导入能工作）
current_dir = Path(__file__).parent
powerguard_root = current_dir.parent  # powerGuardV2 目录
if str(powerguard_root) not in sys.path:
    sys.path.insert(0, str(powerguard_root))

# 添加 deot 目录到 Python 路径
if str(current_dir) not in sys.path:
    sys.path.insert(0, str(current_dir))

# 添加 aot 目录到 Python 路径
aot_dir = current_dir / 'aot'
if str(aot_dir) not in sys.path:
    sys.path.insert(0, str(aot_dir))

# 尝试导入核心模块
try:
    from .aot_tracker import AOTTracker, get_aot
    DEAOT_AVAILABLE = True
except ImportError as e:
    AOTTracker = None
    get_aot = None
    DEAOT_AVAILABLE = False
    import logging
    logging.warning(f"DeAOT 核心模块导入失败: {e}")

__all__ = ['AOTTracker', 'get_aot', 'DEAOT_AVAILABLE']
