# Tracking module (integrating AOT/DeAOT tracker)

import logging
import numpy as np
import supervision as sv
from typing import Dict, Any

from core.segmentation import SegmentationModule
from models.tracking.tracker import Tracker
# from models.tracking.deaot import DeAOTModelWrapper # No longer needed

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')


class TrackingModule:
    """Orchestrates segmentation and tracking for multiple objects."""

    def __init__(self,
                 segmentation_module: SegmentationModule,
                 tracker_instance: Tracker,
                 module_config: Dict[str, Any]):
        """
        Initializes the TrackingModule.

        Args:
            segmentation_module (SegmentationModule): The segmentation module instance.
            tracker_instance (Tracker): The tracker instance.
            module_config (Dict[str, Any]): Configuration dictionary for the tracking module.
                                            Expected keys: sam_gap, auto_add_new_targets,
                                            lost_track_threshold, min_area, min_new_obj_iou,
                                            auto_detect_prompt (optional, defaults to 'person').
        """
        self.segmentation_module = segmentation_module
        self.tracker = tracker_instance
        self.module_config = module_config  # Store the config

        # --- Configuration ---
        # TODO: Validate config keys
        self.sam_gap = self.module_config.get(
            'sam_gap', 10)  # Use self.module_config

        # 获取并应用自动检测设置，明确记录日志
        auto_add_setting = self.module_config.get(
            'auto_add_new_targets', False)
        logging.info(
            f"TrackingModule: Initializing auto_add_new_targets from config: {auto_add_setting}")
        self.auto_add_new_targets = auto_add_setting

        # Frames inactive before declared lost. Use self.module_config
        self.lost_track_threshold = self.module_config.get(
            'lost_track_threshold', 30)
        # Minimum area for a detected mask to be tracked. Use self.module_config
        self.min_area = self.module_config.get('min_area', 100)
        # Min IoU for a new object to be considered 'new'. Use self.module_config
        self.min_new_obj_iou = self.module_config.get('min_new_obj_iou', 0.5)
        # New configurable auto-detect prompt
        self.auto_detect_prompt = self.module_config.get(
            'auto_detect_prompt', 'person')
        # 新增：是否使用掩码进行跟踪的设置
        self.use_masks_for_tracking = self.module_config.get(
            'use_masks_for_tracking', True)
        logging.info(
            f"TrackingModule: Using masks for tracking: {self.use_masks_for_tracking}")

        self.frame_counter = 0
        self.last_known_detections = sv.Detections.empty()  # Store latest tracks
        # Initialization state depends on the tracker being successfully initialized
        self.is_initialized = self.tracker.is_initialized
        # State for tracking lost objects
        self.last_seen_frame: Dict[int, int] = {}
        # Flag to temporarily disable internal auto-detection during UI interaction
        self.auto_detect_temporarily_disabled = False
        # 新增：标志，表示是否已尝试过首次自动检测
        self.initial_auto_detect_attempted = False

        logging.info("TrackingModule initialized.")

    def _initialize_tracker(self, frame: np.ndarray, initial_detections: sv.Detections) -> bool:
        """Internal method to initialize or re-initialize the tracker with given detections.

        Args:
            frame (np.ndarray): The frame associated with the detections
            initial_detections (sv.Detections): The detections to use for initialization

        Returns:
            bool: True if initialization succeeded, False otherwise
        """
        if frame is None:
            logging.error(
                "Cannot initialize tracker with None frame.")
            return False

        if initial_detections is None or len(initial_detections) == 0:
            logging.error(
                "Cannot initialize tracker with empty detections.")
            return False

        # 检查初始检测对象是否包含掩码数据
        if not hasattr(initial_detections, 'mask') or initial_detections.mask is None:
            logging.error(
                "Tracker initialization failed: Detections object does not have mask data. SAM segmentation may have failed.")
            return False

        logging.info("--- 开始执行 _initialize_tracker ---")
        logging.info(
            f"Initializing tracker with {len(initial_detections)} detections")

        try:
            # Clear previous tracks if any
            self.reset()  # 使用TrackingModule类中定义的reset方法

            # 根据use_masks_for_tracking参数决定是否保留掩码数据
            if not self.use_masks_for_tracking and hasattr(initial_detections, 'mask'):
                # 创建新的detections对象，只包含边界框数据
                logging.info("根据配置，跟踪时只使用边界框数据，忽略掩码")
                detections_for_tracker = sv.Detections(
                    xyxy=initial_detections.xyxy,
                    confidence=initial_detections.confidence if hasattr(
                        initial_detections, 'confidence') else None,
                    class_id=initial_detections.class_id if hasattr(
                        initial_detections, 'class_id') else None,
                    tracker_id=None  # 将由跟踪器分配
                )

                # 尝试通过统一接口update进行更新，该方法会路由到合适的内部方法
                logging.info("通过update方法初始化跟踪器")
                self.tracker.update(
                    frame=frame, detections=detections_for_tracker)
            else:
                # 使用原始detections对象（包含掩码数据）
                logging.info("根据配置，跟踪时使用掩码数据")
                # 尝试通过统一接口update进行更新，该方法会路由到合适的内部方法
                logging.info("通过update方法初始化跟踪器")
                self.tracker.update(frame=frame, detections=initial_detections)

            # Tracker might immediately have tracks after initialization (some trackers behave this way)
            # Update internal state after initialization
            if hasattr(self.tracker, 'detections'):
                self.tracked_detections = self.tracker.detections
            else:
                logging.warning(
                    "Tracker没有detections属性，尝试使用update_tracks获取跟踪结果")
                try:
                    self.tracked_detections = self.tracker.update_tracks(frame)
                except Exception as e:
                    logging.warning(f"尝试使用update_tracks获取跟踪结果失败: {e}")
                    self.tracked_detections = sv.Detections.empty()

            if self.tracked_detections is None:
                self.tracked_detections = sv.Detections.empty()

            logging.info(
                f"Tracker initialized. Current tracks: {len(self.tracked_detections)}")
            self.is_initialized = True
            logging.info("--- 结束执行 _initialize_tracker ---")
            return True
        except Exception as e:
            logging.exception(f"Error during tracker initialization: {e}")
            self.is_initialized = False
            return False

    def initialize_with_points(self, frame: np.ndarray, point_coords: list, point_labels: list) -> bool:
        """Initializes tracking using point prompts via the SegmentationModule."""
        logging.info("Initializing tracking with points.")
        # 1. Get initial mask using SAM based on points
        # Ensure image is set for segmentation
        if not self.segmentation_module.image_features_set:
            logging.warning(
                "Seg Module image not set. Setting image for point init.")
            if not self.segmentation_module.set_image(frame):
                logging.error(
                    "Failed to set image in SegmentationModule. Cannot init with points.")
                return False

        initial_detections = self.segmentation_module.segment_with_points(
            point_coords, point_labels)

        # 2. Initialize the tracker with the resulting mask
        return self._initialize_tracker(frame, initial_detections)

    def initialize_with_box(self, frame: np.ndarray, box_xyxy: list) -> bool:
        """Initializes tracking using a box prompt via the SegmentationModule."""
        logging.info("Initializing tracking with box.")
        # 1. Get initial mask using SAM based on the box
        # Ensure image is set for segmentation
        if not self.segmentation_module.image_features_set:
            logging.warning(
                "Seg Module image not set. Setting image for box init.")
            if not self.segmentation_module.set_image(frame):
                logging.error(
                    "Failed to set image in SegmentationModule. Cannot init with box.")
                return False

        initial_detections = self.segmentation_module.segment_with_box(
            box_xyxy)

        # 2. Initialize the tracker with the resulting mask
        return self._initialize_tracker(frame, initial_detections)

    def initialize_with_text(self, frame: np.ndarray, prompt: str) -> bool:
        """DEPRECATED: Use initialize_with_detections after getting boxes from text."""
        logging.warning(
            "initialize_with_text is deprecated. Use segment_with_text then initialize_with_detections.")
        # This method should ideally not be called directly anymore from MainWindow
        # MainWindow should call segment_with_text first.

        # Ensure image is set for segmentation (both GDino and SAM)
        if not self.segmentation_module.image_features_set:
            logging.warning(
                "Seg Module image not set. Setting image for text init.")
            if not self.segmentation_module.set_image(frame):
                logging.error(
                    "Failed to set image in SegmentationModule. Cannot init with text.")
                return False

        gdino_detections = self.segmentation_module.segment_with_text(prompt)
        if gdino_detections is not None and len(gdino_detections) > 0:
            return self.initialize_with_detections(frame, gdino_detections)
        return False

    def initialize_with_detections(self, frame: np.ndarray, gdino_detections: sv.Detections) -> bool:
        """
        Initializes tracking using bounding box detections (typically from GroundingDINO).
        It uses the SegmentationModule (SAM) to get masks for these boxes before passing to the tracker.

        Args:
            frame (np.ndarray): The current video frame.
            gdino_detections (sv.Detections): Detections containing bounding boxes (xyxy).

        Returns:
            bool: True if tracking was successfully initialized with at least one object, False otherwise.
        """
        logging.info(
            f"Initializing tracking with {len(gdino_detections)} bounding box detections from text prompt.")
        if frame is None:
            logging.error(
                "Initialization with detections failed: Frame is None.")
            return False
        if gdino_detections is None or len(gdino_detections) == 0:
            logging.warning(
                "Initialization with detections skipped: No bounding boxes provided.")
            return False
        if self.tracker is None:
            logging.error("Cannot initialize: Tracker is not available.")
            return False

        # Ensure the segmentation module has the current image set
        # (MainWindow should have called set_image before segmentation)
        if not self.segmentation_module.image_features_set:
            logging.warning(
                "Segmentation module image features not set. Attempting to set image now.")
            if not self.segmentation_module.set_image(frame):
                logging.error(
                    "Failed to set image in segmentation module. Cannot initialize tracking from text.")
                return False

        # Get masks from SAM for each bounding box detection
        successful_sam_detections = []
        for i in range(len(gdino_detections)):
            # Check if tracker ID limit would be exceeded
            # Current active tracks + potential successful SAM detections so far + 1 (for this one)
            if len(self.tracker.active_tracks) + len(successful_sam_detections) >= self.tracker.max_object_num:
                logging.warning(
                    f"Tracker max object limit ({self.tracker.max_object_num}) reached during SAM mask generation. Skipping remaining detections.")
                break

            box = gdino_detections.xyxy[i]
            logging.debug(f"Getting SAM mask for box: {box}")
            sam_detection = self.segmentation_module.segment_with_box(box)

            if sam_detection is not None and len(sam_detection) > 0:
                # Check mask area against threshold from segtracker_args
                if sam_detection.mask is not None and np.sum(sam_detection.mask) < self.min_area:
                    logging.warning(
                        f"Skipping SAM mask for box {box} due to small area ({np.sum(sam_detection.mask)} < {self.min_area}).")
                    continue

                # Optionally, copy relevant data from gdino_detections (like text prompt)
                # Copy data from the corresponding GDino detection
                # Ensure sam_detection.data exists or initialize it
                if not hasattr(sam_detection, 'data') or sam_detection.data is None:
                    sam_detection.data = {}
                # Merge data, preferring existing SAM data if keys conflict (though unlikely here)
                # Ensure gdino data isn't None
                sam_detection.data.update(gdino_detections[i].data or {})

                successful_sam_detections.append(sam_detection)
            else:
                logging.warning(
                    f"SAM failed to generate a mask for the box {box} provided by text detection. Skipping this object.")

        if not successful_sam_detections:
            logging.error(
                "SAM failed to generate usable masks for any of the provided bounding boxes. Cannot initialize tracker.")
            return False

        # Merge all successful SAM detections (each with a mask) into one sv.Detections object
        # Need to handle merging if detections have different data fields properly
        # For now, assume sv.Detections.merge works or handle simple case
        if len(successful_sam_detections) == 1:
            final_detections = successful_sam_detections[0]
        else:
            try:
                # merge might fail if .data dictionaries have conflicting keys or structures
                final_detections = sv.merge(successful_sam_detections)
            except Exception as merge_e:
                logging.warning(
                    f"Could not merge SAM detections due to data conflict: {merge_e}. Using only the first detection.")
                # Fallback: Use only the first successful detection
                if successful_sam_detections:  # Should always be true here
                    final_detections = successful_sam_detections[0]
                else:  # Should not happen based on check above
                    return False

        # Initialize the underlying tracker with the detections containing masks
        logging.info(
            f"Proceeding to initialize tracker with {len(final_detections)} objects segmented by SAM from text prompt boxes.")
        return self._initialize_tracker(frame, final_detections)

    def process_frame(self, frame_bgr: np.ndarray) -> sv.Detections:
        """
        Processes a frame through the tracker and returns the current tracked objects.

        Args:
            frame_bgr (np.ndarray): The BGR frame to process (from cv2.VideoCapture)

        Returns:
            sv.Detections: Current tracked objects
        """
        if frame_bgr is None:
            logging.error("Cannot process None frame in tracking module.")
            return sv.Detections.empty()

        self.frame_counter += 1
        # 更详细的条件检查日志
        logging.info(
            f"【调试】处理帧 #{self.frame_counter}, sam_gap={self.sam_gap}, 取模={self.frame_counter % self.sam_gap}, 初始化状态={self.is_initialized}")

        # 更详细地记录周期性更新的条件
        should_update_sam = self.is_initialized and self.frame_counter % self.sam_gap == 0
        logging.info(f"【调试】是否应该执行周期性SAM更新: {should_update_sam}")

        if should_update_sam:
            # 记录当前跟踪器状态
            if hasattr(self.tracker, 'detections'):
                current_tracks = self.tracker.detections
                logging.info(
                    f"【调试】当前跟踪数量: {len(current_tracks) if current_tracks is not None else 0}")
                if current_tracks is not None and len(current_tracks) > 0:
                    logging.info(f"【调试】跟踪ID列表: {current_tracks.tracker_id}")
                else:
                    logging.warning("【调试】跟踪器内部detections存在但为空或无效")
            else:
                logging.warning("【调试】跟踪器没有detections属性")

        try:
            # --- AUTOMATIC DETECTION SECTION ---
            # Check if we should attempt auto-detection of objects
            # Skip if tracker already initialized OR if temporarily disabled by UI interaction OR if initial attempt already made
            if self.auto_add_new_targets and not self.is_initialized and not self.initial_auto_detect_attempted and not self.auto_detect_temporarily_disabled and (self.frame_counter % self.sam_gap == 0):
                logging.info("首次自动检测条件满足，尝试进行首次自动检测...")  # 增加日志
                # Check if segmentation module is ready
                if not self.segmentation_module.image_features_set:
                    if not self.segmentation_module.set_image(frame_bgr):
                        logging.warning(
                            "Failed to set image for auto-detection check. Will try again later.")
                    else:
                        logging.debug("Image set for auto-detection check.")

                # Attempt auto-detection using text prompt (GroundingDINO)
                auto_detect_success = self._detect_and_initialize_targets(
                    frame_bgr)

                # 标记已尝试过首次自动检测，无论成功与否
                self.initial_auto_detect_attempted = True
                logging.info(f"首次自动检测尝试完成。 成功: {auto_detect_success}")

                if auto_detect_success:
                    logging.info(
                        f"Auto-detection initialized tracking with prompt '{self.auto_detect_prompt}'")
                # else:
                #     logging.debug("Auto-detection found no targets or failed.") # 日志已在_detect_and_initialize_targets内部记录

            # --- MAIN TRACKING SECTION ---
            if self.is_initialized and self.tracker is not None:
                # If initialized, update tracker with new frame
                try:
                    # --- 周期性SAM更新 ---
                    if self.frame_counter % self.sam_gap == 0:
                        logging.info(
                            f"【调试】执行周期性SAM更新 (每{self.sam_gap}帧): frame_counter={self.frame_counter}")
                        try:
                            # 获取当前跟踪结果
                            current_tracks = self.tracker.detections
                            logging.info(
                                f"【调试】当前跟踪数量: {len(current_tracks) if current_tracks is not None else 0}")

                            # 检查segmentation_module是否可用
                            if not hasattr(self, 'segmentation_module') or self.segmentation_module is None:
                                logging.error(
                                    "【调试】segmentation_module不可用，无法执行SAM更新")
                            else:
                                logging.info(
                                    "【调试】segmentation_module可用，准备执行SAM更新")

                            if current_tracks is not None and len(current_tracks) > 0:
                                # 确保SAM模型已设置当前图像
                                if not self.segmentation_module.image_features_set:
                                    set_image_success = self.segmentation_module.set_image(
                                        frame_bgr)
                                    logging.info(
                                        f"【调试】设置图像结果: {set_image_success}")
                                    if not set_image_success:
                                        logging.warning(
                                            "【调试】周期性更新时无法设置图像，跳过SAM更新")
                                else:
                                    logging.info("【调试】图像已设置，可以直接使用")

                                # 添加目标可见性跟踪
                                visible_tracks = {}
                                for i, track_id in enumerate(current_tracks.tracker_id):
                                    # 检查掩码或边界框是否有效
                                    if self._is_detection_valid(current_tracks, i):
                                        visible_tracks[track_id] = True
                                        self.last_seen_frame[track_id] = self.frame_counter

                                # 为每个可见跟踪对象获取当前边界框并更新掩码
                                updated_count = 0
                                for i, track_id in enumerate(current_tracks.tracker_id):
                                    if i >= len(current_tracks.xyxy):
                                        logging.warning(
                                            f"【调试】跟踪ID {track_id} 缺少对应的边界框，跳过更新")
                                        continue

                                    # 只对可见目标进行SAM更新
                                    if track_id in visible_tracks:
                                        # 获取上一帧的信息
                                        previous_box = self.tracker.get_track_previous_box(
                                            track_id)
                                        previous_mask = self.tracker.get_track_previous_mask(
                                            track_id)

                                        # 使用IoU判断是否需要SAM更新
                                        if self._should_update_with_sam(current_tracks.xyxy[i], previous_box, previous_mask):
                                            # 使用当前边界框请求SAM更新掩码
                                            logging.info(
                                                f"对跟踪ID {track_id} 执行SAM更新，边界框: {current_tracks.xyxy[i]}")
                                            try:
                                                updated_mask = self.segmentation_module.segment_with_box(
                                                    current_tracks.xyxy[i])

                                                if updated_mask is not None and len(updated_mask) > 0:
                                                    # 更详细地检查掩码数据
                                                    if hasattr(updated_mask, 'mask') and updated_mask.mask is not None:
                                                        mask_shape = updated_mask.mask.shape
                                                        non_zero_pixels = np.sum(
                                                            updated_mask.mask)
                                                        logging.info(
                                                            f"【调试】SAM生成的掩码形状: {mask_shape}, 非零像素数: {non_zero_pixels}")

                                                        # 使用modify_track更新该对象的掩码
                                                        logging.info(
                                                            f"【调试】SAM成功生成掩码，调用modify_track更新ID {track_id}")
                                                        modify_success = self.tracker.modify_track(
                                                            track_id, updated_mask.mask[0], frame_bgr)
                                                        logging.info(
                                                            f"【调试】modify_track结果: {modify_success}")
                                                        if modify_success:
                                                            updated_count += 1
                                                    else:
                                                        logging.warning(
                                                            f"【调试】SAM生成的detections对象没有有效的mask属性")
                                                else:
                                                    logging.warning(
                                                        f"【调试】SAM未能为跟踪ID {track_id} 生成有效掩码")
                                            except Exception as e:
                                                logging.exception(
                                                    f"为跟踪ID {track_id} 更新掩码时出错: {e}")
                                    else:
                                        # 对于不可见目标，跳过SAM更新，保持最后有效状态
                                        logging.info(
                                            f"跟踪ID {track_id} 当前不可见，跳过SAM更新")

                                # 记录更新数量
                                logging.info(
                                    f"【调试】成功使用SAM更新了 {updated_count}/{len(current_tracks)} 个跟踪对象")

                                # 更新后立即获取跟踪结果
                                updated_results = self.tracker.update_tracks(
                                    frame_bgr)
                                logging.info(
                                    f"【调试】SAM周期性更新后跟踪结果数: {len(updated_results)}")
                            else:
                                logging.warning("【调试】没有活动的跟踪对象，跳过周期性SAM更新")
                        except Exception as e:
                            logging.exception(f"【调试】执行周期性SAM更新时发生错误: {e}")

                    # Update tracker with current frame - use update_tracks instead of track
                    tracked_detections = self.tracker.update_tracks(frame_bgr)

                    # Update last seen frame for each active track
                    if tracked_detections is not None and len(tracked_detections) > 0:
                        for tid in tracked_detections.tracker_id:
                            self.last_seen_frame[tid] = self.frame_counter

                        # Clear any objects that haven't been seen for lost_track_threshold frames
                        self._handle_lost_tracks()

                        # Store latest tracking results
                        self.last_known_detections = tracked_detections
                        return tracked_detections
                    else:
                        logging.debug("No detections returned from tracker.")
                        return sv.Detections.empty()

                except Exception as e:
                    logging.error(f"Error during tracking update: {e}")
                    return sv.Detections.empty()
            else:
                # If not initialized, return empty detections
                logging.info(
                    f"【调试】跟踪器未初始化或不可用：is_initialized={self.is_initialized}, tracker为None={self.tracker is None}")
                return sv.Detections.empty()

        except Exception as e:
            logging.exception(f"Unexpected error in process_frame: {e}")
            return sv.Detections.empty()

    def _detect_and_initialize_targets(self, frame_bgr: np.ndarray) -> bool:
        """
        Uses specified method (e.g., GroundingDINO with auto_detect_prompt) to find potential targets and 
        initializes the tracker with them if it hasn't been initialized yet.

        Args:
            frame_bgr (np.ndarray): The current video frame.

        Returns:
            bool: True if initialization was successful, False otherwise.
        """
        if self.is_initialized:
            logging.debug(
                "Skipping auto-detection: Tracker already initialized.")
            return False  # Already initialized

        if self.tracker is None:
            logging.error("Cannot auto-detect: Tracker not available.")
            return False

        # --- Use GroundingDINO for targeted auto-detection ---
        if hasattr(self.segmentation_module, 'gdino_model_instance') and self.segmentation_module.gdino_model_instance:
            logging.debug(
                f"Attempting auto-detection using GroundingDINO (prompt: '{self.auto_detect_prompt}')")
            # Ensure image is set in segmentation module (SAM needs it later)
            if not self.segmentation_module.image_features_set:
                logging.debug("Setting image for auto-detection.")
                if not self.segmentation_module.set_image(frame_bgr):
                    logging.error("Failed to set image for auto-detection.")
                    return False

            # Detect objects using auto_detect_prompt
            gdino_detections = self.segmentation_module.segment_with_text(
                self.auto_detect_prompt)

            if gdino_detections is not None and len(gdino_detections) > 0:
                logging.info(
                    f"Auto-detected {len(gdino_detections)} instances of '{self.auto_detect_prompt}'. Initializing tracking.")
                # initialize_with_detections handles getting SAM masks and calling _initialize_tracker
                return self.initialize_with_detections(frame_bgr, gdino_detections)
            else:
                logging.debug(
                    f"Auto-detection with prompt '{self.auto_detect_prompt}' found no objects.")
                return False  # No objects found to initialize
        else:
            logging.warning(
                "GroundingDINO model not available for targeted auto-detection. Auto-init disabled.")
            return False  # Disable auto-init if GDINO is not present

    def _handle_lost_tracks(self):
        """处理丢失的跟踪目标，增加更可靠的判断逻辑"""
        if not self.last_seen_frame:  # 空字典，没有跟踪
            return

        if self.tracker is None:
            return

        lost_ids = []
        # 使用帧阈值的副本，防止修改原始字典
        for tracker_id in list(self.last_seen_frame.keys()):
            # 检查跟踪器内部是否已移除此ID
            if tracker_id not in self.tracker.active_tracks:
                lost_ids.append(tracker_id)
                continue  # 已在内部移除，只需清理last_seen

            # 计算失活帧数
            frames_since_last_seen = self.frame_counter - \
                self.last_seen_frame[tracker_id]

            # 仅当超过阈值很多(1.5倍)时才考虑真正丢失
            # 这给予目标更多机会重现
            if frames_since_last_seen > int(self.lost_track_threshold * 1.5):
                lost_ids.append(tracker_id)

        if lost_ids:
            logging.info(
                f"目标ID {lost_ids} 已超过{self.lost_track_threshold*1.5}帧未见，标记为丢失")
            # 更新内部状态
            for tracker_id in lost_ids:
                if tracker_id in self.last_seen_frame:
                    del self.last_seen_frame[tracker_id]

                # 仅对内部仍然活跃的ID通知跟踪器
                if tracker_id in self.tracker.active_tracks:
                    try:
                        self.tracker.remove_tracks([tracker_id])
                    except Exception as e:
                        logging.warning(f"移除跟踪ID {tracker_id} 时出错: {e}")

            # 在所有ID移除后重新检查初始化状态
            self.is_initialized = self.tracker.is_initialized

    def reset(self):
        """Resets the state of the tracking module and the underlying tracker."""
        logging.info("Resetting TrackingModule state.")
        if self.tracker:
            self.tracker.reset()
            self.segmentation_module.reset()
            self.frame_counter = 0
            self.last_known_detections = sv.Detections.empty()
            self.is_initialized = False  # Ensure this is reset
            self.last_seen_frame = {}  # Clear lost track state
            self.initial_auto_detect_attempted = False  # 重置首次尝试标志

    # --- New Method for Modifying Track ---
    def modify_tracker(self, tracker_id: int, new_mask: np.ndarray, frame_bgr: np.ndarray) -> bool:
        """ 
        Modifies an existing track using a new segmentation mask.
        Delegates the actual modification to the underlying tracker instance.

        Args:
            tracker_id (int): The ID of the track to modify.
            new_mask (np.ndarray): The new segmentation mask (H, W) for the object.
            frame_bgr (np.ndarray): The current frame associated with the new mask.

        Returns:
            bool: True if modification was attempted (actual success depends on tracker implementation), False otherwise.
        """
        if self.tracker is None:
            logging.error(
                f"Cannot modify track {tracker_id}: Tracker object is not available.")
            return False

        if not self.is_initialized:
            logging.warning(
                f"Cannot modify track {tracker_id}: Tracker is not initialized.")
            return False

        if new_mask is None or new_mask.ndim != 2:
            logging.error(
                f"Cannot modify track {tracker_id}: Invalid new mask provided.")
            return False
        # Also check frame
        if frame_bgr is None:
            logging.error(
                f"Cannot modify track {tracker_id}: Invalid frame provided.")
            return False

        # Check if the tracker instance supports modification
        if not hasattr(self.tracker, 'modify_track'):
            logging.error(
                f"Cannot modify track {tracker_id}: Underlying tracker does not support 'modify_track' method.")
            return False

        try:
            logging.info(f"Requesting modification for track ID: {tracker_id}")
            # We might need the current frame as well, depending on the tracker's modify implementation
            # If so, MainWindow would need to pass self.current_frame here.
            # Assuming modify_track only needs id and mask for now.
            # ----> Correction: Pass frame_bgr to the underlying tracker method <----
            success = self.tracker.modify_track(
                tracker_id, new_mask, frame_bgr)
            if success:
                logging.info(
                    f"Modification request sent to tracker for ID: {tracker_id}")
                # Reset last seen counter for this track?
                self.last_seen_frame[tracker_id] = self.frame_counter
            else:
                logging.warning(
                    f"Underlying tracker failed to modify track ID: {tracker_id}")
            return success  # Return the result from the tracker's method

        except Exception as e:
            logging.exception(
                f"Error occurred while attempting to modify track {tracker_id}: {e}")
            return False

    def _check_and_add_new_objects(self, frame_bgr: np.ndarray) -> sv.Detections:
        """
        Checks for new objects in the frame and adds them to the tracker if they meet the criteria.

        Args:
            frame_bgr (np.ndarray): The current video frame.

        Returns:
            sv.Detections: Detections of newly added objects, or None if no new objects were added.
        """
        if not self.auto_add_new_targets:
            return None

        # Only run detection every sam_gap frames
        if self.frame_counter % self.sam_gap == 0:
            logging.debug("Running auto-detection for new targets...")
            try:
                # Use the configurable prompt
                detections = self.segmentation_module.predict_text(
                    frame_bgr, self.auto_detect_prompt)

                if detections and hasattr(detections, 'mask') and len(detections.mask) > 0:
                    # Filter detections based on min_area
                    valid_indices = detections.area >= self.min_area
                    new_detections = detections[valid_indices]

                    # Check against existing tracks to avoid duplicates (IoU check)
                    if self.last_known_detections and hasattr(self.last_known_detections, 'mask') and len(self.last_known_detections.mask) > 0:
                        # Compare new detections with last known detections
                        iou_matrix = sv.mask_iou(
                            new_detections.mask, self.last_known_detections.mask)
                        # Find detections with low IoU to all existing tracks
                        max_iou_per_new_detection = np.max(
                            iou_matrix, axis=1) if iou_matrix.size > 0 else np.zeros(len(new_detections))
                        truly_new_indices = max_iou_per_new_detection < self.min_new_obj_iou
                        detections_to_add = new_detections[truly_new_indices]
                    else:
                        # No existing tracks, all valid detections are new
                        detections_to_add = new_detections

                    if len(detections_to_add) > 0:
                        logging.info(
                            f"Auto-detected {len(detections_to_add)} new target(s) matching '{self.auto_detect_prompt}'.")
                        # Pass the frame along with detections for initialization
                        self._initialize_tracker(detections_to_add, frame_bgr)
                        # Update last known to include the newly added ones immediately
                        # This might need adjustment if _initialize_tracker updates it.
                        # Update state after successful initialization
                        if self.tracker.is_initialized:
                            self.is_initialized = True
                            # Refresh last_known_detections to include newly added ones
                            # This assumes process_frame will update it correctly next cycle
                            # Or we could merge them here if necessary
                        return detections_to_add  # Indicate new targets were added
                else:
                    logging.debug("Auto-detection found no targets.")

            except Exception as e:
                logging.error(
                    f"Error during auto-detection: {e}", exc_info=True)
                # Optionally, disable auto-detection after repeated errors
                # self.auto_add_new_targets = False
        return None  # No new targets added this frame

    def _is_detection_valid(self, detections: sv.Detections, index: int) -> bool:
        """
        Checks if a detection is valid based on its mask and bounding box.

        Args:
            detections (sv.Detections): The detections object containing the detection.
            index (int): The index of the detection in the detections object.

        Returns:
            bool: True if the detection is valid, False otherwise.
        """
        if index >= len(detections.xyxy):
            return False

        box = detections.xyxy[index]
        if box is None or len(box) != 4:
            return False

        h, w = detections.frame.shape[:2]
        if box[0] < 0 or box[1] < 0 or box[2] >= w or box[3] >= h:
            return False

        box_w, box_h = box[2] - box[0], box[3] - box[1]
        if box_w < 10 or box_h < 10:
            return False

        return True

    def _is_box_reliable_for_sam_update(self, box, frame_bgr=None):
        """检查边界框是否可靠用于SAM更新"""
        if box is None or len(box) != 4:
            return False

        # 获取图像尺寸
        if frame_bgr is not None:
            h, w = frame_bgr.shape[:2]
        else:
            # 假设一个合理的默认值，或者从配置中获取
            h, w = 1080, 1920

        # 检查边界框是否在图像范围内
        if box[0] < 0 or box[1] < 0 or box[2] >= w or box[3] >= h:
            return False

        # 检查边界框大小
        box_w, box_h = box[2] - box[0], box[3] - box[1]
        if box_w < 10 or box_h < 10:
            return False

        return True

    def _should_update_with_sam(self, current_box, previous_box, previous_mask):
        """判断是否应该使用SAM更新掩码"""
        # 首先检查边界框的有效性
        if not self._is_box_reliable_for_sam_update(current_box):
            return False

        # 如果有上一帧的边界框，计算IoU
        if previous_box is not None:
            box_iou_val = box_iou(current_box, previous_box)

            # 如果IoU太低，说明目标可能有大幅运动或被遮挡，此时不进行SAM更新
            if box_iou_val < self.sam_update_min_iou:
                logging.info(
                    f"边界框IoU过低 ({box_iou_val:.3f} < {self.sam_update_min_iou})，保留现有掩码")
                return False

            # 如果IoU太高，说明几乎没有变化，可以跳过SAM更新节省计算
            if box_iou_val > self.sam_update_skip_iou:
                logging.info(
                    f"边界框IoU过高 ({box_iou_val:.3f} > {self.sam_update_skip_iou})，跳过SAM更新")
                return False

        # 通过所有检查，可以进行SAM更新
        return True

    def _detect_reappeared_targets(self, frame_bgr, current_detections):
        """改进的目标重现检测，增加更严格验证避免错误匹配"""
        # 如果没有跟踪目标或当前检测为空，直接返回
        if not hasattr(self.tracker, 'active_tracks') or not self.tracker.active_tracks or len(current_detections) == 0:
            return current_detections

        # 查找可能重现的目标
        lost_but_recent = {}
        for track_id, last_frame in self.last_seen_frame.items():
            # 只考虑真正丢失但最近还在的目标
            if (self.frame_counter - last_frame < self.lost_track_threshold and
                track_id not in current_detections.tracker_id and
                    track_id in self.tracker.active_tracks):
                # 获取该目标的最后状态
                if track_id in self.tracker.active_tracks:
                    lost_but_recent[track_id] = self.tracker.active_tracks[track_id]

        if not lost_but_recent:
            return current_detections

        # 为了安全，创建检测结果的副本
        updated_detections = current_detections.copy()

        # 只处理没有ID的检测
        unidentified_indices = []
        for i in range(len(current_detections)):
            if i < len(current_detections.tracker_id):
                if current_detections.tracker_id[i] is None:
                    unidentified_indices.append(i)

        if not unidentified_indices:
            return current_detections

        # 匹配丢失目标和无ID检测
        matches = []  # (detection_idx, track_id, iou)

        for det_idx in unidentified_indices:
            if det_idx >= len(current_detections.xyxy):
                continue

            current_box = current_detections.xyxy[det_idx]

            # 获取当前检测的掩码（如果有）
            current_mask = None
            if hasattr(current_detections, 'mask') and current_detections.mask is not None:
                if det_idx < len(current_detections.mask):
                    current_mask = current_detections.mask[det_idx]

            for track_id, track_info in lost_but_recent.items():
                # 获取丢失目标的最后状态
                last_box = None
                last_mask = None

                if 'bbox' in track_info:
                    last_box = track_info['bbox']

                if 'mask' in track_info:
                    last_mask = track_info['mask']

                # 计算IoU
                iou_val = 0
                if current_mask is not None and last_mask is not None:
                    # 优先使用掩码IoU
                    iou_val = mask_iou(current_mask, last_mask)
                    logging.debug(f"掩码IoU({det_idx}, {track_id}): {iou_val}")
                elif last_box is not None:
                    # 回退到边界框IoU
                    iou_val = box_iou(current_box, last_box)
                    logging.debug(f"边界框IoU({det_idx}, {track_id}): {iou_val}")

                # 严格的IoU阈值，避免错误匹配
                if iou_val > 0.5:  # 提高阈值避免错误匹配
                    matches.append((det_idx, track_id, iou_val))

        # 按IoU值排序，从高到低
        matches.sort(key=lambda x: x[2], reverse=True)

        # 已匹配的检测和轨迹
        matched_detections = set()
        matched_tracks = set()

        # 贪心匹配，选择IoU最高的配对
        for det_idx, track_id, iou_val in matches:
            if det_idx in matched_detections or track_id in matched_tracks:
                continue

            # 额外验证：检查目标外观特征是否相似（如果有）
            is_valid_match = True
            # TODO: 可以在这里添加更多验证逻辑，如颜色直方图比较

            if is_valid_match:
                # 更新检测的ID
                updated_detections.tracker_id[det_idx] = track_id
                self.last_seen_frame[track_id] = self.frame_counter

                # 标记为已匹配
                matched_detections.add(det_idx)
                matched_tracks.add(track_id)

                logging.info(f"目标ID {track_id} 成功重新匹配，IoU={iou_val:.3f}")

        return updated_detections


# Example usage (assuming necessary imports and dummy classes/configs)
# ... (setup dummy SegmentationModule, dummy Tracker, configs) ...
class DummySegmentationModule:
    """A stub implementation of SegmentationModule for testing."""

    def __init__(self):
        self.image_features_set = False
        self.gdino_model = None
        self.gdino_wrapper = None
        self.gdino_model_instance = None
        self.current_image = None
        self.sam_predictor = None
        self.sam_wrapper = None
        self.sam_automask_generator = None

    def set_image(self, image):
        """Stub implementation of set_image."""
        self.current_image = image
        self.image_features_set = True
        return True

    def segment_with_points(self, point_coords, point_labels, multimask_output=False):
        """Stub implementation of segment_with_points."""
        return sv.Detections.empty()

    def segment_with_box(self, box_xyxy):
        """Stub implementation of segment_with_box."""
        return sv.Detections.empty()

    def segment_with_text(self, text_prompt):
        """Stub implementation of segment_with_text."""
        return sv.Detections.empty()

    def segment_automatically(self, filter_classes=None, **automask_args):
        """Stub implementation of segment_automatically."""
        return sv.Detections.empty()

    def reset(self):
        """Stub implementation of reset."""
        self.image_features_set = False
        self.current_image = None


class DummyTracker:
    """A stub implementation of Tracker for testing."""

    def __init__(self, aot_args):
        self.is_initialized = False
        self.active_tracks = []
        self.max_object_num = 10
        self.last_reliable_masks = {}  # 存储上次可靠的掩码

    def add_new_tracks(self, frame_bgr, detections):
        """添加新的跟踪目标而不重置现有目标"""
        logging.info(f"添加新的跟踪目标，保留现有{len(self.active_tracks)}个目标")

        if not self.is_initialized:
            # 如果跟踪器尚未初始化，使用标准初始化流程
            return self._initialize_tracker(frame_bgr, detections)

        # 获取现有跟踪的掩码和边界框
        existing_boxes = []
        for track_id in self.active_tracks:
            track_info = self.active_tracks[track_id]
            if 'bbox' in track_info:
                existing_boxes.append(track_info['bbox'])

        # 记录要添加的新目标
        new_obj_indices = []

        # 检查每个检测，避免与现有目标重复
        for i in range(len(detections)):
            if i >= len(detections.xyxy):
                continue

            current_box = detections.xyxy[i]

            # 检查与现有目标的重叠
            is_duplicate = False
            for existing_box in existing_boxes:
                if box_iou(current_box, existing_box) > 0.5:  # 使用阈值控制重复判定标准
                    is_duplicate = True
                    break

            if not is_duplicate:
                new_obj_indices.append(i)

        # 为新目标分配ID并更新跟踪状态
        new_ids = []
        for idx in new_obj_indices:
            if len(self.active_tracks) >= self.max_object_num:
                logging.warning(f"已达到最大跟踪目标数({self.max_object_num})，无法添加更多目标")
                break

            # 分配新ID
            new_id = self._get_next_tracker_id()

            # 提取这个检测的相关数据
            detection_data = {
                'bbox': detections.xyxy[idx],
                'last_seen': 0,  # 帧计数器
            }

            # 如果有掩码，也存储掩码
            if hasattr(detections, 'mask') and detections.mask is not None:
                detection_data['mask'] = detections.mask[idx]

            # 添加到活跃跟踪列表
            self.active_tracks[new_id] = detection_data
            new_ids.append(new_id)

            logging.info(f"添加新的跟踪目标，ID: {new_id}")

        # 确保跟踪器标记为已初始化
        self.is_initialized = True if self.active_tracks else False

        return new_ids

    def track(self, frame):
        """Stub implementation of track."""
        return sv.Detections.empty()

    def update_tracks(self, frame, detections):
        """Stub implementation of update_tracks."""
        return []

    def modify_track(self, track_id, mask, frame):
        """Stub implementation of modify_track."""
        # 在更新前保存可靠掩码
        if self._is_mask_reliable(mask):
            self.last_reliable_masks[track_id] = mask.copy()
        return True

    def remove_tracks(self, track_ids):
        """Stub implementation of remove_tracks."""
        pass

    def reset(self):
        """Stub implementation of reset."""
        self.is_initialized = False
        self.active_tracks = []


segmentation = DummySegmentationModule()
tracker = DummyTracker({})  # Dummy tracker instance
config = {
    'sam_gap': 10,
    'auto_add_new_targets': True,
    'lost_track_threshold': 30,
    'min_area': 50,
    'min_new_obj_iou': 0.4,
    'auto_detect_prompt': 'car',  # Example override
    'use_masks_for_tracking': True,  # Example override
    'duplicate_iou_threshold': 0.5,  # Added for the new add_new_tracks method
    'reappear_iou_threshold': 0.7,  # Added for the new detect_reappeared_targets method
    'sam_update_min_iou': 0.3,  # Added for the new _should_update_with_sam method
    'sam_update_skip_iou': 0.8  # Added for the new _should_update_with_sam method
}

tracking_module = TrackingModule(
    segmentation_module=segmentation,
    tracker_instance=tracker,  # Pass the tracker instance
    module_config=config      # Pass the config dictionary
)
print(
    f"TrackingModule initialized. Auto-detect prompt: {tracking_module.auto_detect_prompt}")

# Simulate processing a frame
dummy_frame = np.zeros((100, 100, 3), dtype=np.uint8)
tracking_module.process_frame(dummy_frame)

print("Done.")


def box_iou(box1, box2):
    """计算两个边界框的IoU"""
    # 确保框格式为[x1, y1, x2, y2]
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    # 计算交集面积
    width = max(0, x2 - x1)
    height = max(0, y2 - y1)
    intersection = width * height

    # 计算两个框的面积
    box1_area = (box1[2] - box1[0]) * (box1[3] - box1[1])
    box2_area = (box2[2] - box2[0]) * (box2[3] - box2[1])

    # 计算并集面积
    union = box1_area + box2_area - intersection

    # 防止除以0
    if union == 0:
        return 0

    return intersection / union


def mask_iou(mask1, mask2):
    """计算两个掩码的IoU"""
    # 确保掩码为二值掩码
    mask1_binary = mask1 > 0
    mask2_binary = mask2 > 0

    # 计算交集和并集
    intersection = np.logical_and(mask1_binary, mask2_binary).sum()
    union = np.logical_or(mask1_binary, mask2_binary).sum()

    # 防止除以0
    if union == 0:
        return 0

    return intersection / union
