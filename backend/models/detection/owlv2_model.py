"""
OWLv2 文本引导目标检测模型
"""
import logging
import numpy as np
from typing import Optional, List
import torch

logger = logging.getLogger(__name__)

# 检查 transformers 是否可用
try:
    from transformers import Owlv2Processor, Owlv2ForObjectDetection
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    logger.warning("transformers 库不可用，OWLv2 功能将被禁用")


class OWLv2Model:
    """OWLv2 零样本目标检测模型"""

    def __init__(
        self,
        model_name: str = "google/owlv2-base-patch16",
        device: str = "cuda",
        threshold: float = 0.1,
    ):
        """
        初始化 OWLv2 模型

        Args:
            model_name: 模型名称或路径
            device: 运行设备 (cuda/cpu)
            threshold: 检测阈值
        """
        if not TRANSFORMERS_AVAILABLE:
            raise ImportError("需要安装 transformers 库: pip install transformers")

        self.device = device if torch.cuda.is_available() else "cpu"
        self.threshold = threshold
        self.model_name = model_name

        logger.info(f"正在加载 OWLv2 模型: {model_name}")

        try:
            self.processor = Owlv2Processor.from_pretrained(model_name)
            self.model = Owlv2ForObjectDetection.from_pretrained(
                model_name
            ).to(self.device)
            self.model.eval()
            logger.info(f"OWLv2 模型加载成功 (设备: {self.device})")
        except Exception as e:
            logger.error(f"OWLv2 模型加载失败: {e}")
            raise

    def detect(
        self,
        image: np.ndarray,
        text_queries: List[str],
        threshold: Optional[float] = None,
    ) -> dict:
        """
        执行目标检测

        Args:
            image: 输入图像 (BGR 或 RGB 格式)
            text_queries: 文本查询列表，如 ["person", "car"]
            threshold: 检测阈值（可选）

        Returns:
            检测结果字典，包含:
                - boxes: 边界框坐标 [N, 4]
                - scores: 置信度分数 [N]
                - labels: 类别标签索引 [N]
                - class_names: 类别名称列表
                - label_texts: 格式化的标签文本
        """
        if threshold is None:
            threshold = self.threshold

        try:
            # 转换图像格式 (BGR -> RGB)
            if len(image.shape) == 3 and image.shape[2] == 3:
                image_rgb = image[:, :, ::-1]  # BGR to RGB
            else:
                image_rgb = image

            # 转换为 PIL Image
            from PIL import Image
            pil_image = Image.fromarray(image_rgb.astype('uint8'))

            # 处理输入
            inputs = self.processor(
                text=text_queries,
                images=pil_image,
                return_tensors="pt"
            )
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

            # 推理
            with torch.no_grad():
                outputs = self.model(**inputs)

            # 后处理
            target_sizes = torch.tensor([pil_image.size[::-1]]).to(self.device)
            results = self.processor.post_process_object_detection(
                outputs=outputs,
                threshold=threshold,
                target_sizes=target_sizes
            )[0]

            # 转换结果
            boxes = results["boxes"].cpu().numpy()
            scores = results["scores"].cpu().numpy()
            labels = results["labels"].cpu().numpy()

            # 生成类别名称
            class_names = [text_queries[label] for label in labels]
            label_texts = [
                f"{text_queries[label]}: {score:.2f}"
                for label, score in zip(labels, scores)
            ]

            return {
                "boxes": boxes,
                "scores": scores,
                "labels": labels,
                "class_names": class_names,
                "label_texts": label_texts,
            }

        except Exception as e:
            logger.error(f"OWLv2 检测失败: {e}")
            # 返回空结果
            return {
                "boxes": np.array([]),
                "scores": np.array([]),
                "labels": np.array([]),
                "class_names": [],
                "label_texts": [],
            }

    def __del__(self):
        """清理资源"""
        if hasattr(self, 'model'):
            del self.model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

