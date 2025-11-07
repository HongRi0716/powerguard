"""
跟踪模型模块
包含各种目标跟踪模型的实现
"""

# 延迟导入，避免依赖问题
__all__ = ["Tracker", "DeAOTTracker", "SAM2Tracker", "PromptGenerator"]


def get_tracker():
    """获取主跟踪器"""
    from .tracker import Tracker
    return Tracker


def get_deaot_tracker():
    """获取 DeAOT 跟踪器"""
    from .deaot_tracker import DeAOTTracker
    return DeAOTTracker


def get_sam2_tracker():
    """获取 SAM2 跟踪器"""
    from .sam2_tracker import SAM2Tracker
    return SAM2Tracker


def get_prompt_generator():
    """获取提示生成器"""
    from .prompt_generator import PromptGenerator
    return PromptGenerator


# 尝试直接导入（如果依赖可用）
try:
    from .tracker import Tracker
except ImportError:
    Tracker = None

try:
    from .deaot_tracker import DeAOTTracker
except ImportError:
    DeAOTTracker = None

try:
    from .sam2_tracker import SAM2Tracker
except ImportError:
    SAM2Tracker = None

try:
    from .prompt_generator import PromptGenerator
except ImportError:
    PromptGenerator = None
