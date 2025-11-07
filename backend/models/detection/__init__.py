"""
检测模型模块
包含各种目标检测模型的实现
"""

# 延迟导入，避免依赖问题
__all__ = ["OWLv2Model", "GroundingDINOModel"]


def get_owlv2_model():
    """获取 OWLv2 模型"""
    from .owlv2_model import OWLv2Model
    return OWLv2Model


def get_groundingdino_model():
    """获取 GroundingDINO 模型"""
    from .groundingdino_model import GroundingDINOModel
    return GroundingDINOModel


# 尝试直接导入（如果依赖可用）
try:
    from .owlv2_model import OWLv2Model
except ImportError:
    OWLv2Model = None

try:
    from .groundingdino_model import GroundingDINOModel
except ImportError:
    GroundingDINOModel = None
