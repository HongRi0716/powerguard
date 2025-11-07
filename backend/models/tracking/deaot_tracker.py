"""
DeAOT 视频目标跟踪模型
"""
import logging
import numpy as np
import supervision as sv
import cv2
from typing import Optional, List, Dict, Any
from pathlib import Path
import sys

logger = logging.getLogger(__name__)

# 尝试导入 DeAOT
try:
    # 导入 DeAOT 相关模块
    from deot import AOTTracker, get_aot, DEAOT_AVAILABLE as _DEAOT_AVAILABLE
    DEAOT_AVAILABLE = _DEAOT_AVAILABLE
    if DEAOT_AVAILABLE:
        logger.info("DeAOT 模块加载成功")
    else:
        logger.warning("DeAOT 模块不可用")
except ImportError as e:
    DEAOT_AVAILABLE = False
    AOTTracker = None
    get_aot = None
    logger.warning(f"DeAOT 模块不可用: {e}")


class DeAOTTracker:
    """DeAOT 视频目标跟踪器"""

    def __init__(
        self,
        checkpoint_path: str,
        config_path: Optional[str] = None,
        device: str = "cuda",
        long_term_mem_gap: int = 9999,
        max_len_long_term: int = 9999,
    ):
        """
        初始化 DeAOT 跟踪器

        Args:
            checkpoint_path: 模型权重路径
            config_path: 配置文件路径（可选）
            device: 运行设备 (cuda/cpu)
            long_term_mem_gap: 长期记忆间隔
            max_len_long_term: 最大长期记忆长度
        """
        if not DEAOT_AVAILABLE:
            raise ImportError("DeAOT 模块不可用，请检查 deot 目录")

        self.device = device
        self.checkpoint_path = checkpoint_path
        self.tracker = None

        logger.info("正在初始化 DeAOT 跟踪器...")

        try:
            # 准备 AOT 配置参数
            gpu_id = 0 if device == "cuda" else -1
            aot_args = {
                'phase': 'eval',
                'model': 'r50_deaotl',  # 使用 R50 DeAOTL 模型
                'model_path': checkpoint_path,
                'long_term_mem_gap': long_term_mem_gap,
                'max_len_long_term': max_len_long_term,
                'gpu_id': gpu_id
            }

            # 使用 get_aot 函数初始化跟踪器
            self.tracker = get_aot(aot_args)
            logger.info("DeAOT 跟踪器初始化成功")
        except Exception as e:
            logger.error(f"DeAOT 跟踪器初始化失败: {e}")
            raise

    def initialize(
        self,
        frame: np.ndarray,
        detections: sv.Detections,
        masks: List[np.ndarray]
    ) -> bool:
        """
        初始化跟踪器，使用第一帧和掩码

        Args:
            frame: 第一帧图像 (BGR格式)
            detections: 检测结果
            masks: 掩码列表，每个掩码对应一个对象

        Returns:
            bool: 初始化是否成功
        """
        if not self.tracker:
            logger.warning("跟踪器未初始化")
            return False

        if not masks or len(masks) == 0:
            logger.warning("没有提供掩码，无法初始化")
            return False

        try:
            # 将BGR转换为RGB（DeAOT通常需要RGB）
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w = frame_rgb.shape[:2]

            # 合并多个掩码为一个带ID的掩码
            # DeAOT需要每个对象有唯一的ID（从1开始，0是背景）
            combined_mask = np.zeros((h, w), dtype=np.int64)

            for i, mask in enumerate(masks):
                # 确保掩码是二值化的
                if mask.dtype != np.uint8:
                    mask = (mask > 0).astype(np.uint8)

                # 将掩码区域标记为对象ID（从1开始）
                obj_id = i + 1
                combined_mask[mask > 0] = obj_id

            # 计算对象数量
            obj_num = len(masks)

            # 调用DeAOT的add_reference_frame方法
            if hasattr(self.tracker, 'add_reference_frame'):
                self.tracker.add_reference_frame(
                    frame_rgb,
                    combined_mask,
                    obj_nums=[obj_num],
                    frame_step=0
                )
                logger.info(f"DeAOT跟踪器已初始化，跟踪 {obj_num} 个对象")
                return True
            elif hasattr(self.tracker, 'add_reference'):
                self.tracker.add_reference(frame_rgb, combined_mask)
                logger.info(f"DeAOT跟踪器已初始化，跟踪 {obj_num} 个对象")
                return True
            else:
                logger.error("DeAOT跟踪器没有add_reference_frame或add_reference方法")
                return False

        except Exception as e:
            logger.error(f"初始化DeAOT跟踪器失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False

    def track(
        self,
        frame: np.ndarray,
        detections: sv.Detections
    ) -> sv.Detections:
        """
        更新跟踪

        Args:
            frame: 当前帧图像
            detections: 当前帧的检测结果

        Returns:
            更新后的检测结果（包含跟踪ID）
        """
        if not self.tracker:
            logger.warning("跟踪器未初始化")
            return detections

        try:
            # DeAOT 跟踪逻辑
            # 这里需要根据实际的 DeAOT API 进行调整
            # 目前返回原始检测结果
            return detections

        except Exception as e:
            logger.error(f"DeAOT 跟踪失败: {e}")
            return detections

    def reset(self):
        """重置跟踪器"""
        if self.tracker and hasattr(self.tracker, 'reset'):
            self.tracker.reset()
            logger.info("DeAOT 跟踪器已重置")
