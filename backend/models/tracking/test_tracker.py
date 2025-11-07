#!/usr/bin/env python
# 测试优化后的Tracker实现

from models.tracking.tracker import Tracker
import os
import sys
import cv2
import numpy as np
import logging
import supervision as sv
import torch

# 确保可以导入Tracker类
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, '../..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


# 配置日志 - 设置为DEBUG级别以显示更多信息
logging.basicConfig(level=logging.DEBUG,
                    format='%(asctime)s - %(levelname)s - %(message)s')


def test_tracker():
    """测试Tracker的基本功能：初始化跟踪、更新跟踪和重置"""

    # 1. 配置AOT参数
    # 从真实配置文件获取模型路径
    aot_model_path = os.path.join(
        project_root, 'deot/ckpt/R50_DeAOTL_PRE_YTB_DAV.pth')
    if not os.path.exists(aot_model_path):
        logging.error(f"模型文件不存在: {aot_model_path}")
        # 查找可能存在的文件
        ckpt_dir = os.path.join(project_root, 'deot/ckpt')
        if os.path.exists(ckpt_dir):
            files = os.listdir(ckpt_dir)
            if files:
                logging.info(f"ckpt目录中存在以下文件: {files}")
                # 尝试使用其中一个.pth文件
                for file in files:
                    if file.endswith('.pth') and 'DeAOT' in file:
                        aot_model_path = os.path.join(ckpt_dir, file)
                        logging.info(f"使用发现的模型文件: {aot_model_path}")
                        break

    # 配置参数
    aot_args = {
        'phase': 'PRE_YTB_DAV',
        'model': 'r50_deaotl',
        'model_path': aot_model_path,
        'long_term_mem_gap': 9999,
        'max_len_long_term': 9999,
        'gpu_id': 0 if torch.cuda.is_available() else -1,
        'max_obj_num': 5
    }

    try:
        # 2. 创建测试数据
        # 创建两帧测试视频和测试掩码
        img_h, img_w = 240, 320

        # 第一帧：黑色背景，白色方块
        frame1 = np.zeros((img_h, img_w, 3), dtype=np.uint8)
        cv2.rectangle(frame1, (img_w//4, img_h//4),
                      (3*img_w//4, 3*img_h//4), (255, 255, 255), -1)

        # 初始掩码匹配白色方块
        initial_mask = np.zeros((img_h, img_w), dtype=bool)
        initial_mask[img_h//4:3*img_h//4, img_w//4:3*img_w//4] = True

        # 调试信息：验证掩码形状
        logging.debug(
            f"初始掩码形状: {initial_mask.shape}, 类型: {initial_mask.dtype}")
        logging.debug(f"初始掩码和值: {np.sum(initial_mask)}")

        # 创建Detections对象
        initial_detections = sv.Detections(
            xyxy=np.array([[img_w//4, img_h//4, 3*img_w//4, 3*img_h//4]]),
            mask=np.array([initial_mask])
        )

        # 检查初始检测对象的掩码
        logging.debug(f"初始检测掩码形状: {initial_detections.mask.shape}")
        logging.debug(f"初始检测掩码维度: {initial_detections.mask.ndim}")

        # 第二帧：方块稍微向右下移动
        frame2 = np.zeros((img_h, img_w, 3), dtype=np.uint8)
        offset = 20
        cv2.rectangle(frame2,
                      (img_w//4 + offset, img_h//4 + offset),
                      (3*img_w//4 + offset, 3*img_h//4 + offset),
                      (255, 255, 0), -1)

        # 3. 初始化Tracker
        logging.info("正在初始化Tracker...")
        tracker = Tracker(aot_args)

        # 4. 添加初始跟踪
        logging.info("添加初始跟踪...")
        new_ids = tracker.add_new_tracks(frame1, initial_detections)
        logging.info(f"添加的跟踪ID: {new_ids}")

        if not new_ids:
            logging.error("添加初始跟踪失败")
            return False

        # 显示初始帧和掩码
        initial_detections.tracker_id = np.array(new_ids)
        # 使用color_lookup=sv.ColorLookup.TRACK解决颜色查找问题
        mask_annotator = sv.MaskAnnotator(color_lookup=sv.ColorLookup.TRACK)
        annotated_f1 = mask_annotator.annotate(
            frame1.copy(), initial_detections)
        # 保存到桌面
        desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
        frame1_path = os.path.join(desktop_path, "test_tracker_frame1.jpg")
        cv2.imwrite(frame1_path, annotated_f1)
        logging.info(f"初始帧已保存到桌面: {frame1_path}")

        # 5. 更新跟踪
        logging.info("更新跟踪到第二帧...")
        logging.debug("调用update_tracks前的检查")
        logging.debug(f"是否初始化: {tracker.is_initialized}")
        logging.debug(f"活跃跟踪数: {len(tracker.active_tracks)}")

        updated_detections = tracker.update_tracks(frame2)

        logging.debug("调用update_tracks后的检查")
        if updated_detections is not None:
            logging.debug(f"更新检测结果类型: {type(updated_detections)}")
            logging.debug(f"更新检测结果长度: {len(updated_detections)}")
            if hasattr(updated_detections, 'mask') and updated_detections.mask is not None:
                logging.debug(f"更新的掩码形状: {updated_detections.mask.shape}")
                logging.debug(f"更新的掩码维度: {updated_detections.mask.ndim}")

        if updated_detections is None or len(updated_detections) == 0:
            logging.error("更新跟踪失败或在第二帧中找不到对象")
            return False

        logging.info(f"更新的跟踪 - 掩码数量: {len(updated_detections)}")

        # 显示第二帧和更新的掩码
        # 使用color_lookup=sv.ColorLookup.TRACK解决颜色查找问题
        mask_annotator = sv.MaskAnnotator(color_lookup=sv.ColorLookup.TRACK)
        annotated_f2 = mask_annotator.annotate(
            frame2.copy(), updated_detections)
        # 保存到桌面
        frame2_path = os.path.join(desktop_path, "test_tracker_frame2.jpg")
        cv2.imwrite(frame2_path, annotated_f2)
        logging.info(f"更新帧已保存到桌面: {frame2_path}")

        # 6. 测试重置功能
        logging.info("测试重置功能...")
        tracker.reset()

        # 验证重置后的状态
        if tracker.active_tracks or tracker.is_initialized:
            logging.error("重置失败：跟踪器仍然处于初始化状态")
            return False

        logging.info("重置成功")

        # 7. 测试完成
        logging.info("测试完成！")
        return True

    except Exception as e:
        logging.exception(f"测试过程中发生错误: {e}")
        return False


if __name__ == "__main__":
    try:
        success = test_tracker()
        if success:
            print("\n✅ 测试成功: Tracker功能正常工作！")
        else:
            print("\n❌ 测试失败: 请检查错误日志")
    except Exception as e:
        print(f"\n❌ 测试异常: {e}")
