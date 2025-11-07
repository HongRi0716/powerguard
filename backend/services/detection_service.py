"""
检测服务：支持 OWLv2 和 GroundingDINO
"""
import logging
import supervision as sv
import numpy as np
from typing import Optional, TYPE_CHECKING
import sys
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# 类型检查时导入，运行时延迟导入
if TYPE_CHECKING:
    from models.detection.groundingdino_model import GroundingDINOModel
    from models.detection.owlv2_model import OWLv2Model

# 延迟导入，避免在模型不可用时报错
GroundingDINOModel = None
try:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from models.detection.groundingdino_model import GroundingDINOModel as _GroundingDINOModel
    GroundingDINOModel = _GroundingDINOModel
    GROUNDINGDINO_AVAILABLE = True
except ImportError:
    GROUNDINGDINO_AVAILABLE = False
    logger.warning("GroundingDINOModel 不可用")

OWLv2Model = None
try:
    from models.detection.owlv2_model import OWLv2Model as _OWLv2Model
    OWLv2Model = _OWLv2Model
    OWLV2_AVAILABLE = True
except ImportError:
    OWLV2_AVAILABLE = False
    logger.warning("OWLv2Model 不可用")


class DetectionService:
    """检测服务，支持 OWLv2 和 GroundingDINO"""

    def __init__(
        self,
        config: Optional[dict] = None,
        model_type: Optional[str] = None,
        owlv2_config: Optional[dict] = None,
        gdino_config: Optional[dict] = None,
        owlv2_model: Optional["OWLv2Model"] = None,
        gdino_model: Optional["GroundingDINOModel"] = None,
    ):
        """
        初始化检测服务

        Args:
            config: 完整配置字典（包含type和各模型配置）
            model_type: 检测模型类型 ('owlv2' 或 'groundingdino')
            owlv2_config: OWLv2 配置字典（可选）
            gdino_config: GroundingDINO 配置字典（可选）
            owlv2_model: 已有的 OWLv2Model 实例（可选，优先使用）
            gdino_model: 已有的 GroundingDINOModel 实例（可选，优先使用）
        """
        # 支持传入完整配置字典
        if config is not None:
            model_type = config.get('type', 'owlv2')
            owlv2_config = config.get('owlv2', {})
            gdino_config = config.get('groundingdino', {})

        # 默认值
        if model_type is None:
            model_type = 'owlv2'

        self.model_type = model_type.lower()
        self.owlv2_model = None
        self.gdino_model = None
        self.detector = None  # 通用检测器引用

        # 优先使用传入的模型实例
        if model_type == "owlv2":
            if owlv2_model is not None:
                self.owlv2_model = owlv2_model
                self.detector = owlv2_model
                logger.info("DetectionService 初始化完成（复用已有 OWLv2 模型）")
            elif owlv2_config and OWLV2_AVAILABLE:
                try:
                    self.owlv2_model = OWLv2Model(
                        model_name=owlv2_config.get(
                            "model_name", "google/owlv2-base-patch16"
                        ),
                        device=owlv2_config.get("device", "cuda"),
                        threshold=owlv2_config.get("threshold", 0.1),
                    )
                    self.detector = self.owlv2_model
                    logger.info("DetectionService 初始化完成（新建 OWLv2 模型）")
                except Exception as e:
                    logger.error(f"OWLv2 模型初始化失败: {e}")
                    raise
            else:
                logger.warning("OWLv2 不可用，DetectionService 将以占位模式运行")

        elif model_type == "groundingdino":
            if gdino_model is not None:
                self.gdino_model = gdino_model
                self.detector = gdino_model
                logger.info("DetectionService 初始化完成（复用已有 GroundingDINO 模型）")
            elif gdino_config and GROUNDINGDINO_AVAILABLE:
                try:
                    # 解析路径（相对路径转绝对路径）
                    config_path = gdino_config.get("config_path")
                    checkpoint_path = gdino_config.get("checkpoint_path")

                    if config_path and not os.path.isabs(config_path):
                        project_root = Path(__file__).parent.parent.parent
                        config_path = str(project_root / config_path)

                    if checkpoint_path and not os.path.isabs(checkpoint_path):
                        project_root = Path(__file__).parent.parent.parent
                        checkpoint_path = str(project_root / checkpoint_path)

                    self.gdino_model = GroundingDINOModel(
                        config_path=config_path,
                        checkpoint_path=checkpoint_path,
                        device=gdino_config.get("device", "cuda"),
                        box_threshold=gdino_config.get("box_threshold", 0.35),
                        text_threshold=gdino_config.get(
                            "text_threshold", 0.25),
                    )
                    logger.info("DetectionService 初始化完成（新建 GroundingDINO 模型）")
                except Exception as e:
                    logger.error(f"GroundingDINO 模型初始化失败: {e}")
                    raise
            else:
                logger.warning("GroundingDINO 不可用，DetectionService 将以占位模式运行")
        else:
            raise ValueError(f"不支持的模型类型: {model_type}")

    def detect_from_text(
        self, image: np.ndarray, text_prompt: str, threshold: Optional[float] = None
    ) -> sv.Detections:
        """
        基于文本提示进行检测

        Args:
            image: 输入图像 (BGR 格式)
            text_prompt: 文本提示，如 "person", "person with safety helmet"
            threshold: 置信度阈值（可选）

        Returns:
            sv.Detections: 检测结果
        """
        if self.model_type == "owlv2":
            if self.owlv2_model is None:
                logger.warning("OWLv2 模型未初始化，返回空检测")
                return sv.Detections.empty()

            # 解析文本提示（支持逗号分隔的多个类别）
            text_queries = [q.strip() for q in text_prompt.split(",")]

            # 执行检测
            results = self.owlv2_model.detect(image, text_queries, threshold)

            if len(results["boxes"]) == 0:
                return sv.Detections.empty()

            # 转换为 supervision Detections
            detections = sv.Detections(
                xyxy=results["boxes"], confidence=results["scores"]
            )

            # 添加类别信息
            detections.data = {
                "class_names": results["class_names"],
                "labels": results["label_texts"],
            }

            return detections

        elif self.model_type == "groundingdino":
            if self.gdino_model is None:
                logger.warning("GroundingDINO 模型未初始化，返回空检测")
                return sv.Detections.empty()

            # GroundingDINO 使用 box_threshold 和 text_threshold
            box_threshold = threshold if threshold is not None else self.gdino_model.box_threshold

            return self.gdino_model.detect_to_sv_detections(
                image=image,
                text_prompt=text_prompt,
                box_threshold=box_threshold,
            )
        else:
            raise ValueError(f"不支持的模型类型: {self.model_type}")
