# Tracker implementation using AOT/DeAOT via aot_tracker
import torch
import numpy as np
import logging
import cv2
import supervision as sv
import os
import sys
from PyQt5.QtCore import QTimer

# 确保 powerGuardV2 和 deot 目录在Python路径中
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(
    current_dir, '../../..'))  # 到达 powerGuardV2 目录

# 添加 powerGuardV2 目录到 sys.path（确保 deot.* 绝对导入能工作）
if project_root not in sys.path:
    sys.path.insert(0, project_root)
    logging.info(f"添加 project_root 路径到 sys.path: {project_root}")

deot_path = os.path.join(project_root, 'deot')
if deot_path not in sys.path:
    sys.path.insert(0, deot_path)
    logging.info(f"添加 deot 路径到 sys.path: {deot_path}")

# 导入AOTTracker（可选依赖）
DEAOT_AVAILABLE = False
AOTTracker = None
get_aot = None

try:
    # 首先尝试直接从 deot 模块导入
    from deot.aot_tracker import get_aot as _get_aot, AOTTracker as _AOTTracker
    AOTTracker = _AOTTracker
    get_aot = _get_aot
    DEAOT_AVAILABLE = True
    logging.info("DeAOT 模块导入成功")
except ImportError as e1:
    logging.warning(f"从 deot.aot_tracker 导入失败: {e1}")
    # 尝试从 tracking__ 导入（备用方案）
    try:
        tracking_deot_path = os.path.join(
            os.path.dirname(current_dir), 'tracking__')
        if tracking_deot_path not in sys.path:
            sys.path.insert(0, tracking_deot_path)
            logging.info(f"添加 tracking__ 路径到 sys.path: {tracking_deot_path}")

        from aot_tracker import get_aot as _get_aot, AOTTracker as _AOTTracker
        AOTTracker = _AOTTracker
        get_aot = _get_aot
        DEAOT_AVAILABLE = True
        logging.info("DeAOT 模块从 tracking__ 导入成功")
    except ImportError as e2:
        logging.warning(f"从 tracking__ 导入也失败: {e2}")
        logging.warning("跟踪器将在有限模式下运行（仅基本跟踪，无AOT支持）")

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')


class Tracker:
    """管理使用DeAOT引擎的对象跟踪。"""

    def __init__(self, aot_args):
        """
        初始化跟踪器。

        Args:
            aot_args (dict): AOT/DeAOT模型配置参数，包含模型路径和GPU等设置。
        """
        # 检查必需参数
        required_keys = ['model_path', 'gpu_id', 'max_obj_num']
        for key in required_keys:
            if key not in aot_args:
                raise ValueError(f"缺少必要的配置参数: {key}")

        # 初始化基本属性
        self.max_object_num = aot_args.get('max_obj_num', 5)
        self.current_tracker_id = 0
        self.frame_count = 0
        self.is_initialized = False
        self.active_tracks = {}
        # 添加detections属性用于存储最新的检测结果
        self.detections = sv.Detections.empty()

        # 跟踪参数
        self.iou_threshold = aot_args.get(
            'iou_threshold', 0.3)  # IoU阈值，用于决定重叠检测和匹配
        self.max_lost_frames = aot_args.get(
            'max_lost_frames', 30)  # 最大丢失帧数，超过此值将删除轨迹

        # GPU设置
        self.gpu_id = aot_args.get('gpu_id', 0)
        if torch.cuda.is_available():
            self.device = f"cuda:{self.gpu_id}"
        else:
            logging.warning("CUDA不可用，降级到CPU。性能可能会受到影响。")
            self.device = "cpu"
            aot_args['gpu_id'] = 0  # AOTTracker期望一个整数GPU ID

        # 初始化AOTTracker（如果可用）
        self.aot_tracker = None
        if not DEAOT_AVAILABLE:
            logging.warning("DeAOT 模块不可用，请检查 deot 目录")
            logging.warning("跟踪器将以有限功能运行（仅基本跟踪，无AOT支持）")
        else:
            try:
                # 初始化AOTTracker
                logging.info(f"使用以下参数初始化AOTTracker: {aot_args}")
                self.aot_tracker = get_aot(aot_args)
                if self.aot_tracker is None:
                    raise ValueError("AOTTracker初始化失败")
                logging.info("AOTTracker初始化成功")
            except Exception as e:
                logging.error(f"初始化AOTTracker时出错: {e}")
                logging.warning("跟踪器将以有限功能运行")

    def _get_next_tracker_id(self):
        """生成新的唯一跟踪ID。"""
        self.current_tracker_id += 1
        return self.current_tracker_id

    def add_new_tracks(self, frame_bgr, detection_results, matched_detection_indices):
        """
        添加新的跟踪目标

        Args:
            frame_bgr: 当前帧图像(BGR格式)
            detection_results: 检测结果
            matched_detection_indices: 已匹配的检测索引列表

        Returns:
            创建的新轨迹ID列表
        """
        if detection_results is None or len(detection_results) == 0:
            return []

        # 过滤与现有轨迹重叠的新检测
        filtered_detections, unmatched_det_indices = self._filter_new_detections(
            detection_results, matched_detection_indices
        )

        if len(filtered_detections) == 0:
            logging.debug("没有新的有效检测需要创建轨迹")
            return []

        # 创建新轨迹
        added_track_ids = self._add_new_tracks_impl(
            frame_bgr, filtered_detections)

        # 更新轨迹状态
        if added_track_ids:
            logging.debug(
                f"创建了 {len(added_track_ids)} 条新轨迹: {added_track_ids}")

            # 更新跟踪状态
            self._update_after_adding_tracks(
                frame_bgr,
                detection_results,
                matched_detection_indices,
                unmatched_det_indices,
                added_track_ids
            )

        return added_track_ids

    def _add_new_tracks_impl(self, frame, filtered_detections):
        """添加新的跟踪目标实现

        Args:
            frame: 当前帧图像
            filtered_detections: 过滤后的新检测结果

        Returns:
            新添加的跟踪ID列表
        """
        if filtered_detections is None or len(filtered_detections.xyxy) == 0:
            return []

        added_track_ids = []

        for i, bbox in enumerate(filtered_detections.xyxy):
            # 创建新的跟踪ID
            new_id = self._get_next_tracker_id()
            added_track_ids.append(new_id)

            # 获取掩码数据（如果有）
            mask = None
            if hasattr(filtered_detections, 'mask') and filtered_detections.mask is not None:
                if i < len(filtered_detections.mask):
                    if filtered_detections.mask.ndim == 3:  # 3D掩码 [n, h, w]
                        mask = filtered_detections.mask[i].copy()
                    # 4D掩码 [n, 1, h, w]
                    elif filtered_detections.mask.ndim == 4 and filtered_detections.mask.shape[1] == 1:
                        mask = filtered_detections.mask[i, 0].copy()

            # 获取置信度（如果有）
            confidence = None
            if hasattr(filtered_detections, 'confidence') and filtered_detections.confidence is not None:
                if i < len(filtered_detections.confidence):
                    confidence = filtered_detections.confidence[i]

            # 获取类别ID（如果有）
            class_id = None
            if hasattr(filtered_detections, 'class_id') and filtered_detections.class_id is not None:
                if i < len(filtered_detections.class_id):
                    class_id = filtered_detections.class_id[i]

            # 创建新的轨迹对象
            new_track = {
                'id': new_id,
                'bbox': bbox.copy(),
                'first_frame': self.frame_count,
                'last_frame': self.frame_count,
                'detection_count': 1,
                'lost_count': 0,
                'confidence': confidence,
                'class_id': class_id,
                'mask': mask
            }

            # 添加到活跃轨迹列表
            self.active_tracks[new_id] = new_track
            added_track_ids.append(new_id)

            logging.debug(f"添加新跟踪ID: {new_id}, 边界框: {bbox}, "
                          f"有掩码: {'是' if mask is not None else '否'}")

        # 根据是否有活动跟踪更新初始化状态
        self.is_initialized = len(self.active_tracks) > 0

        return added_track_ids

    def update_tracks(self, frame_bgr, detections):
        """更新跟踪，处理检测结果

        Args:
            frame_bgr: BGR图像
            detections: 检测结果，包含边界框和掩码

        Returns:
            包含更新后检测结果的对象
        """
        self.frame_count += 1
        logging.debug(f"更新跟踪 - 当前帧计数: {self.frame_count}")

        # 如果没有检测结果，仅更新状态
        if not detections or len(detections.xyxy) == 0:
            logging.debug("没有检测结果，跳过更新")
            return detections

        # 如果没有活动的跟踪目标，初始化新的跟踪
        if not self.is_initialized or len(self.active_tracks) == 0:
            logging.info("没有活动的跟踪目标，初始化新的跟踪")
            new_ids = self._add_new_tracks_impl(frame_bgr, detections)
            self._update_after_adding_tracks(
                frame_bgr, detections, [], [], new_ids)
            return detections

        # 主跟踪逻辑
        matched_track_indices = []
        matched_detection_indices = []
        detection_count = len(detections.xyxy)
        h, w = frame_bgr.shape[:2]

        # 检查掩码数据
        has_masks = detections.mask is not None and len(detections.mask) > 0
        logging.debug(f"检测结果中的掩码数据: {'有效' if has_masks else '无效'}, "
                      f"形状: {detections.mask.shape if has_masks else 'N/A'}")

        # 为现有跟踪IDs创建副本
        track_ids = list(self.active_tracks.keys())

        # 为每个已存在的跟踪寻找最佳匹配的检测
        for track_id in track_ids:
            if track_id in self.active_tracks:  # 确保跟踪目标仍然存在
                track = self.active_tracks[track_id]
                best_match_idx = -1
                best_iou = self.iou_threshold
                track_bbox = track['bbox']

                # 计算与所有未匹配检测的IoU
                for i in range(detection_count):
                    if i not in matched_detection_indices:
                        detection_bbox = detections.xyxy[i].tolist() if hasattr(
                            detections.xyxy[i], 'tolist') else detections.xyxy[i]

                        # 计算IoU
                        iou = self._compute_bbox_iou(
                            track_bbox, detection_bbox)

                        # 如果IoU大于阈值且优于之前的最佳匹配，则更新
                        if iou > best_iou:
                            best_iou = iou
                            best_match_idx = i

                # 如果找到匹配，更新跟踪
                if best_match_idx != -1:
                    matched_track_indices.append(track_id)
                    matched_detection_indices.append(best_match_idx)

                    # 更新边界框
                    detection_bbox = detections.xyxy[best_match_idx].tolist() if hasattr(
                        detections.xyxy[best_match_idx], 'tolist') else detections.xyxy[best_match_idx]
                    self.active_tracks[track_id]['bbox'] = detection_bbox
                    self.active_tracks[track_id]['last_frame'] = self.frame_count
                    self.active_tracks[track_id]['detection_count'] += 1
                    self.active_tracks[track_id]['lost_count'] = 0

                    # 更新掩码（如果存在）
                    if has_masks and best_match_idx < len(detections.mask):
                        try:
                            mask = detections.mask[best_match_idx]
                            # 确保掩码是有效的NumPy数组
                            if isinstance(mask, np.ndarray):
                                # 处理不同维度的掩码情况
                                if mask.ndim == 2:
                                    # 二维掩码 - 直接使用
                                    self.active_tracks[track_id]['mask'] = mask.copy(
                                    )
                                elif mask.ndim == 3 and mask.shape[0] == 1:
                                    # 三维掩码但第一维为1 - 取第一个通道
                                    self.active_tracks[track_id]['mask'] = mask[0].copy(
                                    )
                                elif mask.ndim == 4 and mask.shape[1] == 1:
                                    # 四维掩码 [n, 1, h, w]
                                    self.active_tracks[track_id]['mask'] = mask[0, 0].copy(
                                    )
                                else:
                                    # 保留现有掩码，日志记录问题
                                    logging.warning(
                                        f"ID {track_id} 的新掩码维度异常: {mask.shape}，保留现有掩码")

                                # 验证掩码是否有非零像素
                                non_zero_pixels = np.sum(
                                    self.active_tracks[track_id]['mask'] > 0)
                                if non_zero_pixels == 0:
                                    logging.warning(
                                        f"ID {track_id} 的更新掩码没有非零像素，保留现有掩码或创建新掩码")
                                    # 如果现有掩码有效，保留它，否则从边界框创建新掩码
                                    if 'mask' in self.active_tracks[track_id] and np.sum(self.active_tracks[track_id]['mask'] > 0) > 0:
                                        logging.debug(f"保留ID {track_id} 的现有掩码")
                                    else:
                                        x1, y1, x2, y2 = [
                                            int(coord) for coord in detection_bbox]
                                        temp_mask = np.zeros(
                                            (h, w), dtype=np.uint8)
                                        cv2.rectangle(
                                            temp_mask, (x1, y1), (x2, y2), 255, -1)
                                        self.active_tracks[track_id]['mask'] = temp_mask
                                        logging.debug(
                                            f"为ID {track_id} 创建边界框掩码")
                                else:
                                    logging.debug(
                                        f"为ID {track_id} 更新掩码，非零像素: {non_zero_pixels}")
                            else:
                                logging.warning(
                                    f"ID {track_id} 的新掩码类型无效: {type(mask)}，保留现有掩码")
                        except Exception as e:
                            logging.warning(
                                f"处理ID {track_id} 的更新掩码时出错: {e}，保留现有掩码")
                    else:
                        logging.debug(f"没有掩码数据可用于ID {track_id} 的更新，保留现有掩码")

        # 保存匹配的轨迹索引，以便后续方法可以使用
        self.matched_track_indices = matched_track_indices
        self.matched_detection_indices = matched_detection_indices

        # 移除长时间未见的跟踪目标
        self._remove_old_tracks()

        # 添加新的跟踪目标（未匹配的检测）
        if matched_detection_indices:
            # 使用修改后的_filter_new_detections方法处理未匹配的检测
            filtered_detections, unmatched_det_indices = self._filter_new_detections(
                detections, matched_detection_indices)

            if filtered_detections is not None and hasattr(filtered_detections, 'xyxy') and len(filtered_detections.xyxy) > 0:
                # 添加新的跟踪目标
                new_track_ids = self.add_new_tracks(
                    frame_bgr, detections, matched_detection_indices)

                # 更新检测结果中的跟踪ID
                self._update_after_adding_tracks(
                    frame_bgr, detections, matched_detection_indices, unmatched_det_indices, new_track_ids)
        else:
            # 如果没有匹配的检测，所有检测都是新的
            filtered_detections, unmatched_det_indices = self._filter_new_detections(
                detections, [])

            if filtered_detections is not None and hasattr(filtered_detections, 'xyxy') and len(filtered_detections.xyxy) > 0:
                # 添加所有过滤后的检测作为新轨迹
                new_track_ids = self.add_new_tracks(
                    frame_bgr, detections, [])

                # 更新检测结果中的跟踪ID
                self._update_after_adding_tracks(
                    frame_bgr, detections, [], unmatched_det_indices, new_track_ids)

        # 确保检测结果包含跟踪信息
        self._ensure_detections_have_tracks(detections)

        return detections

    def _ensure_detections_have_tracks(self, detections):
        """确保检测结果包含跟踪信息

        Args:
            detections: 检测结果对象
        """
        if detections is None:
            return

        # 添加或更新tracker_id属性
        if not hasattr(detections, 'tracker_id') or detections.tracker_id is None:
            detections.tracker_id = np.array([-1] * len(detections.xyxy))

        # 添加或更新tracks属性
        if not hasattr(detections, 'tracks') or detections.tracks is None:
            detections.tracks = []

        # 更新tracks列表，包含所有活跃跟踪的信息
        detections.tracks = []
        for track_id, track in self.active_tracks.items():
            track_info = {
                'id': track['id'],
                'bbox': track['bbox'],
                'first_frame': track.get('first_frame', self.frame_count),
                'last_frame': track.get('last_frame', self.frame_count),
                'detection_count': track.get('detection_count', 1),
                'lost_count': track.get('lost_count', 0)
            }

            # 添加掩码（如果存在）
            if 'mask' in track and track['mask'] is not None:
                track_info['mask'] = track['mask']

            # 添加置信度和类别信息（如果存在）
            if 'confidence' in track and track['confidence'] is not None:
                track_info['confidence'] = track['confidence']

            if 'class_id' in track and track['class_id'] is not None:
                track_info['class_id'] = track['class_id']

            detections.tracks.append(track_info)

    def remove_tracks(self, tracker_ids_to_remove):
        """
        从跟踪器中移除指定的跟踪。

        Args:
            tracker_ids_to_remove (list[int]): 要移除的跟踪器ID列表。

        Returns:
            bool: 如果成功移除至少一个跟踪，则为True。
        """
        if not tracker_ids_to_remove:
            return False

        if not self.is_initialized:
            logging.warning("尝试从未初始化的跟踪器中移除跟踪。")
            return False

        removed_any = False
        for tid in tracker_ids_to_remove:
            if tid in self.active_tracks:
                del self.active_tracks[tid]
                removed_any = True
                logging.info(f"从内部状态中移除了跟踪ID {tid}")
            else:
                logging.warning(f"尝试移除不存在的跟踪ID: {tid}")

        # 如果成功移除了跟踪，更新detections以移除相应的项
        if removed_any:
            if self.detections is not None and len(self.detections) > 0:
                # 找出要保留的索引
                keep_indices = []
                for i, tid in enumerate(self.detections.tracker_id):
                    if tid not in tracker_ids_to_remove:
                        keep_indices.append(i)

                # 如果还有剩余跟踪，更新detections
                if keep_indices:
                    self.detections = self.detections[keep_indices]
                    logging.info(
                        f"更新detections以反映移除的跟踪，剩余: {len(self.detections)}")
                else:
                    # 如果没有剩余跟踪，创建空detections
                    self.detections = sv.Detections.empty()
                    logging.info("移除所有跟踪，重置detections为空")

        # 如果没有更多的活动跟踪，重置初始化状态
        if not self.active_tracks:
            logging.info("移除了所有跟踪。重置初始化状态。")
            self.is_initialized = False
            if self.aot_tracker is not None:
                self.aot_tracker.restart()  # 重置AOT跟踪器的内部状态
            self.detections = sv.Detections.empty()  # 确保detections也被重置

        return removed_any

    def reset(self):
        """完全重置跟踪器状态。"""
        logging.info("重置跟踪器状态。")
        self.active_tracks = {}
        self.is_initialized = False
        self.current_tracker_id = 0
        self.frame_count = 0
        self.detections = sv.Detections.empty()  # 重置detections属性

        # 重置AOT跟踪器
        if hasattr(self, 'aot_tracker') and self.aot_tracker is not None:
            try:
                self.aot_tracker.restart()
                logging.info("AOT跟踪器状态已重置。")
            except Exception as e:
                logging.exception(f"重置AOT跟踪器时出错: {e}")

    def modify_track(self, track_id, mask, frame_bgr):
        """
        修改现有跟踪的掩码。

        注意：由于AOT/DeAOT架构的限制，修改现有跟踪可能需要重置整个跟踪器状态，
        因此此方法实现仅为了功能完整性，不一定是最优方法。

        Args:
            track_id (int): 要修改的跟踪ID。
            mask (np.ndarray): 该对象的新掩码（布尔值或uint8）。
            frame_bgr (np.ndarray): 当前帧。

        Returns:
            bool: 如果成功修改，则为True。
        """
        if self.aot_tracker is None:
            logging.error("AOT跟踪器不可用，无法修改跟踪")
            return False

        if not self.is_initialized or track_id not in self.active_tracks:
            logging.warning(f"无法修改跟踪ID {track_id}，跟踪器未初始化或ID不存在。")
            return False

        try:
            # 由于AOT/DeAOT的限制，我们需要重置跟踪器并用新掩码重新初始化
            # 保存所有当前跟踪的ID和掩码
            current_tracks = self.update_tracks(frame_bgr)
            if current_tracks is None or current_tracks.mask is None:
                logging.error("无法获取当前跟踪来修改。")
                return False

            # 创建一个新的掩码集合，用更新后的掩码替换目标ID的掩码
            new_masks = []
            new_ids = []

            for i, tid in enumerate(current_tracks.tracker_id):
                if tid == track_id:
                    # 使用新提供的掩码
                    new_masks.append(mask)
                else:
                    # 保留原始掩码
                    new_masks.append(current_tracks.mask[i])
                new_ids.append(tid)

            if not new_masks:
                logging.error(f"未找到ID为{track_id}的跟踪，无法修改。")
                return False

            # 重置跟踪器
            self.reset()

            # 使用新掩码集合重新初始化
            height, width = frame_bgr.shape[:2]
            combined_mask = np.zeros((height, width), dtype=np.int64)

            for i, (new_mask, tid) in enumerate(zip(new_masks, new_ids)):
                combined_mask[new_mask > 0] = tid
                # 确保active_tracks记录已更新
                self.active_tracks[tid] = {'initialized': True}

            # 转换为RGB
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

            # 重新初始化AOT跟踪器（如果可用）
            if self.aot_tracker is not None:
                self.aot_tracker.add_reference_frame(
                    frame_rgb,
                    combined_mask,
                    obj_nums=[len(new_ids)],
                    frame_step=0
                )
            else:
                logging.warning("AOT跟踪器不可用，无法重新初始化参考帧")

            self.is_initialized = True
            self.current_tracker_id = max(new_ids)  # 确保ID不重复

            # 立即更新跟踪结果
            try:
                updated_detections = self.update_tracks(frame_bgr)
                self.detections = updated_detections
                logging.info(
                    f"修改跟踪ID {track_id}后，当前跟踪数量: {len(self.detections)}")
            except Exception as update_e:
                logging.warning(f"修改跟踪后更新失败: {update_e}")

            return True

        except Exception as e:
            logging.exception(f"修改跟踪ID {track_id}时出错: {e}")
            return False

    def update(self, frame=None, detections=None):
        """统一的更新接口，处理三种情况：
        1. 只有frame - 常规跟踪更新
        2. 有frame和detections但未初始化 - 初始化跟踪
        3. 有frame和detections且已初始化 - 使用新检测更新跟踪
        """
        logging.info("调用update方法，更新跟踪状态")

        if self.is_initialized and detections is None:
            # 如果已初始化且没有提供检测结果，使用update_tracks进行更新
            result = self.update_tracks(frame)
            self.detections = result  # 更新内部detections属性
            if result is not None and len(result) > 0:
                logging.info(f"update方法返回{len(result)}个跟踪结果")
            else:
                logging.info("update方法返回空跟踪结果")
            return result
        elif not self.is_initialized and detections is not None:
            # 如果未初始化且提供了检测结果，添加新跟踪
            new_ids = self.add_new_tracks(frame, detections)
            if new_ids:
                # 使用update_tracks获取初始跟踪结果
                result = self.update_tracks(frame)
                self.detections = result  # 更新内部detections属性
                if result is not None and len(result) > 0:
                    logging.info(f"update方法返回{len(result)}个跟踪结果")
                else:
                    logging.info("update方法返回空跟踪结果")
                return result
            return sv.Detections.empty()
        elif self.is_initialized and detections is not None:
            # 如果已初始化且提供了检测结果，使用update_with_detections更新
            result = self.update_with_detections(detections)
            self.detections = result  # 更新内部detections属性
            if result is not None and len(result) > 0:
                logging.info(f"update方法返回{len(result)}个跟踪结果")
            else:
                logging.info("update方法返回空跟踪结果")
            return result
        else:
            # 未初始化且未提供检测结果
            return sv.Detections.empty()

    def update_with_detections(self, detections: sv.Detections) -> sv.Detections:
        """
        ByteTrack兼容方法，用于支持supervision库的ByteTrack接口。
        此方法将被TrackingModule调用，作为update方法的替代。

        Args:
            detections (sv.Detections): 检测结果

        Returns:
            sv.Detections: 更新后的跟踪结果
        """
        logging.info("使用update_with_detections方法更新追踪器")

        if not self.is_initialized:
            self.active_tracks = {}
            for i in range(len(detections)):
                # 为每个检测分配一个新的跟踪器ID
                tracker_id = self._get_next_tracker_id()
                self.active_tracks[tracker_id] = {'initialized': True}

            # 设置跟踪ID
            detections.tracker_id = np.array(
                [list(self.active_tracks.keys())[i] for i in range(len(detections))])
            self.is_initialized = True
            self.detections = detections  # 更新内部detections属性
            return detections
        else:
            # 如果已经初始化，只需返回带有跟踪ID的原始检测结果
            if not hasattr(detections, 'tracker_id') or detections.tracker_id is None:
                # 为所有检测分配现有或新的跟踪器ID
                tracker_ids = []
                for i in range(len(detections)):
                    if i < len(self.active_tracks):
                        # 重用现有ID
                        tracker_id = list(self.active_tracks.keys())[i]
                    else:
                        # 分配新ID
                        tracker_id = self._get_next_tracker_id()
                        self.active_tracks[tracker_id] = {'initialized': True}
                    tracker_ids.append(tracker_id)
                detections.tracker_id = np.array(tracker_ids)

            self.detections = detections  # 更新内部detections属性
            return detections

    def _initialize_tracker(self, frame, detections=None):
        # 现有代码...

        # 增加初始化后的验证步骤
        if self.is_initialized:
            # 立即执行一次跟踪更新以验证跟踪器能返回结果
            test_detections = self.update_tracks(frame)
            if len(test_detections) == 0:
                logging.warning("跟踪器初始化成功，但跟踪测试返回空结果")
                # 强制使用初始化掩码更新一次detections
                initial_detections = self._force_create_initial_detections(
                    frame, detections)
                if initial_detections is not None:
                    self.detections = initial_detections
                    logging.info(f"已强制创建初始跟踪结果({len(initial_detections)}个)")
                    return True
            else:
                logging.info(f"跟踪器初始化验证成功，返回{len(test_detections)}个结果")
                return True
        else:
            logging.error("跟踪器初始化失败")

        return self.is_initialized

    def _force_create_initial_detections(self, frame, detections=None):
        """
        当AOT跟踪器失败时，强制创建初始跟踪对象以确保显示正常。

        Args:
            frame: 当前帧
            detections: 初始检测结果

        Returns:
            sv.Detections: 创建的初始跟踪对象
        """
        logging.info("强制创建初始跟踪结果")

        # 如果没有活动跟踪，无法创建
        if not self.active_tracks:
            logging.warning("没有活动跟踪记录，无法创建初始跟踪结果")
            return None

        try:
            # 从active_tracks中获取ID
            track_ids = list(self.active_tracks.keys())

            # 如果有原始检测结果，使用它们的掩码
            if detections is not None and len(detections) > 0 and hasattr(detections, 'mask') and detections.mask is not None:
                logging.info("使用原始检测掩码创建初始跟踪结果")

                # 确保ID数量与检测结果匹配
                if len(track_ids) > len(detections):
                    track_ids = track_ids[:len(detections)]

                # 提取位置信息和掩码
                masks = detections.mask[:len(track_ids)]

                # 如果有边界框，使用它们
                if hasattr(detections, 'xyxy') and detections.xyxy is not None:
                    xyxy = detections.xyxy[:len(track_ids)]
                else:
                    # 计算边界框
                    xyxy = []
                    for mask in masks:
                        y_indices, x_indices = np.where(mask)
                        if len(y_indices) > 0 and len(x_indices) > 0:
                            x_min, x_max = np.min(x_indices), np.max(x_indices)
                            y_min, y_max = np.min(y_indices), np.max(y_indices)
                            xyxy.append([x_min, y_min, x_max, y_max])
                        else:
                            # 如果掩码为空，使用默认值
                            h, w = frame.shape[:2]
                            xyxy.append([0, 0, w//4, h//4])
                    xyxy = np.array(xyxy)

                # 创建Detections对象
                return sv.Detections(
                    xyxy=xyxy,
                    mask=masks,
                    tracker_id=np.array(track_ids)
                )
            else:
                # 如果没有原始检测结果，创建简单的占位框
                logging.info("没有原始检测掩码，创建占位框")
                h, w = frame.shape[:2]
                xyxy = []
                masks = []

                # 为每个ID创建一个简单的矩形掩码
                for i, tid in enumerate(track_ids):
                    # 创建网格状的占位框
                    cols = min(3, len(track_ids))
                    rows = (len(track_ids) + cols - 1) // cols

                    col = i % cols
                    row = i // cols

                    # 计算框位置
                    x_size = w // (cols * 2)
                    y_size = h // (rows * 2)
                    x_start = (col * 2 + 1) * x_size
                    y_start = (row * 2 + 1) * y_size

                    xyxy.append([x_start, y_start, x_start +
                                x_size, y_start + y_size])

                    # 创建简单掩码
                    mask = np.zeros((h, w), dtype=bool)
                    mask[y_start:y_start+y_size, x_start:x_start+x_size] = True
                    masks.append(mask)

                # 创建Detections对象
                return sv.Detections(
                    xyxy=np.array(xyxy),
                    mask=np.array(masks),
                    tracker_id=np.array(track_ids)
                )

        except Exception as e:
            logging.exception(f"强制创建初始跟踪结果时出错: {e}")
            return None

    def _process_one_frame(self, force_update=False):
        """处理单个视频帧，可选强制更新跟踪结果"""
        if not self.video_processor or not self.video_processor.is_opened():
            return False

        try:
            # 在_process_one_frame开始时
            logging.debug(
                f"处理新帧 #{self.frame_count}, 视频读取器状态: {self.video_processor.isOpened()}")

            # 读取帧
            ret, frame = self.video_processor.read()
            if not ret:
                self.status_bar.showMessage("视频已结束或读取失败")
                self.video_read_timer.stop()
                return False

            # 帧读取后
            logging.debug(f"帧 #{self.frame_count} 读取{'成功' if ret else '失败'}")

            # 处理帧
            self.current_frame = frame.copy()

            # 如果跟踪器已初始化，更新跟踪状态
            if hasattr(self, 'tracking_module') and self.tracking_module and self.tracking_module.is_tracker_initialized():
                if force_update:
                    logging.info("强制更新跟踪状态")
                    # 强制更新跟踪结果
                    if hasattr(self.tracking_module, 'tracker') and self.tracking_module.tracker:
                        try:
                            # 使用当前帧强制更新一次跟踪结果
                            updated_detections = self.tracking_module.tracker.update_tracks(
                                frame)
                            if len(updated_detections) > 0:
                                logging.info(
                                    f"强制更新成功，获取到{len(updated_detections)}个跟踪结果")
                            else:
                                logging.warning("强制更新后仍无跟踪结果")
                        except Exception as e:
                            logging.exception(f"强制更新跟踪状态时出错: {e}")

                # 正常更新
                try:
                    self.tracking_module.update(frame)
                except Exception as e:
                    logging.exception(f"更新跟踪状态时出错: {e}")

            # 更新显示
            self.update_ui()
            return True

        except Exception as e:
            logging.exception(f"处理帧时出错: {e}")
            return False

    def update_ui(self):
        # 检查video_panel是否有效
        if hasattr(self, 'video_panel') and self.video_panel:
            # 强制更新视频面板
            self.video_panel.frame = self.current_frame.copy()
            self.video_panel.has_image = True

            # 使用repaint()而不是update()强制立即重绘
            self.video_panel.repaint()

            # 添加日志以确认更新尝试
            logging.debug(
                f"更新UI，帧形状: {self.current_frame.shape if self.current_frame is not None else 'None'}")

    def video_read_timer_timeout(self):
        """定时器超时处理：读取并处理下一帧"""
        if not self.video_processor or not self.video_processor.is_opened():
            logging.error("定时器触发，但视频处理器无效")
            self.video_read_timer.stop()
            return False

        try:
            success = self._process_one_frame()
            if not success:
                logging.warning("处理帧失败，停止定时器")
                self.video_read_timer.stop()

                # 检查是否到达视频结尾
                current_pos = self.video_processor.get(cv2.CAP_PROP_POS_FRAMES)
                total_frames = self.video_processor.get(
                    cv2.CAP_PROP_FRAME_COUNT)

                if current_pos >= total_frames - 1:
                    logging.info("视频播放完毕")
                    if hasattr(self, 'status_bar'):
                        self.status_bar.showMessage("视频播放完毕")

                    # 更新按钮状态
                    if hasattr(self, 'play_button'):
                        self.play_button.setEnabled(True)
                    if hasattr(self, 'stop_button'):
                        self.stop_button.setEnabled(False)
                else:
                    if hasattr(self, 'status_bar'):
                        self.status_bar.showMessage("视频播放出错，已停止")

                return False

            # 更新帧计数
            self.frame_count += 1
            if self.frame_count % 30 == 0:  # 每30帧记录一次日志
                logging.debug(f"已处理 {self.frame_count} 帧")

            return True

        except Exception as e:
            logging.exception(f"定时器超时处理帧时出错: {e}")
            self.video_read_timer.stop()

            # 更新UI状态
            if hasattr(self, 'status_bar'):
                self.status_bar.showMessage(f"处理视频时出错: {str(e)}")
            if hasattr(self, 'play_button'):
                self.play_button.setEnabled(True)

            return False

    def start_playback(self):
        if self.video_processor and self.video_processor.is_opened():
            fps = self.video_processor.get(cv2.CAP_PROP_FPS)
            if fps <= 0:
                fps = 30  # 默认值

            interval = int(1000 / fps)  # 毫秒
            logging.info(f"启动视频播放，FPS: {fps}, 定时器间隔: {interval}ms")

            self.video_read_timer.start(interval)
            return True
        return False

    def handle_play_button_click(self):
        """处理播放按钮点击事件"""
        try:
            # 确保不在分割模式
            if hasattr(self, 'is_segmenting') and self.is_segmenting:
                logging.info("当前在分割模式，退出分割模式后才能播放")
                self.exit_segmentation_mode()
                return False

            # 状态检查和初始化
            self.initialize_timer()

            # 检查视频处理器状态
            if not self.video_processor or not self.video_processor.is_opened():
                logging.error("视频处理器未就绪，无法开始播放")
                if hasattr(self, 'status_bar'):
                    self.status_bar.showMessage("错误：视频未加载或不可用")
                return False

            # 检查当前位置，如果接近结尾则重置
            current_pos = self.video_processor.get(cv2.CAP_PROP_POS_FRAMES)
            total_frames = self.video_processor.get(cv2.CAP_PROP_FRAME_COUNT)

            if current_pos >= total_frames - 5:  # 接近结尾
                self.video_processor.set(cv2.CAP_PROP_POS_FRAMES, 0)
                logging.info("视频位置已重置到开头")

            # 更新UI状态
            if hasattr(self, 'play_button'):
                self.play_button.setEnabled(False)  # 暂时禁用防止重复点击
            if hasattr(self, 'stop_button'):
                self.stop_button.setEnabled(True)

            # 启动播放
            fps = self.video_processor.get(cv2.CAP_PROP_FPS)
            if fps <= 0:
                fps = 30  # 默认帧率

            interval = int(1000 / fps)  # 毫秒
            logging.info(f"启动视频播放，FPS: {fps}, 定时器间隔: {interval}ms")

            # 处理第一帧并启动定时器
            success = self._process_one_frame(force_update=True)
            if success:
                self.video_read_timer.start(interval)
                logging.info("播放已成功启动")
                if hasattr(self, 'status_bar'):
                    self.status_bar.showMessage("视频播放中")
            else:
                logging.error("处理第一帧失败，无法开始播放")
                if hasattr(self, 'play_button'):
                    self.play_button.setEnabled(True)
                return False

            # 恢复播放按钮状态
            QTimer.singleShot(500, lambda: setattr(self, 'play_button', self.play_button.setEnabled(True))
                              if hasattr(self, 'play_button') else None)

            return True

        except Exception as e:
            logging.exception(f"启动播放时出错: {e}")
            # 恢复UI状态
            if hasattr(self, 'play_button'):
                self.play_button.setEnabled(True)
            if hasattr(self, 'status_bar'):
                self.status_bar.showMessage(f"播放错误: {str(e)}")
            return False

    def handle_stop_button_click(self):
        """处理停止按钮点击事件"""
        try:
            # 停止定时器
            if hasattr(self, 'video_read_timer'):
                if self.video_read_timer.isActive():
                    self.video_read_timer.stop()
                    logging.info("定时器已停止")
                else:
                    logging.info("定时器已经处于停止状态")

            # 更新UI状态
            if hasattr(self, 'play_button'):
                self.play_button.setEnabled(True)
            if hasattr(self, 'stop_button'):
                self.stop_button.setEnabled(False)

            # 更新状态栏
            if hasattr(self, 'status_bar'):
                self.status_bar.showMessage("视频已暂停")

            # 可选：保存当前位置以便恢复
            if self.video_processor and self.video_processor.is_opened():
                self.last_frame_pos = self.video_processor.get(
                    cv2.CAP_PROP_POS_FRAMES)
                logging.info(f"已保存视频位置: 第{self.last_frame_pos}帧")

            return True

        except Exception as e:
            logging.exception(f"停止播放时出错: {e}")
            return False

    def initialize_timer(self):
        """确保定时器正确初始化"""
        if not hasattr(self, 'video_read_timer') or self.video_read_timer is None:
            self.video_read_timer = QTimer()
            self.video_read_timer.timeout.connect(
                self.video_read_timer_timeout)
            logging.info("定时器已初始化")

        # 确保定时器处于停止状态
        if self.video_read_timer.isActive():
            self.video_read_timer.stop()
            logging.info("初始化时停止现有定时器")

    def emergency_reset(self):
        """发生严重错误时的恢复函数"""
        logging.warning("执行紧急重置")

        # 停止定时器
        if hasattr(self, 'video_read_timer') and self.video_read_timer is not None:
            if self.video_read_timer.isActive():
                self.video_read_timer.stop()

        # 重置视频位置
        if self.video_processor and self.video_processor.is_opened():
            try:
                self.video_processor.set(cv2.CAP_PROP_POS_FRAMES, 0)
            except:
                pass

        # 重置跟踪状态
        if hasattr(self, 'tracking_module') and self.tracking_module:
            try:
                if hasattr(self.tracking_module, 'tracker') and self.tracking_module.tracker:
                    self.tracking_module.tracker.reset()
            except:
                pass

        # 重置UI状态
        if hasattr(self, 'play_button'):
            self.play_button.setEnabled(True)
        if hasattr(self, 'stop_button'):
            self.stop_button.setEnabled(False)
        if hasattr(self, 'status_bar'):
            self.status_bar.showMessage("已重置视频播放状态")

        # 重置帧计数
        self.frame_count = 0

        logging.info("紧急重置完成")

    def handle_cancel_segmentation_click(self):
        # 现有的取消分割代码...

        # 退出分割模式，重置状态
        self.exit_segmentation_mode()

        # 其他现有代码...

    def exit_segmentation_mode(self):
        """从分割模式切换到播放模式时的状态清理"""
        logging.info("退出分割模式，重置视频播放状态")

        # 释放事件处理器
        if hasattr(self, 'video_panel'):
            # 重置鼠标事件标志
            self.video_panel.segmenting_mode = False
            self.video_panel.click_enabled = True

        # 停止任何进行中的定时器
        self.initialize_timer()  # 这会确保定时器停止

        # 清理分割时使用的任何临时缓冲区
        if hasattr(self, 'temp_segmentation_buffer'):
            del self.temp_segmentation_buffer

        # 重置跟踪模块的内部标志
        if hasattr(self, 'tracking_module') and self.tracking_module:
            # 确保跟踪模块知道我们不再分割
            if hasattr(self.tracking_module, 'is_segmenting'):
                self.tracking_module.is_segmenting = False

        # 尝试一次紧急帧更新以恢复正常显示
        if self.video_processor and self.video_processor.is_opened():
            # 保存当前位置
            current_pos = self.video_processor.get(cv2.CAP_PROP_POS_FRAMES)
            # 如果不是在开头，后退一帧以确保能继续播放
            if current_pos > 0:
                self.video_processor.set(
                    cv2.CAP_PROP_POS_FRAMES, current_pos - 1)
            # 强制处理一帧进行测试
            test_success = self._process_one_frame(force_update=True)
            logging.info(f"退出分割模式后测试帧处理: {'成功' if test_success else '失败'}")

        # 更新UI状态
        self.update_button_states()
        if hasattr(self, 'status_bar'):
            self.status_bar.showMessage("已退出分割模式，可以继续播放")

    def initialize_with_text(self, frame: np.ndarray, prompt: str) -> bool:
        """使用文本进行分割并初始化跟踪。"""
        gdino_detections = self.segmentation_module.segment_with_text(prompt)
        if gdino_detections is not None and len(gdino_detections) > 0:
            # 获取SAM掩码
            sam_detections = self.segmentation_module.segment_with_box(
                gdino_detections.xyxy[0])
            # 使用相同的初始化路径
            return self._initialize_tracker(frame, sam_detections)
        return False

    def _filter_new_detections(self, detections, matched_detection_indices):
        """
        过滤新检测，去除与现有轨迹高度重叠的检测

        Args:
            detections: 检测结果
            matched_detection_indices: 已匹配的检测索引列表

        Returns:
            filtered_detections: 过滤后的检测结果
            unmatched_det_indices: 未匹配且通过过滤的检测索引
        """
        # 创建一个集合，保存所有已匹配的检测索引
        matched_indices_set = set(matched_detection_indices)

        # 获取未匹配的检测索引
        unmatched_det_indices = []

        if hasattr(detections, 'xyxy'):
            # 获取所有未匹配的检测索引
            for i in range(len(detections.xyxy)):
                if i not in matched_indices_set:
                    unmatched_det_indices.append(i)

            # 如果没有活跃轨迹，直接返回所有未匹配的检测
            if not self.active_tracks:
                # 构建过滤后的检测结果
                filtered_detections = type(detections)()

                # 复制未匹配检测的各项属性
                for attr_name in dir(detections):
                    if attr_name.startswith('_') or callable(getattr(detections, attr_name)):
                        continue

                    attr_value = getattr(detections, attr_name)
                    if isinstance(attr_value, np.ndarray):
                        filtered_data = np.array(
                            [attr_value[i] for i in unmatched_det_indices])
                        setattr(filtered_detections, attr_name, filtered_data)
                    elif isinstance(attr_value, list):
                        filtered_data = [attr_value[i]
                                         for i in unmatched_det_indices]
                        setattr(filtered_detections, attr_name, filtered_data)

                return filtered_detections, unmatched_det_indices

            # 过滤与现有轨迹高度重叠的未匹配检测
            filtered_indices = []
            for det_idx in unmatched_det_indices:
                det_bbox = detections.xyxy[det_idx]

                # 检查与现有轨迹的重叠情况
                is_overlapping = False

                for track_id, track in self.active_tracks.items():
                    track_bbox = track['bbox']

                    # 计算IoU
                    iou = self._compute_bbox_iou(det_bbox, track_bbox)

                    # 如果IoU超过阈值，判定为重叠
                    if iou > self.iou_threshold:
                        is_overlapping = True
                        logging.debug(
                            f"检测框 {det_idx} 与轨迹 {track_id} 重叠 (IoU={iou:.3f})")
                        break

                # 如果不与任何现有轨迹重叠，加入过滤后的索引
                if not is_overlapping:
                    filtered_indices.append(det_idx)

            # 构建过滤后的检测结果
            filtered_detections = type(detections)()

            # 复制过滤后检测的各项属性
            for attr_name in dir(detections):
                if attr_name.startswith('_') or callable(getattr(detections, attr_name)):
                    continue

                attr_value = getattr(detections, attr_name)
                if isinstance(attr_value, np.ndarray):
                    # 处理掩码等特殊数据结构
                    if attr_name == 'mask' and attr_value is not None:
                        # [num_detections, height, width]
                        if len(attr_value.shape) == 3:
                            filtered_data = np.array(
                                [attr_value[i] for i in filtered_indices])
                        # [num_detections, 1, height, width]
                        elif len(attr_value.shape) == 4:
                            filtered_data = np.array(
                                [attr_value[i] for i in filtered_indices])
                        setattr(filtered_detections, attr_name, filtered_data)
                    else:
                        filtered_data = np.array(
                            [attr_value[i] for i in filtered_indices])
                        setattr(filtered_detections, attr_name, filtered_data)
                elif isinstance(attr_value, list):
                    filtered_data = [attr_value[i] for i in filtered_indices]
                    setattr(filtered_detections, attr_name, filtered_data)

            return filtered_detections, filtered_indices

        # 如果检测结果没有标准化的结构，返回空结果
        return type(detections)(), []

    def _compute_bbox_iou(self, bbox1, bbox2):
        """
        计算两个边界框的IoU (Intersection over Union)

        Args:
            bbox1: 边界框1，格式为 [x1, y1, x2, y2]
            bbox2: 边界框2，格式为 [x1, y1, x2, y2]

        Returns:
            iou: 交并比
        """
        # 计算交集区域
        x1 = max(bbox1[0], bbox2[0])
        y1 = max(bbox1[1], bbox2[1])
        x2 = min(bbox1[2], bbox2[2])
        y2 = min(bbox1[3], bbox2[3])

        # 计算交集面积
        if x2 < x1 or y2 < y1:
            return 0.0  # 没有交集

        intersection = (x2 - x1) * (y2 - y1)

        # 计算各自面积
        area1 = (bbox1[2] - bbox1[0]) * (bbox1[3] - bbox1[1])
        area2 = (bbox2[2] - bbox2[0]) * (bbox2[3] - bbox2[1])

        # 计算并集面积
        union = area1 + area2 - intersection

        # 计算IoU
        iou = intersection / union if union > 0 else 0.0

        return iou

    def _update_after_adding_tracks(self, frame_bgr, detection_results, matched_det_indices, unmatched_det_indices, added_track_ids):
        """
        在添加新轨迹后更新跟踪状态和检测结果

        Args:
            frame_bgr: 当前帧图像
            detection_results: 原始检测结果
            matched_det_indices: 已匹配的检测索引
            unmatched_det_indices: 未匹配的检测索引
            added_track_ids: 添加的新轨迹ID列表
        """
        # 组合匹配的和添加的跟踪ID
        all_active_track_ids = list(self.active_tracks.keys())

        # 更新检测结果中的tracker_id属性
        if hasattr(detection_results, 'tracker_id'):
            # 重置所有检测的tracker_id为-1
            detection_results.tracker_id[:] = -1

            # 设置匹配的检测的tracker_id (如果有)
            if matched_det_indices and hasattr(self, 'matched_track_indices') and self.matched_track_indices:
                for det_idx, track_idx in zip(matched_det_indices, self.matched_track_indices):
                    if det_idx < len(detection_results.tracker_id):
                        detection_results.tracker_id[det_idx] = self.active_tracks[track_idx]['id']

            # 设置新添加的检测的tracker_id
            for i, det_idx in enumerate(unmatched_det_indices):
                if i < len(added_track_ids) and det_idx < len(detection_results.tracker_id):
                    detection_results.tracker_id[det_idx] = added_track_ids[i]

        # 补充创建或更新检测结果中的轨迹属性
        if not hasattr(detection_results, 'tracks'):
            detection_results.tracks = []

        # 重置轨迹列表
        detection_results.tracks = []

        # 添加当前活跃的所有轨迹信息
        for track_id in all_active_track_ids:
            track = self.active_tracks[track_id]
            track_info = {
                'id': track['id'],
                'bbox': track['bbox'],
                'first_frame': track.get('first_frame', self.frame_count),
                'last_frame': track.get('last_frame', self.frame_count),
                'detection_count': track.get('detection_count', 1),
                'lost_count': track.get('lost_count', 0)
            }

            # 将掩码添加到轨迹信息中（如果存在）
            if 'mask' in track and track['mask'] is not None:
                track_info['mask'] = track['mask']

            # 保存置信度和类别信息（如果有）
            if 'confidence' in track and track['confidence'] is not None:
                track_info['confidence'] = track['confidence']

            if 'class_id' in track and track['class_id'] is not None:
                track_info['class_id'] = track['class_id']

            detection_results.tracks.append(track_info)

        # 记录跟踪状态
        logging.debug(
            f"当前跟踪：{len(self.active_tracks)}个目标, 帧：{self.frame_count}")

        # 更新帧计数
        self.frame_count += 1

    def _remove_old_tracks(self):
        """
        移除长时间未匹配的轨迹
        使用max_lost_frames参数判断是否应该移除
        """
        if not self.active_tracks:
            return

        tracks_to_remove = []

        for track_id, track in self.active_tracks.items():
            # 计算轨迹丢失的帧数
            frames_since_last_seen = self.frame_count - \
                track.get('last_frame', 0)

            # 如果超过最大丢失帧数，标记为移除
            if frames_since_last_seen > self.max_lost_frames:
                tracks_to_remove.append(track_id)
                logging.debug(
                    f"标记轨迹 {track_id} 移除，已丢失 {frames_since_last_seen} 帧")

        # 移除标记的轨迹
        for track_id in tracks_to_remove:
            if track_id in self.active_tracks:
                del self.active_tracks[track_id]
                logging.info(f"移除长时间未匹配的轨迹 ID: {track_id}")

        # 更新初始化状态
        self.is_initialized = len(self.active_tracks) > 0
