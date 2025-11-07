"""
分割模型模块
包含各种图像分割模型的实现
"""

# 延迟导入SAM模型
__all__ = ["SAMModel", "SAMPredictor"]


def get_sam_model():
    """获取 SAM 模型"""
    from .sam.sam_model import SAMModel
    return SAMModel


def get_sam_predictor():
    """获取 SAM 预测器"""
    from .sam.sam_predictor import SAMPredictor
    return SAMPredictor


# 尝试直接导入（如果依赖可用）
try:
    from .sam.sam_model import SAMModel
except ImportError:
    SAMModel = None

try:
    from .sam.sam_predictor import SAMPredictor
except ImportError:
    SAMPredictor = None
