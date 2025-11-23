"""
跟踪服务：集成检测、跟踪、分割功能
"""
from services.event_service import EventService
from services.zone_service import ZoneService
from services.face_service import FaceService
from services.detection_service import DetectionService
from services.segmentation_service import SegmentationService

import os
import logging
import numpy as np
import supervision as sv
from typing import Optional, Dict, Any, List
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))


logger = logging.getLogger(__name__)


class TrackingService:
    """统一的跟踪服务，集成所有功能"""

    def __init__(
        self,
        config: Dict[str, Any],
        face_service: Optional[FaceService] = None,
        zone_service: Optional[ZoneService] = None,
        event_service: Optional[EventService] = None,
    ):
        """
        初始化跟踪服务

        Args:
            config: 配置字典
            face_service: 人脸识别服务（可选）
            zone_service: 区域监控服务（可选）
            event_service: 事件处理服务（可选）
        """
        self.config = config
        self.face_service = face_service
        self.zone_service = zone_service
        self.event_service = event_service

        # 初始化检测服务
        self.detection_service = None
        detection_type = config.get("detection", {}).get("type", "owlv2")

        if detection_type == "owlv2":
            owlv2_config = config.get("owlv2", {})
            if owlv2_config:
                try:
                    self.detection_service = DetectionService(
                        model_type="owlv2",
                        owlv2_config=owlv2_config
                    )
                    logger.info("检测服务（OWLv2）初始化成功")
                except Exception as e:
                    logger.warning(f"OWLv2 检测服务初始化失败: {e}")

        elif detection_type == "groundingdino":
            gdino_config = config.get("groundingdino", {})
            if gdino_config:
                try:
                    self.detection_service = DetectionService(
                        model_type="groundingdino",
                        gdino_config=gdino_config
                    )
                    logger.info("检测服务（GroundingDINO）初始化成功")
                except Exception as e:
                    logger.warning(f"GroundingDINO 检测服务初始化失败: {e}")

        # 初始化分割服务
        self.segmentor = None
        segmentation_config = config.get("segmentation", {})
        if segmentation_config:
            try:
                self.segmentor = SegmentationService(segmentation_config)
                if self.segmentor.is_available():
                    logger.info("分割服务初始化成功")
                else:
                    logger.warning("分割服务配置存在但未启用或初始化失败")
                    self.segmentor = None
            except Exception as e:
                logger.warning(f"分割服务初始化失败: {e}")
                self.segmentor = None
        else:
            logger.debug("未配置分割服务")

        # 初始化跟踪器（支持多种类型）
        tracker_config = config.get("tracker", {})
        tracker_type = tracker_config.get("type", "bytetrack")

        self.tracker_type = tracker_type
        self.tracker = None

        if tracker_type == "bytetrack":
            try:
                self.tracker = sv.ByteTrack(
                    track_activation_threshold=tracker_config.get(
                        "track_activation_threshold", 0.25),
                    lost_track_buffer=tracker_config.get(
                        "lost_track_buffer", 30),
                    minimum_matching_threshold=tracker_config.get(
                        "minimum_matching_threshold", 0.8),
                    frame_rate=tracker_config.get("frame_rate", 30),
                )
                logger.info("ByteTrack 跟踪器初始化成功")
            except Exception as e:
                logger.warning(f"ByteTrack 初始化失败: {e}")

        elif tracker_type == "deaot":
            try:
                from models.tracking.deaot_tracker import DeAOTTracker
                checkpoint_path = tracker_config.get("checkpoint_path")
                if checkpoint_path:
                    # 解析相对路径
                    if not os.path.isabs(checkpoint_path):
                        project_root = Path(__file__).parent.parent.parent
                        checkpoint_path = str(project_root / checkpoint_path)

                    self.tracker = DeAOTTracker(
                        checkpoint_path=checkpoint_path,
                        device=tracker_config.get("device", "cuda"),
                        long_term_mem_gap=tracker_config.get(
                            "long_term_mem_gap", 9999),
                        max_len_long_term=tracker_config.get(
                            "max_len_long_term", 9999)
                    )
                    logger.info("DeAOT 跟踪器初始化成功")
                else:
                    logger.warning("DeAOT 需要 checkpoint_path，跳过初始化")
            except Exception as e:
                logger.warning(f"DeAOT 初始化失败: {e}")

        elif tracker_type == "sam2":
            try:
                from models.tracking.sam2_tracker import SAM2Tracker
                self.tracker = SAM2Tracker(
                    model_type=tracker_config.get(
                        "model_type", "sam2.1_hiera_base_plus"),
                    checkpoint_path=tracker_config.get(
                        "sam2_checkpoint_path"),  # 使用正确的配置键
                    device=tracker_config.get("device", "cuda")
                )
                logger.info("SAM2 跟踪器初始化成功")
            except Exception as e:
                logger.warning(f"SAM2 初始化失败: {e}")

        else:
            logger.warning(f"未知的跟踪器类型: {tracker_type}，将不使用跟踪")

        logger.info(f"TrackingService 初始化完成（跟踪器: {tracker_type}）")

    def process_frame(
        self,
        frame: np.ndarray,
        text_prompt: Optional[str] = None,
        threshold: Optional[float] = None,
        enable_face: bool = True,
        enable_zone: bool = True,
        enable_event: bool = True,
    ) -> Dict[str, Any]:
        """
        处理单帧图像

        Args:
            frame: 输入图像 (BGR 格式)
            text_prompt: 文本检测提示
            threshold: 检测阈值
            enable_face: 是否启用人脸识别
            enable_zone: 是否启用区域监控
            enable_event: 是否启用事件检测

        Returns:
            处理结果字典
        """
        result = {
            "detections": sv.Detections.empty(),
            "events": [],
            "frame_annotated": frame.copy(),
        }

        try:
            # 1. 目标检测
            if self.detection_service and text_prompt:
                detections = self.detection_service.detect_from_text(
                    frame, text_prompt, threshold
                )
                logger.debug(f"检测到 {len(detections)} 个目标")
            else:
                detections = sv.Detections.empty()

            # 2. 目标跟踪
            if self.tracker and len(detections) > 0:
                if self.tracker_type == "bytetrack":
                    detections = self.tracker.update_with_detections(
                        detections)
                elif self.tracker_type in ["deaot", "sam2"]:
                    detections = self.tracker.track(frame, detections)
                logger.debug(f"跟踪 {len(detections)} 个目标")

            # 3. 人脸识别
            if enable_face and self.face_service and len(detections) > 0:
                detections = self.face_service.associate_ids(frame, detections)
                logger.debug("人脸识别完成")

            # 4. 区域监控
            if enable_zone and self.zone_service and len(detections) > 0:
                detections = self.zone_service.check_zones(detections)
                logger.debug("区域监控完成")

            # 5. 事件生成
            events = []
            if enable_event and self.event_service and len(detections) > 0:
                events = self.event_service.generate_events(detections)
                logger.debug(f"生成 {len(events)} 个事件")

            result["detections"] = detections
            result["events"] = events

        except Exception as e:
            logger.error(f"处理帧时发生错误: {e}")
            import traceback
            logger.error(traceback.format_exc())

        return result

    def detect_from_text(
        self, image: np.ndarray, text_prompt: str, threshold: Optional[float] = None
    ) -> sv.Detections:
        """简化的检测接口"""
        if self.detection_service:
            return self.detection_service.detect_from_text(image, text_prompt, threshold)
        return sv.Detections.empty()

    def reset_tracker(self):
        """重置跟踪器"""
        if self.tracker:
            try:
                self.tracker.reset()
                logger.info("跟踪器已重置")
            except Exception as e:
                logger.error(f"重置跟踪器失败: {e}")
