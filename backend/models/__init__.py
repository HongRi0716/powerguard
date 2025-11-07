"""
PowerGuard V2 模型模块
统一管理所有AI模型，包括检测、分割、跟踪和人脸识别
"""

__all__ = [
    # 检测模型
    "OWLv2Model",
    "GroundingDINOModel",
    # 分割模型
    "SAMModel",
    "SAMPredictor",
    # 跟踪模型
    "Tracker",
    "DeAOTTracker",
    "SAM2Tracker",
    # 人脸模型
    "FaceDetector",
    "FaceRecognizer",
]

# ==================== 检测模型 ====================
try:
    from .detection.owlv2_model import OWLv2Model
except ImportError:
    OWLv2Model = None

try:
    from .detection.groundingdino_model import GroundingDINOModel
except ImportError:
    GroundingDINOModel = None


# ==================== 分割模型 ====================
try:
    from .segmentation.sam.sam_model import SAMModel
except ImportError:
    SAMModel = None

try:
    from .segmentation.sam.sam_predictor import SAMPredictor
except ImportError:
    SAMPredictor = None


# ==================== 跟踪模型 ====================
try:
    from .tracking.tracker import Tracker
except ImportError:
    Tracker = None

try:
    from .tracking.deaot_tracker import DeAOTTracker
except ImportError:
    DeAOTTracker = None

try:
    from .tracking.sam2_tracker import SAM2Tracker
except ImportError:
    SAM2Tracker = None


# ==================== 人脸识别模型 ====================
try:
    from .face.face_detector import FaceDetector
except ImportError:
    FaceDetector = None

try:
    from .face.face_recognizer import FaceRecognizer
except ImportError:
    FaceRecognizer = None
