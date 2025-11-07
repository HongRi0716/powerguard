from torchvision import transforms
import deot.aot.dataloaders.video_transforms as tr
from deot.aot.utils.checkpoint import load_network
from deot.aot.networks.models import build_vos_model
from deot.aot.networks.engines import build_engine
from skimage.morphology.binary import binary_dilation
from PIL import Image
import numpy as np
import importlib
from deot.aot.networks.engines.deaot_engine import DeAOTEngine, DeAOTInferEngine
from deot.aot.networks.engines.aot_engine import AOTEngine, AOTInferEngine
from statistics import mode
import torch
import torch.nn.functional as F
import os
import sys
import logging
import time
import psutil
import cv2
import supervision as sv

# 确保 deot/aot 目录在sys.path中
aot_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'aot')
if aot_dir not in sys.path:
    sys.path.insert(0, aot_dir)

# 确保项目根目录在sys.path中
project_root = os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


np.random.seed(200)
_palette = ((np.random.random((3*255))*0.7+0.3)*255).astype(np.uint8).tolist()
_palette = [0, 0, 0]+_palette


class AOTTracker(object):
    def __init__(self, cfg, gpu_id=0):
        self.gpu_id = gpu_id
        self.model = build_vos_model(cfg.MODEL_VOS, cfg).cuda(gpu_id)
        self.model, _ = load_network(self.model, cfg.TEST_CKPT_PATH, gpu_id)
        # self.engine = self.build_tracker_engine(cfg.MODEL_ENGINE,
        #                            aot_model=self.model,
        #                            gpu_id=gpu_id,
        #                            short_term_mem_skip=4,
        #                            long_term_mem_gap=cfg.TEST_LONG_TERM_MEM_GAP)
        self.engine = build_engine(cfg.MODEL_ENGINE,
                                   phase='eval',
                                   aot_model=self.model,
                                   gpu_id=gpu_id,
                                   short_term_mem_skip=1,
                                   long_term_mem_gap=cfg.TEST_LONG_TERM_MEM_GAP,
                                   max_len_long_term=cfg.MAX_LEN_LONG_TERM)

        self.transform = transforms.Compose([
            tr.MultiRestrictSize(cfg.TEST_MAX_SHORT_EDGE,
                                 cfg.TEST_MAX_LONG_EDGE, cfg.TEST_FLIP,
                                 cfg.TEST_MULTISCALE, cfg.MODEL_ALIGN_CORNERS),
            tr.MultiToTensor()
        ])

        self.model.eval()

        self._initialize_tracker(None)

    def _initialize_tracker(self, frame, detections=None):
        """初始化跟踪器"""
        # DeAOT 本身具备强大的视频目标分割能力
        # SAM 是可选的辅助模块，不影响核心跟踪功能
        if hasattr(self, 'segmentor') and self.segmentor:
            logging.info(f"SAM分割模型已加载: {type(self.segmentor).__name__}")
            if hasattr(self.segmentor, 'sam'):
                logging.info(
                    f"SAM类型: {type(self.segmentor.sam).__name__}, 设备: {self.segmentor.device}")
        else:
            logging.debug("未加载额外的SAM分割模块（DeAOT内置分割功能可正常使用）")

        # 原有代码...

    @torch.no_grad()
    def add_reference_frame(self, frame, mask, obj_nums, frame_step, incremental=False):
        # mask = cv2.resize(mask, frame.shape[:2][::-1], interpolation = cv2.INTER_NEAREST)

        sample = {
            'current_img': frame,
            'current_label': mask,
        }

        sample = self.transform(sample)
        frame = sample[0]['current_img'].unsqueeze(0).float().cuda(self.gpu_id)
        mask = sample[0]['current_label'].unsqueeze(
            0).float().cuda(self.gpu_id)
        _mask = F.interpolate(mask, size=frame.shape[-2:], mode='nearest')

        if incremental:
            self.engine.add_reference_frame_incremental(
                frame, _mask, obj_nums=obj_nums, frame_step=frame_step)
        else:
            self.engine.add_reference_frame(
                frame, _mask, obj_nums=obj_nums, frame_step=frame_step)

    @torch.no_grad()
    def track(self, image):
        output_height, output_width = image.shape[0], image.shape[1]
        sample = {'current_img': image}
        sample = self.transform(sample)
        image = sample[0]['current_img'].unsqueeze(0).float().cuda(self.gpu_id)
        self.engine.match_propogate_one_frame(image)
        pred_logit = self.engine.decode_current_logits(
            (output_height, output_width))

        # pred_prob = torch.softmax(pred_logit, dim=1)
        pred_label = torch.argmax(pred_logit, dim=1,
                                  keepdim=True).float()

        return pred_label

    @torch.no_grad()
    def update_memory(self, pred_label):
        self.engine.update_memory(pred_label)

    @torch.no_grad()
    def restart(self):
        self.engine.restart_engine()

    @torch.no_grad()
    def build_tracker_engine(self, name, **kwargs):
        if name == 'aotengine':
            return AOTTrackerInferEngine(**kwargs)
        elif name == 'deaotengine':
            return DeAOTTrackerInferEngine(**kwargs)
        else:
            raise NotImplementedError

    def _handle_points_selected(self, points, labels):
        """处理用户点选的点，并调用SAM进行分割"""
        logging.info(f"===== 分割流程开始 =====")
        logging.info(f"收到点击选择: {len(points)}个点, 点坐标: {points}, 标签: {labels}")

        if self.current_frame is None:
            logging.error("当前没有加载图像，无法进行分割")
            return False

        try:
            logging.info(f"准备分割帧，形状: {self.current_frame.shape}")
            return self._perform_segmentation(self.current_frame, points=points, point_labels=labels)
        except Exception as e:
            logging.exception(f"处理点击分割请求时出错: {e}")
            return False

    def _perform_segmentation(self, frame, **kwargs):
        """执行分割操作，支持多种分割方式"""
        logging.info(f"执行分割，参数类型: {list(kwargs.keys())}")

        # 记录内存使用情况
        process = psutil.Process(os.getpid())
        logging.info(
            f"分割前内存使用: {process.memory_info().rss / 1024 / 1024:.2f} MB")

        try:
            # 点分割模式
            if 'points' in kwargs and 'point_labels' in kwargs:
                points = kwargs['points']
                labels = kwargs['point_labels']
                logging.info(f"点分割模式: {len(points)}个点")

                # 转换点格式
                np_points = np.array(points)
                np_labels = np.array(labels)
                logging.info(
                    f"转换后的点形状: {np_points.shape}, 标签形状: {np_labels.shape}")

                # 调用分割器
                logging.info("调用SAM执行点分割...")
                start_time = time.time()
                mask, masked_frame = self.segtracker.seg_acc_click(
                    frame, np_points, np_labels, multimask=True)
                elapsed = time.time() - start_time
                logging.info(f"SAM分割完成，耗时: {elapsed:.3f}秒")

                # 检查掩码
                if mask is None:
                    logging.error("SAM返回的掩码为空")
                    return False

                logging.info(f"获取到掩码，形状: {mask.shape}, 类型: {mask.dtype}")
                logging.info(
                    f"掩码中的唯一值: {np.unique(mask)}, 非零像素数: {np.count_nonzero(mask)}")

            # 框分割模式
            elif 'bbox' in kwargs:
                bbox = kwargs['bbox']
                logging.info(f"框分割模式: {bbox}")

                # 调用分割器
                logging.info("调用SAM执行框分割...")
                start_time = time.time()
                mask, masked_frame = self.segtracker.seg_acc_bbox(frame, bbox)
                elapsed = time.time() - start_time
                logging.info(f"SAM框分割完成，耗时: {elapsed:.3f}秒")

                # 检查掩码
                logging.info(
                    f"获取到掩码，形状: {mask.shape}, 非零像素数: {np.count_nonzero(mask)}")

            # 初始化跟踪器
            if not self.tracking_module.is_tracker_initialized():
                logging.info("跟踪器未初始化，开始初始化跟踪器...")
                success = self._initialize_tracking(mask, frame)
                logging.info(f"跟踪器初始化{'成功' if success else '失败'}")

            # 更新UI显示
            if hasattr(self, 'video_panel'):
                logging.info("更新视频面板显示...")
                self.video_panel.frame = masked_frame
                self.video_panel.has_image = True
                self.video_panel.repaint()

            logging.info("===== 分割流程完成 =====")
            return True

        except Exception as e:
            logging.exception(f"分割操作执行失败: {e}")
            return False

    def seg(self, frame):
        '''自动分割图像中的所有对象'''
        logging.info(f"SegTracker: 自动分割请求，帧形状: {frame.shape}")

        try:
            # 转换为RGB (SAM期望RGB输入)
            frame_rgb = frame[:, :, ::-1]
            logging.info("SegTracker: 将BGR转换为RGB以进行分割")

            # 记录分割开始
            start_time = time.time()
            logging.info("SegTracker: 调用SAM的everything_generator进行自动分割...")

            # 调用SAM自动分割
            anns = self.sam.everything_generator.generate(frame_rgb)
            elapsed = time.time() - start_time

            if anns is None or len(anns) == 0:
                logging.warning("SegTracker: 自动分割未检测到任何对象")
                return None

            logging.info(f"SegTracker: 检测到 {len(anns)} 个对象，耗时: {elapsed:.3f}秒")

            # 创建合并掩码
            logging.info("SegTracker: 开始合并所有对象掩码...")
            self.origin_merged_mask = np.zeros(
                anns[0]['segmentation'].shape, dtype=np.uint8)
            idx = 1

            # 记录点击位置用于调试
            self.everything_points = []
            self.everything_labels = []

            # 处理每个检测到的对象
            valid_objects = 0

            for i, ann in enumerate(anns):
                area = ann['area']
                if area > self.min_area:
                    valid_objects += 1
                    m = ann['segmentation']
                    self.origin_merged_mask[m == 1] = idx
                    idx += 1
                    self.everything_points.append(ann["point_coords"][0])
                    self.everything_labels.append(1)
                    logging.debug(
                        f"SegTracker: 添加对象 #{valid_objects} - 面积: {area}, 坐标: {ann['point_coords'][0]}")
                else:
                    logging.debug(
                        f"SegTracker: 跳过小对象 #{i+1} - 面积: {area} < 最小阈值: {self.min_area}")

            logging.info(
                f"SegTracker: 已添加 {valid_objects}/{len(anns)} 个对象超过最小面积阈值 {self.min_area}")

            # 过滤和重新编号对象
            obj_ids = np.unique(self.origin_merged_mask)
            obj_ids = obj_ids[obj_ids != 0]
            logging.info(f"SegTracker: 过滤前有 {len(obj_ids)} 个唯一对象ID")

            self.object_idx = 1
            filtered_count = 0

            for id in obj_ids:
                pixels = np.sum(self.origin_merged_mask == id)
                if pixels < self.min_area or self.object_idx > self.max_obj_num:
                    self.origin_merged_mask[self.origin_merged_mask == id] = 0
                    filtered_count += 1
                    logging.debug(
                        f"SegTracker: 过滤对象ID {id} - 像素数: {pixels} 或超出最大对象数 {self.max_obj_num}")
                else:
                    self.origin_merged_mask[self.origin_merged_mask ==
                                            id] = self.object_idx
                    self.object_idx += 1

            final_obj_count = len(
                np.unique(self.origin_merged_mask)) - 1  # 减去背景0
            logging.info(
                f"SegTracker: 过滤后保留 {final_obj_count} 个对象，过滤掉 {filtered_count} 个对象")

            # 保存第一帧掩码
            self.first_frame_mask = self.origin_merged_mask

            # 计算最终掩码统计信息
            obj_ids_final = np.unique(self.origin_merged_mask)
            obj_ids_final = obj_ids_final[obj_ids_final != 0]
            total_pixels = np.sum(self.origin_merged_mask > 0)

            logging.info(
                f"SegTracker: 自动分割完成，最终掩码包含 {len(obj_ids_final)} 个对象，总覆盖像素: {total_pixels}")

            return self.origin_merged_mask

        except Exception as e:
            logging.exception(f"SegTracker.seg出错: {e}")
            return None


class AOTTrackerInferEngine(AOTInferEngine):
    def __init__(self, aot_model, gpu_id=0, long_term_mem_gap=9999, short_term_mem_skip=1, max_aot_obj_num=None):
        super().__init__(aot_model, gpu_id, long_term_mem_gap,
                         short_term_mem_skip, max_aot_obj_num)

    def add_reference_frame_incremental(self, img, mask, obj_nums, frame_step=-1):
        if isinstance(obj_nums, list):
            obj_nums = obj_nums[0]
        self.obj_nums = obj_nums
        aot_num = max(np.ceil(obj_nums / self.max_aot_obj_num), 1)
        while (aot_num > len(self.aot_engines)):
            new_engine = AOTEngine(self.AOT, self.gpu_id,
                                   self.long_term_mem_gap,
                                   self.short_term_mem_skip)
            new_engine.eval()
            self.aot_engines.append(new_engine)

        separated_masks, separated_obj_nums = self.separate_mask(
            mask, obj_nums)
        img_embs = None
        for aot_engine, separated_mask, separated_obj_num in zip(
                self.aot_engines, separated_masks, separated_obj_nums):
            if aot_engine.obj_nums is None or aot_engine.obj_nums[0] < separated_obj_num:
                aot_engine.add_reference_frame(img,
                                               separated_mask,
                                               obj_nums=[separated_obj_num],
                                               frame_step=frame_step,
                                               img_embs=img_embs)
            else:
                aot_engine.update_short_term_memory(separated_mask)

            if img_embs is None:  # reuse image embeddings
                img_embs = aot_engine.curr_enc_embs

        self.update_size()


class DeAOTTrackerInferEngine(DeAOTInferEngine):
    def __init__(self, aot_model, gpu_id=0, long_term_mem_gap=9999, short_term_mem_skip=1, max_aot_obj_num=None):
        super().__init__(aot_model, gpu_id, long_term_mem_gap,
                         short_term_mem_skip, max_aot_obj_num)

    def add_reference_frame_incremental(self, img, mask, obj_nums, frame_step=-1):
        if isinstance(obj_nums, list):
            obj_nums = obj_nums[0]
        self.obj_nums = obj_nums
        aot_num = max(np.ceil(obj_nums / self.max_aot_obj_num), 1)
        while (aot_num > len(self.aot_engines)):
            new_engine = DeAOTEngine(self.AOT, self.gpu_id,
                                     self.long_term_mem_gap,
                                     self.short_term_mem_skip)
            new_engine.eval()
            self.aot_engines.append(new_engine)

        separated_masks, separated_obj_nums = self.separate_mask(
            mask, obj_nums)
        img_embs = None
        for aot_engine, separated_mask, separated_obj_num in zip(
                self.aot_engines, separated_masks, separated_obj_nums):
            if aot_engine.obj_nums is None or aot_engine.obj_nums[0] < separated_obj_num:
                aot_engine.add_reference_frame(img,
                                               separated_mask,
                                               obj_nums=[separated_obj_num],
                                               frame_step=frame_step,
                                               img_embs=img_embs)
            else:
                aot_engine.update_short_term_memory(separated_mask)

            if img_embs is None:  # reuse image embeddings
                img_embs = aot_engine.curr_enc_embs

        self.update_size()


def get_aot(args):
    # build vos engine
    engine_config = importlib.import_module('deot.aot.configs.pre_ytb_dav')
    cfg = engine_config.EngineConfig(args['phase'], args['model'])
    cfg.TEST_CKPT_PATH = args['model_path']
    cfg.TEST_LONG_TERM_MEM_GAP = args['long_term_mem_gap']
    cfg.MAX_LEN_LONG_TERM = args['max_len_long_term']
    # init AOTTracker
    tracker = AOTTracker(cfg, args['gpu_id'])
    return tracker


def _draw_mask(self, painter):
    """安全地绘制分割掩码"""
    try:
        # 设置半透明效果
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

        # 确保掩码的形状正确
        if isinstance(self.mask, np.ndarray):
            h, w = self.mask.shape[:2]
            if h > 0 and w > 0:
                # 将掩码转换为QImage
                colored_mask = self._color_mask(self.mask)
                mask_img = QImage(colored_mask.data, w, h,
                                  w*3, QImage.Format_RGB888)

                # 绘制掩码
                target_rect = self.rect()
                painter.drawImage(target_rect, mask_img)
                logging.debug(f"成功绘制掩码，尺寸: {w}x{h}")
                return True

        return False
    except Exception as e:
        logging.exception(f"绘制掩码时出错: {e}")
        return False


def update_ui(self):
    # 检查video_panel是否有效
    if hasattr(self, 'video_panel') and self.video_panel:
        # 强制更新视频面板
        self.video_panel.frame = self.current_frame.copy()
        self.video_panel.has_image = True

        # 调试掩码处理
        logging.info("准备更新UI掩码显示...")

        # 更新掩码，如果有
        if hasattr(self.tracking_module, 'tracker') and hasattr(self.tracking_module.tracker, 'detections'):
            detections = self.tracking_module.tracker.detections
            if detections is not None and len(detections) > 0 and hasattr(detections, 'mask'):
                logging.info(
                    f"掩码检测数量: {len(detections)}, 掩码形状: {detections.mask[0].shape if len(detections.mask) > 0 else '无'}")

                # 将所有跟踪对象的掩码合并为一个
                if detections.mask is not None and len(detections.mask) > 0:
                    combined_mask = np.zeros_like(
                        self.current_frame[:, :, 0], dtype=np.uint8)
                    for i, mask in enumerate(detections.mask):
                        non_zero = np.count_nonzero(mask)
                        logging.info(
                            f"掩码 #{i+1}: 非零像素={non_zero}, 形状={mask.shape}")

                        if non_zero > 0:  # 确保掩码非空
                            combined_mask[mask > 0] = i + 1  # 不同对象使用不同的ID

                    # 设置掩码并记录
                    self.video_panel.mask = combined_mask
                    logging.info(
                        f"已更新合并掩码，包含{len(detections.mask)}个对象，非零像素总数={np.count_nonzero(combined_mask)}")
            else:
                logging.warning("检测结果中没有掩码数据")
        else:
            logging.info("没有找到跟踪器或检测结果")

        # 使用repaint()强制立即重绘
        self.video_panel.repaint()


def update_tracks(self, frame_bgr) -> sv.Detections:
    """使用当前帧更新现有跟踪对象。"""
    # 原有代码...

    try:
        # 记录跟踪前状态
        logging.info("调用跟踪器处理帧...")

        predicted_masks = self.aot_tracker.track(frame_bgr)

        # 记录掩码结果
        logging.info(f"跟踪器返回掩码类型: {type(predicted_masks)}")
        if isinstance(predicted_masks, torch.Tensor):
            logging.info(f"掩码Tensor形状: {predicted_masks.shape}")

            # 检查tensor中是否有有效数据
            if torch.sum(predicted_masks > 0) == 0:
                logging.warning("跟踪器返回的掩码不包含任何对象 (全零)")
            else:
                unique_values = torch.unique(predicted_masks)
                logging.info(f"掩码中的唯一值: {unique_values}")

        # 原有代码...
    except Exception as e:
        logging.exception(f"更新跟踪时出错: {e}")
        return None


def paintEvent(self, event):
    """绘制视频帧和叠加元素"""
    if not self.has_image or self.frame is None:
        super().paintEvent(event)
        return

    logging.debug("VideoPanel: 开始绘制...")

    painter = None
    try:
        # 创建QPainter并检查状态
        painter = QPainter(self)
        if not painter.isActive():
            logging.error("VideoPanel: 画笔初始化失败，无法绘制")
            super().paintEvent(event)
            return

        # 绘制基础图像
        h, w, c = self.frame.shape
        rgb_image = cv2.cvtColor(self.frame, cv2.COLOR_BGR2RGB)
        img = QImage(rgb_image.data, w, h, w*c, QImage.Format_RGB888)
        painter.drawImage(self.rect(), img)
        logging.debug(f"VideoPanel: 绘制基础图像 {w}x{h}")

        # 绘制掩码
        if hasattr(self, 'mask') and self.mask is not None and painter.isActive():
            try:
                logging.debug(f"VideoPanel: 开始绘制掩码，形状: {self.mask.shape}")
                colored_mask = self._create_colored_mask(self.mask)
                mask_opacity = 0.5  # 调整透明度

                # 创建QImage
                mask_img = QImage(colored_mask.data, w, h,
                                  w*3, QImage.Format_RGB888)

                # 设置混合模式
                painter.setOpacity(mask_opacity)
                painter.setCompositionMode(QPainter.CompositionMode_SourceOver)

                # 绘制掩码
                painter.drawImage(self.rect(), mask_img)
                logging.debug("VideoPanel: 掩码绘制完成")
            except Exception as e:
                logging.exception(f"VideoPanel: 绘制掩码时出错: {e}")

        # 绘制交互点
        if hasattr(self, 'points_buffer') and self.points_buffer and painter.isActive():
            try:
                logging.debug(f"VideoPanel: 绘制 {len(self.points_buffer)} 个交互点")
                painter.setOpacity(1.0)  # 恢复不透明

                for i, (point, label) in enumerate(self.points_buffer):
                    x, y = point
                    color = Qt.green if label == 1 else Qt.red

                    painter.setPen(QPen(color, 2))
                    painter.setBrush(QBrush(color))

                    # 绘制圆点
                    painter.drawEllipse(QPoint(x, y), 5, 5)

                    # 绘制坐标文字
                    painter.setPen(QPen(Qt.black, 1))
                    painter.setFont(QFont("Arial", 8))
                    painter.drawText(QPoint(x+10, y), f"P{i+1}: ({x},{y})")

                logging.debug("VideoPanel: 交互点绘制完成")
            except Exception as e:
                logging.exception(f"VideoPanel: 绘制交互点时出错: {e}")

    except Exception as e:
        logging.exception(f"VideoPanel: paintEvent出错: {e}")
    finally:
        # 安全结束painter
        if painter is not None and painter.isActive():
            painter.end()
        logging.debug("VideoPanel: 绘制完成")


def seg_acc_bbox(self, origin_frame: np.ndarray, bbox: np.ndarray):
    ''''使用边界框提示进行分割'''
    logging.info(f"SegTracker: 边界框分割请求, 边界框: {bbox}")

    try:
        # 验证边界框格式
        if not isinstance(bbox, np.ndarray) and not isinstance(bbox, list):
            logging.error("SegTracker: 边界框格式无效")
            return None, origin_frame

        # 记录边界框坐标
        logging.info(f"SegTracker: 边界框坐标 - 左上角: {bbox[0]}, 右下角: {bbox[1]}")

        # 调用SAM进行分割
        logging.info("SegTracker: 调用SAM.segment_with_box...")
        start_time = time.time()
        mask, score = self.sam.segment_with_box(origin_frame, bbox)
        elapsed = time.time() - start_time

        if mask is None:
            logging.error("SegTracker: SAM返回的掩码为空")
            return None, origin_frame

        logging.info(
            f"SegTracker: SAM边界框分割完成，耗时: {elapsed:.3f}秒，得分: {score:.4f}")
        logging.info(
            f"SegTracker: 获取到掩码，形状: {mask.shape}, 非零像素数: {np.count_nonzero(mask)}")

        # 合并掩码
        refined_merged_mask = self.add_mask(mask)
        logging.info(f"SegTracker: 合并后掩码唯一值: {np.unique(refined_merged_mask)}")

        # 绘制掩码
        masked_frame = draw_mask(origin_frame.copy(), refined_merged_mask)
        logging.info("SegTracker: 已绘制掩码到帧上")

        # 在图像上绘制边界框
        masked_frame = cv2.rectangle(masked_frame, tuple(
            bbox[0]), tuple(bbox[1]), (0, 0, 255), 2)
        logging.info("SegTracker: 已绘制边界框到帧上")

        return refined_merged_mask, masked_frame

    except Exception as e:
        logging.exception(f"SegTracker.seg_acc_bbox出错: {e}")
        return None, origin_frame


def detect_and_seg(self, origin_frame: np.ndarray, grounding_caption, box_threshold, text_threshold, box_size_threshold=1, reset_image=False):
    '''使用Grounding-DINO检测对象并通过文本提示进行分割'''
    logging.info(f"SegTracker: 文本指导分割请求，提示文本: '{grounding_caption}'")
    logging.info(
        f"SegTracker: 参数 - box_threshold: {box_threshold}, text_threshold: {text_threshold}, box_size_threshold: {box_size_threshold}")

    try:
        # 备份当前状态
        bc_id = self.curr_idx
        bc_mask = self.origin_merged_mask
        logging.info(f"SegTracker: 备份当前状态 - ID: {bc_id}")

        # 调用Grounding DINO检测对象
        logging.info("SegTracker: 调用Grounding DINO进行文本引导检测...")
        start_time = time.time()
        annotated_frame, boxes = self.detector.run_grounding(
            origin_frame, grounding_caption, box_threshold, text_threshold)
        detect_elapsed = time.time() - start_time

        if boxes is None or len(boxes) == 0:
            logging.warning("SegTracker: Grounding DINO未检测到任何对象")
            return None, origin_frame

        logging.info(
            f"SegTracker: 检测到 {len(boxes)} 个匹配对象，耗时: {detect_elapsed:.3f}秒")

        # 为每个检测到的对象生成掩码
        combined_time = 0
        processed_boxes = 0

        for i, bbox in enumerate(boxes):
            # 计算边界框面积比例
            box_width = bbox[1][0] - bbox[0][0]
            box_height = bbox[1][1] - bbox[0][1]
            box_area = box_width * box_height
            frame_area = origin_frame.shape[0] * origin_frame.shape[1]
            area_ratio = box_area / frame_area

            logging.info(
                f"SegTracker: 处理检测框 #{i+1} - 尺寸: {box_width}x{box_height}, 面积比例: {area_ratio:.4f}")

            # 过滤过大的边界框
            if area_ratio > box_size_threshold:
                logging.info(f"SegTracker: 边界框 #{i+1} 面积过大，已跳过")
                continue

            # 用SAM分割该边界框
            box_start_time = time.time()
            mask, score = self.sam.segment_with_box(
                origin_frame, bbox, reset_image)
            box_elapsed = time.time() - box_start_time
            combined_time += box_elapsed

            if mask is None or np.sum(mask) < 10:
                logging.warning(f"SegTracker: 边界框 #{i+1} SAM分割失败或掩码过小")
                continue

            logging.info(
                f"SegTracker: 边界框 #{i+1} 分割完成，掩码非零像素: {np.sum(mask)}, 耗时: {box_elapsed:.3f}秒")

            # 合并掩码
            refined_merged_mask = self.add_mask(mask)
            self.update_origin_merged_mask(refined_merged_mask)
            self.curr_idx += 1
            processed_boxes += 1

        # 恢复原始状态
        self.reset_origin_merged_mask(bc_mask, bc_id)

        total_elapsed = time.time() - start_time
        logging.info(
            f"SegTracker: 文本指导分割完成，处理了 {processed_boxes}/{len(boxes)} 个对象，总耗时: {total_elapsed:.3f}秒，分割耗时: {combined_time:.3f}秒")

        return refined_merged_mask, annotated_frame

    except Exception as e:
        logging.exception(f"SegTracker.detect_and_seg出错: {e}")
        return None, origin_frame


def segment_with_box(self, img, bbox, reset_image=True):
    """使用边界框提示对图像进行分割"""
    logging.info(f"Segmentor: 边界框分割开始，框: {bbox}")

    try:
        # 检查和预处理图像
        if len(img.shape) == 3 and img.shape[2] == 3:
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            logging.info("Segmentor: 已将BGR转换为RGB")
        else:
            img_rgb = img
            logging.info(f"Segmentor: 使用原始图像，形状: {img.shape}")

        # 验证边界框
        if not isinstance(bbox, (list, tuple, np.ndarray)) or len(bbox) != 2:
            logging.error(f"Segmentor: 无效的边界框格式: {type(bbox)}")
            return None, 0

        # 获取边界框坐标
        x1, y1 = bbox[0]
        x2, y2 = bbox[1]
        logging.info(f"Segmentor: 边界框坐标 [[{x1},{y1}], [{x2},{y2}]]")

        # 设置图像到predictor
        if reset_image:
            logging.info("Segmentor: 设置新图像到SAM预测器...")
            start_time = time.time()
            self.predictor.set_image(img_rgb)
            elapsed = time.time() - start_time
            logging.info(f"Segmentor: 图像设置完成，耗时: {elapsed:.3f}秒")
        else:
            logging.info("Segmentor: 使用之前设置的图像")

        # 准备边界框
        box = np.array([x1, y1, x2, y2])
        box_width, box_height = x2-x1, y2-y1
        logging.info(f"Segmentor: 边界框尺寸: {box_width}x{box_height} 像素")

        # 预测掩码
        logging.info("Segmentor: 调用predictor.predict...")
        start_time = time.time()
        masks, scores, logits = self.predictor.predict(
            box=box,
            multimask_output=True
        )
        elapsed = time.time() - start_time
        logging.info(f"Segmentor: 预测完成，耗时: {elapsed:.3f}秒")

        # 处理结果
        if masks is None or len(masks) == 0:
            logging.error("Segmentor: 预测结果为空")
            return None, 0

        logging.info(f"Segmentor: 获得 {len(masks)} 个候选掩码，分数: {scores}")

        # 选择最佳掩码
        index = np.argmax(scores)
        best_mask = masks[index]
        best_score = scores[index]
        logging.info(f"Segmentor: 选择最佳掩码 #{index}，分数: {best_score:.4f}")
        logging.info(
            f"Segmentor: 最佳掩码形状: {best_mask.shape}, 非零像素: {np.count_nonzero(best_mask)}")

        return best_mask, best_score

    except Exception as e:
        logging.exception(f"Segmentor.segment_with_box出错: {e}")
        return None, 0


def _initialize_tracking(self, mask, frame):
    """使用掩码初始化跟踪器"""
    logging.info("===== 初始化跟踪开始 =====")

    try:
        if mask is None or np.max(mask) == 0:
            logging.error("掩码为空或全为零，无法初始化跟踪")
            return False

        logging.info(f"初始化跟踪的掩码形状: {mask.shape}, 类型: {mask.dtype}")
        unique_ids = np.unique(mask)
        logging.info(
            f"掩码中的唯一对象ID: {unique_ids}, 非零对象数量: {len(unique_ids[unique_ids > 0])}")

        # 转换为RGB (AOT需要RGB输入)
        if frame.shape[2] == 3:  # 确保是彩色图像
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            logging.info(f"转换帧到RGB，形状: {frame_rgb.shape}")
        else:
            frame_rgb = frame
            logging.warning(f"帧不是3通道图像，使用原始帧，形状: {frame.shape}")

        # 创建检测对象
        # 注意：如果mask是多类别掩码，这里需要确保正确处理
        binary_mask = mask > 0

        # 如果使用多对象掩码，需要分离各个对象
        if len(unique_ids) > 2:  # 有多个非零对象ID (加上背景0)
            logging.info(f"检测到多对象掩码，对象ID: {unique_ids[unique_ids > 0]}")

            # 将各个对象的掩码存入列表
            mask_list = []
            xyxy_list = []

            for obj_id in unique_ids:
                if obj_id == 0:  # 跳过背景
                    continue

                # 提取单个对象掩码
                obj_mask = (mask == obj_id)
                if np.sum(obj_mask) < 10:  # 过滤掉很小的对象
                    logging.warning(f"对象ID {obj_id} 掩码过小，已跳过")
                    continue

                mask_list.append(obj_mask)

                # 计算边界框
                y_indices, x_indices = np.where(obj_mask)
                x_min, x_max = np.min(x_indices), np.max(x_indices)
                y_min, y_max = np.min(y_indices), np.max(y_indices)
                xyxy_list.append([x_min, y_min, x_max, y_max])

                logging.info(
                    f"对象ID {obj_id}: 边界框 [{x_min},{y_min},{x_max},{y_max}], 掩码像素: {np.sum(obj_mask)}")

            if not mask_list:
                logging.error("处理后没有有效掩码，无法初始化跟踪")
                return False

            # 创建多对象检测
            detections = sv.Detections(
                mask=np.array(mask_list),
                xyxy=np.array(xyxy_list)
            )
            logging.info(f"创建多对象检测，掩码数量: {len(mask_list)}")
        else:
            # 创建单对象检测
            bbox = self._mask_to_bbox(binary_mask)
            detections = sv.Detections(
                mask=np.expand_dims(binary_mask, axis=0),  # [1, H, W] 布尔掩码
                xyxy=bbox  # [1, 4] 边界框
            )
            logging.info(
                f"创建单对象检测，边界框: {bbox[0]}, 掩码非零像素: {np.sum(binary_mask)}")

        # 初始化跟踪模块
        logging.info("调用跟踪模块初始化...")
        start_time = time.time()
        success = self.tracking_module.initialize(frame_rgb, detections)
        elapsed = time.time() - start_time
        logging.info(f"跟踪初始化{'成功' if success else '失败'}，耗时: {elapsed:.3f}秒")

        # 立即更新跟踪状态
        if success:
            logging.info("执行首次跟踪更新...")
            start_time = time.time()
            updated_detections = self.tracking_module.update(frame_rgb)
            elapsed = time.time() - start_time

            if updated_detections is not None and len(updated_detections) > 0:
                logging.info(
                    f"首次更新成功，获取到 {len(updated_detections)} 个跟踪结果，耗时: {elapsed:.3f}秒")

                # 记录跟踪结果详情
                for i, tid in enumerate(updated_detections.tracker_id):
                    if updated_detections.mask is not None and i < len(updated_detections.mask):
                        non_zero = np.count_nonzero(updated_detections.mask[i])
                        logging.info(f"跟踪ID {tid}: 掩码非零像素数 {non_zero}")
                    if updated_detections.xyxy is not None and i < len(updated_detections.xyxy):
                        x1, y1, x2, y2 = updated_detections.xyxy[i]
                        w, h = x2-x1, y2-y1
                        logging.info(
                            f"跟踪ID {tid}: 边界框 [{x1:.1f},{y1:.1f},{x2:.1f},{y2:.1f}], 尺寸: {w:.1f}x{h:.1f}")
            else:
                logging.warning(f"首次更新返回空结果，耗时: {elapsed:.3f}秒")

        logging.info("===== 初始化跟踪结束 =====")
        return success

    except Exception as e:
        logging.exception(f"初始化跟踪时出错: {e}")
        return False
