"""
SAM-DeAOT 集成器 (SAM-DeAOT Integrator)
协调 SAM 分割和 DeAOT 跟踪的集成工作流程
"""

import numpy as np
import logging
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)


class SAMDeAOTIntegrator:
    """SAM 和 DeAOT 的集成协调器

    职责:
    1. 将SAM分割结果转换为DeAOT输入格式
    2. 管理对象ID映射和分配
    3. 处理多种提示模式（点、框、文本）
    4. 发现和添加新对象

    工作流程:
    Frame + Prompts → SAM分割 → 掩码 → 格式转换 → DeAOT跟踪
    """

    def __init__(self, segmentation_service, deaot_tracker):
        """初始化集成器

        Args:
            segmentation_service: SegmentationService 实例
            deaot_tracker: DeAOTTracker 实例
        """
        self.segmentation = segmentation_service
        self.tracker = deaot_tracker

        # 对象管理
        self.object_registry = {}  # 对象ID映射表
        self.next_obj_id = 1      # 下一个可用的对象ID
        self.current_mask = None  # 当前帧的掩码

        logger.info("SAM-DeAOT 集成器初始化完成")

    def initialize_from_prompts(
        self,
        frame: np.ndarray,
        prompts: Dict
    ) -> Optional[np.ndarray]:
        """从提示初始化跟踪

        完整流程:
        1. 根据提示类型调用相应的SAM分割方法
        2. 将二值掩码合并为整数掩码矩阵
        3. 分配对象ID
        4. 初始化DeAOT跟踪

        Args:
            frame: 输入帧 (H, W, 3)
            prompts: 提示字典 {
                'type': 'point' | 'box' | 'text',
                'data': 具体的提示数据
            }

        Returns:
            merged_mask: 合并的掩码矩阵 (H, W)
                - 0: 背景
                - 1, 2, 3, ...: 各对象ID
                如果失败返回 None

        Example:
            >>> prompts = {
            ...     'type': 'point',
            ...     'data': {
            ...         'coords': np.array([[100, 100], [200, 200]]),
            ...         'labels': np.array([1, 1])
            ...     }
            ... }
            >>> mask = integrator.initialize_from_prompts(frame, prompts)
        """
        if not self.segmentation.is_available():
            logger.error("分割服务不可用，无法初始化跟踪")
            return None

        try:
            # 步骤 1: 根据提示类型获取掩码
            masks = self._get_masks_from_prompts(frame, prompts)

            if masks is None or len(masks) == 0:
                logger.warning("未能从提示生成掩码")
                return None

            # 步骤 2: 合并掩码并分配ID
            merged_mask = self._merge_masks(masks)

            # 步骤 3: 初始化DeAOT
            obj_num = len(np.unique(merged_mask)) - 1  # 减去背景
            if obj_num == 0:
                logger.warning("掩码中没有对象")
                return None

            # 调用DeAOT的add_reference_frame
            # 注意：不同的DeAOT实现可能有不同的参数
            try:
                if hasattr(self.tracker, 'add_reference_frame'):
                    self.tracker.add_reference_frame(
                        frame, merged_mask, obj_num, frame_step=0)
                elif hasattr(self.tracker, 'add_reference'):
                    self.tracker.add_reference(frame, merged_mask)
                else:
                    logger.error(
                        "DeAOT跟踪器没有add_reference_frame或add_reference方法")
                    return None
            except Exception as e:
                logger.exception(f"DeAOT初始化失败: {e}")
                return None

            self.current_mask = merged_mask
            self.next_obj_id = obj_num + 1

            logger.info(f"已初始化 {obj_num} 个对象的跟踪")
            return merged_mask

        except Exception as e:
            logger.exception(f"初始化跟踪失败: {e}")
            return None

    def _get_masks_from_prompts(
        self,
        frame: np.ndarray,
        prompts: Dict
    ) -> Optional[np.ndarray]:
        """从提示生成掩码

        Args:
            frame: 输入帧
            prompts: 提示字典

        Returns:
            masks: 掩码数组 (N, H, W) 或 None
        """
        prompt_type = prompts.get('type')
        prompt_data = prompts.get('data')

        if not prompt_data:
            logger.error("提示数据为空")
            return None

        try:
            if prompt_type == 'point':
                # 点提示分割
                coords = prompt_data.get('coords')
                labels = prompt_data.get('labels')

                if coords is None or labels is None:
                    logger.error("点提示缺少坐标或标签")
                    return None

                # 确保是numpy数组
                coords = np.array(coords)
                labels = np.array(labels)

                masks = self.segmentation.segment_from_points(
                    frame, coords, labels, multimask_output=False
                )
                return masks

            elif prompt_type == 'box':
                # 框提示分割
                boxes = prompt_data.get('boxes')

                if boxes is None:
                    logger.error("框提示缺少边界框")
                    return None

                # 确保是numpy数组
                boxes = np.array(boxes)

                masks = self.segmentation.segment_from_boxes(
                    frame, boxes, multimask_output=False
                )
                return masks

            elif prompt_type == 'text':
                # 文本提示分割（需要检测服务）
                text = prompt_data.get('text')
                detection_service = prompt_data.get('detection_service')

                if text is None:
                    logger.error("文本提示缺少文本内容")
                    return None

                if detection_service is None:
                    logger.error("文本提示分割需要检测服务")
                    return None

                masks = self.segmentation.segment_from_text(
                    frame, text, detection_service
                )
                return masks

            else:
                logger.error(f"未知的提示类型: {prompt_type}")
                return None

        except Exception as e:
            logger.exception(f"从提示生成掩码失败: {e}")
            return None

    def _merge_masks(self, masks: np.ndarray) -> np.ndarray:
        """合并多个二值掩码为单个整数掩码矩阵

        SAM输出格式 → DeAOT输入格式:
        - SAM: 多个二值掩码 (N, H, W) 或 (H, W)
        - DeAOT: 单个整数掩码 (H, W)，每个对象有唯一ID

        处理策略:
        - 后面的掩码不会覆盖前面的掩码（避免重叠）
        - 对象ID从1开始递增
        - 背景为0

        Args:
            masks: 掩码数组
                - 可以是 (N, H, W) 多个掩码
                - 可以是 (H, W) 单个掩码
                - 可以是 list of (H, W) 掩码

        Returns:
            merged_mask: (H, W) 整数掩码
                - 0: 背景
                - 1, 2, 3, ...: 各对象ID

        Example:
            >>> masks = np.array([
            ...     [[0, 1, 1], [0, 1, 1]],  # 对象1
            ...     [[1, 1, 0], [1, 1, 0]]   # 对象2
            ... ])
            >>> merged = _merge_masks(masks)
            >>> # merged = [[2, 1, 1], [2, 1, 1]]
        """
        # 统一格式为 (N, H, W)
        if isinstance(masks, list):
            masks = np.array(masks)

        if masks.ndim == 2:  # 单个掩码 (H, W)
            masks = masks[np.newaxis, ...]
        elif masks.ndim != 3:
            raise ValueError(f"掩码维度错误: {masks.ndim}，应为2或3")

        n, h, w = masks.shape
        merged = np.zeros((h, w), dtype=np.uint8)

        # 从1开始分配ID
        for idx, mask in enumerate(masks, start=1):
            # 只在背景区域分配新ID（避免覆盖已有对象）
            merged[mask & (merged == 0)] = idx

        logger.debug(f"合并了 {n} 个掩码，生成 {len(np.unique(merged))-1} 个对象")
        return merged

    def update_with_new_objects(
        self,
        frame: np.ndarray,
        track_mask: np.ndarray,
        new_detections
    ) -> np.ndarray:
        """发现并添加新对象

        用于动态场景中出现新对象时，自动更新跟踪

        流程:
        1. 使用检测框对新对象进行分割
        2. 找出未被跟踪的区域
        3. 分配新的对象ID
        4. 更新DeAOT记忆

        Args:
            frame: 当前帧
            track_mask: DeAOT当前跟踪的掩码 (H, W)
            new_detections: 新检测到的对象 (supervision.Detections)

        Returns:
            updated_mask: 更新后的掩码 (H, W)
        """
        if not self.segmentation.is_available():
            logger.warning("分割服务不可用，无法添加新对象")
            return track_mask

        if len(new_detections) == 0:
            return track_mask

        try:
            # 步骤 1: 为新检测的对象生成掩码
            boxes = new_detections.xyxy
            new_masks = self.segmentation.segment_from_boxes(frame, boxes)

            if new_masks is None or len(new_masks) == 0:
                logger.warning("未能为新对象生成掩码")
                return track_mask

            # 步骤 2: 合并新掩码
            merged_new = self._merge_masks(new_masks)

            # 步骤 3: 只保留不与现有跟踪重叠的部分
            new_obj_mask = merged_new * (track_mask == 0)

            # 步骤 4: 重新分配ID（从当前最大ID之后开始）
            new_ids = np.unique(new_obj_mask)[1:]  # 跳过背景0
            max_existing_id = np.max(track_mask)

            for old_id in new_ids:
                new_id = max_existing_id + old_id
                new_obj_mask[new_obj_mask == old_id] = new_id

            # 步骤 5: 合并到跟踪掩码
            updated_mask = track_mask + new_obj_mask

            # 步骤 6: 更新DeAOT记忆
            obj_num = len(np.unique(updated_mask)) - 1

            try:
                if hasattr(self.tracker, 'add_reference_frame'):
                    self.tracker.add_reference_frame(
                        frame, updated_mask, obj_num, frame_step=0)
                elif hasattr(self.tracker, 'update_memory'):
                    self.tracker.update_memory(updated_mask)
            except Exception as e:
                logger.exception(f"更新DeAOT记忆失败: {e}")
                return track_mask

            self.current_mask = updated_mask
            self.next_obj_id = obj_num + 1

            logger.info(f"添加了 {len(new_ids)} 个新对象，当前共 {obj_num} 个对象")
            return updated_mask

        except Exception as e:
            logger.exception(f"添加新对象失败: {e}")
            return track_mask

    def get_current_mask(self) -> Optional[np.ndarray]:
        """获取当前帧的掩码"""
        return self.current_mask

    def get_object_count(self) -> int:
        """获取当前跟踪的对象数量"""
        if self.current_mask is None:
            return 0
        return len(np.unique(self.current_mask)) - 1

    def reset(self):
        """重置集成器状态"""
        self.object_registry.clear()
        self.next_obj_id = 1
        self.current_mask = None
        logger.info("SAM-DeAOT 集成器已重置")


# 便捷函数
def create_sam_deaot_integrator(segmentation_service, deaot_tracker):
    """创建SAM-DeAOT集成器实例"""
    return SAMDeAOTIntegrator(segmentation_service, deaot_tracker)


if __name__ == "__main__":
    # 测试代码
    logging.basicConfig(level=logging.INFO)

    print("SAM-DeAOT 集成器模块")
    print("功能: 协调SAM分割和DeAOT跟踪")
    print("\n支持的提示模式:")
    print("  - 点提示 (Point Prompts)")
    print("  - 框提示 (Box Prompts)")
    print("  - 文本提示 (Text Prompts)")
