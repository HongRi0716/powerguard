"""
分割服务 (Segmentation Service)
提供统一的图像分割接口，支持多种分割模型
"""

import logging
import numpy as np
import os
from typing import Optional, List
from pathlib import Path

logger = logging.getLogger(__name__)


class SegmentationService:
    """统一的分割服务接口

    支持的分割器:
    - SAM (Segment Anything Model)
    - SAM2 (Segment Anything Model 2)

    功能:
    - 点提示分割
    - 框提示分割  
    - 自动分割所有对象
    """

    def __init__(self, config: dict):
        """初始化分割服务

        Args:
            config: 分割配置字典
                {
                    'enabled': bool,
                    'provider': 'sam' | 'sam2',
                    'sam': {...},
                    'sam2': {...}
                }
        """
        self.enabled = config.get('enabled', False)
        self.provider = config.get('provider', 'sam')
        self.segmentor = None
        self.predictor = None
        self.generator = None

        if not self.enabled:
            logger.info("分割服务未启用")
            return

        logger.info(f"初始化分割服务，提供商: {self.provider}")
        self.segmentor = self._init_segmentor(config)

        if self.segmentor:
            self.predictor = self.segmentor.get_predictor()
            self.generator = self.segmentor.get_automask_generator()
            logger.info(f"分割服务初始化成功 (提供商: {self.provider})")
        else:
            logger.warning("分割服务初始化失败")

    def _init_segmentor(self, config):
        """根据配置初始化分割器"""
        try:
            if self.provider == 'sam':
                from models.segmentation.sam.sam_model import SamModelWrapper
                sam_config = config.get('sam', {})
                checkpoint_path = sam_config.get('checkpoint_path')

                # 如果checkpoint_path是相对路径，尝试解析为绝对路径
                if checkpoint_path:
                    if not os.path.isabs(checkpoint_path):
                        project_root = Path(__file__).parent.parent.parent
                        checkpoint_path = str(project_root / checkpoint_path)
                        # 如果还是不存在，尝试相对于backend目录
                        if not os.path.exists(checkpoint_path):
                            backend_root = Path(__file__).parent.parent
                            checkpoint_path_alt = str(
                                backend_root / sam_config.get('checkpoint_path'))
                            if os.path.exists(checkpoint_path_alt):
                                checkpoint_path = checkpoint_path_alt

                    # 检查checkpoint文件是否存在
                    if not os.path.exists(checkpoint_path):
                        logger.warning(
                            f"SAM checkpoint文件不存在: {checkpoint_path}")
                        logger.warning("分割服务将无法使用，请检查配置文件中的checkpoint_path")
                        return None

                return SamModelWrapper(
                    model_type=sam_config.get('model_type', 'vit_h'),
                    checkpoint_path=checkpoint_path,
                    device=sam_config.get('device', 'cuda')
                )

            elif self.provider == 'sam2':
                try:
                    from models.segmentation.sam2_model import SAM2ModelWrapper
                    sam2_config = config.get('sam2', {})
                    checkpoint_path = sam2_config.get('checkpoint_path')

                    # 如果checkpoint_path是相对路径，尝试解析为绝对路径
                    if checkpoint_path and not os.path.isabs(checkpoint_path):
                        project_root = Path(__file__).parent.parent.parent
                        checkpoint_path = str(project_root / checkpoint_path)

                    return SAM2ModelWrapper(
                        model_type=sam2_config.get(
                            'model_type', 'sam2.1_hiera_base_plus'),
                        checkpoint_path=checkpoint_path,
                        device=sam2_config.get('device', 'cuda')
                    )
                except ImportError:
                    logger.error("SAM2 模块不可用，请检查安装")
                    return None

            else:
                logger.error(f"未知的分割提供商: {self.provider}")
                return None

        except Exception as e:
            logger.exception(f"初始化分割器失败: {e}")
            return None

    def is_available(self) -> bool:
        """检查分割服务是否可用"""
        return self.enabled and self.segmentor is not None

    def segment_from_points(
        self,
        frame: np.ndarray,
        points: np.ndarray,
        labels: np.ndarray,
        multimask_output: bool = False
    ) -> Optional[np.ndarray]:
        """点提示分割

        Args:
            frame: 输入图像 (H, W, 3)
            points: 点坐标 (N, 2) [[x, y], ...]
            labels: 点标签 (N,) [1, 1, 0, ...] (1=前景, 0=背景)
            multimask_output: 是否返回多个掩码

        Returns:
            masks: 掩码数组 (1, H, W) 或 (3, H, W)
                   如果失败返回 None
        """
        if not self.is_available():
            logger.warning("分割服务不可用")
            return None

        try:
            self.predictor.set_image(frame)
            masks, scores, _ = self.predictor.predict(
                point_coords=points,
                point_labels=labels,
                multimask_output=multimask_output
            )

            logger.debug(f"点提示分割完成，生成 {len(masks)} 个掩码")
            return masks

        except Exception as e:
            logger.exception(f"点提示分割失败: {e}")
            return None

    def segment_from_box(
        self,
        frame: np.ndarray,
        box: np.ndarray,
        multimask_output: bool = False
    ) -> Optional[np.ndarray]:
        """单个框提示分割

        Args:
            frame: 输入图像 (H, W, 3)
            box: 单个边界框 (4,) [x1, y1, x2, y2]
            multimask_output: 是否返回多个掩码

        Returns:
            mask: 单个掩码 (H, W) 或 (1, H, W)
                 如果失败返回 None
        """
        if not self.is_available():
            logger.warning("分割服务不可用")
            return None

        try:
            self.predictor.set_image(frame)

            # 确保box是numpy数组
            if not isinstance(box, np.ndarray):
                box = np.array(box)

            # 确保box是1D数组
            if box.ndim > 1:
                box = box.flatten()

            mask, _, _ = self.predictor.predict(
                box=box,
                multimask_output=multimask_output
            )

            # 返回第一个掩码（通常是最好的）
            if multimask_output:
                return mask[0]  # 返回最佳掩码
            else:
                return mask[0] if isinstance(mask, np.ndarray) and mask.ndim > 2 else mask

        except Exception as e:
            logger.exception(f"框提示分割失败: {e}")
            return None

    def segment_from_boxes(
        self,
        frame: np.ndarray,
        boxes: np.ndarray,
        multimask_output: bool = False
    ) -> Optional[np.ndarray]:
        """框提示分割

        Args:
            frame: 输入图像 (H, W, 3)
            boxes: 边界框数组 (N, 4) [[x1, y1, x2, y2], ...]
            multimask_output: 是否返回多个掩码

        Returns:
            masks: 掩码数组 (N, H, W)
                   如果失败返回 None
        """
        if not self.is_available():
            logger.warning("分割服务不可用")
            return None

        try:
            self.predictor.set_image(frame)

            masks_list = []
            for box in boxes:
                mask, _, _ = self.predictor.predict(
                    box=box,
                    multimask_output=multimask_output
                )
                # 取第一个掩码（通常是最好的）
                masks_list.append(mask[0])

            masks = np.array(masks_list)
            logger.debug(f"框提示分割完成，生成 {len(masks)} 个掩码")
            return masks

        except Exception as e:
            logger.exception(f"框提示分割失败: {e}")
            return None

    def segment_from_text(
        self,
        frame: np.ndarray,
        text_prompt: str,
        detection_service=None
    ) -> Optional[np.ndarray]:
        """文本提示分割（需要配合检测器）

        Args:
            frame: 输入图像
            text_prompt: 文本描述
            detection_service: 检测服务实例

        Returns:
            masks: 掩码数组 (N, H, W)
        """
        if not self.is_available():
            logger.warning("分割服务不可用")
            return None

        if detection_service is None:
            logger.error("文本提示分割需要检测服务")
            return None

        try:
            # 步骤 1: 使用检测器找到对象
            detections = detection_service.detect_from_text(frame, text_prompt)

            if len(detections) == 0:
                logger.warning(f"未检测到匹配文本提示的对象: {text_prompt}")
                return None

            # 步骤 2: 使用边界框进行精确分割
            boxes = detections.xyxy
            masks = self.segment_from_boxes(frame, boxes)

            logger.info(f"文本提示分割完成，找到 {len(masks)} 个对象")
            return masks

        except Exception as e:
            logger.exception(f"文本提示分割失败: {e}")
            return None

    def segment_everything(self, frame: np.ndarray) -> Optional[List[dict]]:
        """自动分割所有对象

        Args:
            frame: 输入图像 (H, W, 3)

        Returns:
            masks: 掩码列表，每个元素包含:
                {
                    'segmentation': bool array (H, W),
                    'area': int,
                    'bbox': [x, y, w, h],
                    'predicted_iou': float,
                    'point_coords': [[x, y]],
                    'stability_score': float,
                    'crop_box': [x, y, w, h]
                }
        """
        if not self.is_available():
            logger.warning("分割服务不可用")
            return None

        try:
            masks = self.generator.generate(frame)
            logger.info(f"自动分割完成，找到 {len(masks)} 个对象")
            return masks

        except Exception as e:
            logger.exception(f"自动分割失败: {e}")
            return None


# 便捷函数
def create_segmentation_service(config: dict) -> SegmentationService:
    """创建分割服务实例

    Args:
        config: 配置字典

    Returns:
        SegmentationService 实例
    """
    return SegmentationService(config)


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.INFO)

    # 示例配置
    test_config = {
        'enabled': True,
        'provider': 'sam',
        'sam': {
            'model_type': 'vit_h',
            'checkpoint_path': '../data/checkpoints/sam_vit_h_4b8939.pth',
            'device': 'cuda'
        }
    }

    service = create_segmentation_service(test_config)
    print(f"分割服务可用: {service.is_available()}")
