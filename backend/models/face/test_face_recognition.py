import os
import sys
import logging
import cv2
import numpy as np
import time

# 设置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# 添加项目根目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '../..'))
sys.path.insert(0, root_dir)

# 导入Face模块
try:
    from models.face.face_detector import FaceDetector
    from models.face.face_recognizer import FaceRecognizer
except ImportError as e:
    logging.error(f"导入Face模块出错: {e}")
    sys.exit(1)

# 添加获取人脸ID扩展方法，不改变原始face_recognizer.py


def get_face_id(recognizer, face_image):
    """
    获取人脸的ID和置信度

    Args:
        recognizer: FaceRecognizer实例
        face_image: 裁剪后的人脸图像

    Returns:
        tuple: (face_id, confidence) - 人脸ID和置信度
    """
    if not recognizer.is_ready():
        return "Unknown", 0.0

    embedding = recognizer.get_embedding(face_image)
    if embedding is None:
        return "Unknown", 0.0

    return recognizer.compare_face(embedding)


# 将方法添加到FaceRecognizer类
if not hasattr(FaceRecognizer, 'get_face_id'):
    FaceRecognizer.get_face_id = lambda self, face_image: get_face_id(
        self, face_image)
    logging.info("已添加get_face_id方法到FaceRecognizer类")

# 添加人脸元数据属性
if not hasattr(FaceRecognizer, 'person_metadata'):
    FaceRecognizer.person_metadata = {}


def load_image(image_path):
    """加载测试图像"""
    if not os.path.exists(image_path):
        logging.error(f"测试图像不存在: {image_path}")
        return None

    try:
        img = cv2.imread(image_path)
        if img is None:
            logging.error(f"无法读取图像: {image_path}")
            return None
        return img
    except Exception as e:
        logging.error(f"读取图像出错: {e}")
        return None


def get_test_image():
    """获取测试图像，优先使用项目内图像，否则使用摄像头拍摄"""
    # 尝试项目内的测试图像
    test_paths = [
        os.path.join(root_dir, "data/test_image.png"),
        os.path.join(root_dir, "data/test_images/test.jpg"),
        os.path.join(root_dir, "data/test.jpg"),
    ]

    for path in test_paths:
        img = load_image(path)
        if img is not None:
            logging.info(f"使用测试图像: {path}")
            return img, path

    # 如果没有找到测试图像，尝试使用摄像头
    logging.info("未找到测试图像，尝试使用摄像头...")
    try:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            logging.error("无法打开摄像头")
            return None, None

        # 等待摄像头准备
        time.sleep(1)
        ret, frame = cap.read()
        cap.release()

        if not ret:
            logging.error("无法从摄像头读取图像")
            return None, None

        # 保存图像以便后续使用
        temp_path = os.path.join(root_dir, "data/temp_test_image.jpg")
        os.makedirs(os.path.dirname(temp_path), exist_ok=True)
        cv2.imwrite(temp_path, frame)
        logging.info(f"已保存摄像头图像到: {temp_path}")
        return frame, temp_path
    except Exception as e:
        logging.error(f"使用摄像头捕获图像出错: {e}")
        return None, None


def test_face_detector():
    """测试人脸检测器"""
    logging.info("=== 测试人脸检测器 ===")

    try:
        # 初始化检测器
        detector = FaceDetector()
        logging.info("✓ 成功创建FaceDetector实例")
    except Exception as e:
        logging.error(f"✗ 创建FaceDetector实例失败: {e}")
        return False, None

    # 获取测试图像
    image, image_path = get_test_image()
    if image is None:
        logging.error("✗ 无法获取测试图像")
        return False, None

    try:
        # 执行人脸检测
        start_time = time.time()
        face_boxes = detector.detect(image)
        end_time = time.time()

        # 支持两种可能的返回类型
        if hasattr(face_boxes, 'xyxy') and hasattr(face_boxes, 'confidence'):
            # 如果返回的是Detections对象
            boxes = face_boxes.xyxy
            num_faces = len(boxes)
        else:
            # 如果直接返回的是坐标数组
            boxes = face_boxes
            num_faces = len(boxes) if boxes is not None else 0

        if boxes is not None and num_faces > 0:
            logging.info(
                f"✓ 检测到 {num_faces} 个人脸 (耗时: {(end_time - start_time)*1000:.1f}ms)")

            # 在图像上绘制检测结果
            result_image = image.copy()
            for box in boxes:
                x1, y1, x2, y2 = map(int, box[:4])
                cv2.rectangle(result_image, (x1, y1), (x2, y2), (0, 255, 0), 2)

            # 保存标注后的图像
            result_path = os.path.join(os.path.dirname(
                image_path), "face_detection_result.jpg")
            cv2.imwrite(result_path, result_image)
            logging.info(f"✓ 已保存检测结果图像: {result_path}")

            return True, boxes
        else:
            logging.warning("✗ 未检测到人脸")
            return False, None
    except Exception as e:
        logging.error(f"✗ 人脸检测出错: {e}")
        return False, None


def test_face_recognizer():
    """测试人脸识别器"""
    logging.info("=== 测试人脸识别器 ===")

    # 获取配置文件路径
    config_path = os.path.join(
        root_dir, "configs/model_configs/face_config.yaml")

    try:
        # 尝试读取配置文件
        import yaml
        model_path = None
        known_faces_dir = None

        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                if config and 'recognizer' in config:
                    model_path = config['recognizer'].get('model_path')
                    known_faces_dir = config['recognizer'].get(
                        'known_faces_dir')
                    logging.info(
                        f"从配置文件加载: model_path={model_path}, known_faces_dir={known_faces_dir}")

        # 如果配置文件中没有路径，使用默认路径
        if not model_path:
            model_path = os.path.join(
                root_dir, "data/checkpoints/buffalo_l.onnx")
            logging.info(f"使用默认model_path: {model_path}")

        if not known_faces_dir:
            known_faces_dir = os.path.join(root_dir, "data/known_faces")
            logging.info(f"使用默认known_faces_dir: {known_faces_dir}")

        # 初始化识别器
        recognizer = FaceRecognizer(
            model_path=model_path, known_faces_dir=known_faces_dir)
        logging.info("✓ 成功创建FaceRecognizer实例")

        # 检查模型是否加载
        if recognizer.is_ready():
            logging.info("✓ 人脸识别模型已成功加载")
        else:
            logging.error("✗ 人脸识别模型未加载")
            return False

        # 检查known_faces_metadata是否存在
        metadata_path = os.path.join(
            root_dir, "data/known_faces_metadata.json")
        if os.path.exists(metadata_path):
            try:
                import json
                with open(metadata_path, 'r', encoding='utf-8') as f:
                    recognizer.person_metadata = json.load(f)
                logging.info("✓ 加载了人物元数据")
                if len(recognizer.person_metadata) > 0:
                    logging.info(
                        f"  已有 {len(recognizer.person_metadata)} 个已知人脸")
                    for fid, data in recognizer.person_metadata.items():
                        name = data.get('name', fid)
                        logging.info(f"  - {name} ({fid})")
                else:
                    logging.info("  没有已知人脸记录")
            except Exception as e:
                logging.warning(f"⚠ 读取元数据文件出错: {e}")
        else:
            logging.warning("⚠ 元数据文件不存在: {metadata_path}")

        return True
    except Exception as e:
        logging.error(f"✗ 测试人脸识别器时出错: {e}")
        return False


def test_face_recognition_pipeline():
    """测试完整的人脸识别流程"""
    logging.info("=== 测试人脸识别流程 ===")

    # 1. 获取测试图像
    image, image_path = get_test_image()
    if image is None:
        logging.error("✗ 无法获取测试图像")
        return False

    try:
        # 2. 获取配置
        import yaml
        config_path = os.path.join(
            root_dir, "configs/model_configs/face_config.yaml")
        model_path = os.path.join(root_dir, "data/checkpoints/buffalo_l.onnx")
        known_faces_dir = os.path.join(root_dir, "data/known_faces")

        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                if config and 'recognizer' in config:
                    model_path = config['recognizer'].get(
                        'model_path', model_path)
                    known_faces_dir = config['recognizer'].get(
                        'known_faces_dir', known_faces_dir)

        # 3. 初始化检测器和识别器
        detector = FaceDetector()
        recognizer = FaceRecognizer(
            model_path=model_path, known_faces_dir=known_faces_dir)

        # 4. 加载元数据
        metadata_path = os.path.join(
            root_dir, "data/known_faces_metadata.json")
        if os.path.exists(metadata_path):
            try:
                import json
                with open(metadata_path, 'r', encoding='utf-8') as f:
                    recognizer.person_metadata = json.load(f)
            except Exception as e:
                logging.warning(f"⚠ 读取元数据文件出错: {e}")

        if not recognizer.is_ready():
            logging.error("✗ 人脸识别模型未加载，无法完成识别流程测试")
            return False

        # 5. 人脸检测
        face_boxes = detector.detect(image)

        # 支持两种可能的返回类型
        if hasattr(face_boxes, 'xyxy') and hasattr(face_boxes, 'confidence'):
            # 如果返回的是Detections对象
            boxes = face_boxes.xyxy
            num_faces = len(boxes)
        else:
            # 如果直接返回的是坐标数组
            boxes = face_boxes
            num_faces = len(boxes) if boxes is not None else 0

        if boxes is None or num_faces == 0:
            logging.warning("⚠ 未检测到人脸，无法继续识别流程")
            return False

        logging.info(f"✓ 检测到 {num_faces} 个人脸")

        # 6. 人脸识别
        result_image = image.copy()
        for i, box in enumerate(boxes):
            try:
                # 提取人脸图像
                x1, y1, x2, y2 = map(int, box[:4])
                face_image = image[y1:y2, x1:x2]

                # 计算人脸特征并识别
                start_time = time.time()
                face_id, confidence = recognizer.get_face_id(face_image)
                end_time = time.time()

                # 获取人名
                name = "Unknown"
                if face_id != "Unknown" and face_id in recognizer.person_metadata:
                    name = recognizer.person_metadata[face_id].get(
                        'name', face_id)

                logging.info(
                    f"人脸 #{i+1}: ID = {face_id}, 名称 = {name}, 置信度 = {confidence:.2f} (耗时: {(end_time - start_time)*1000:.1f}ms)")

                # 在图像上绘制识别结果
                color = (0, 255, 0) if face_id != "Unknown" else (0, 0, 255)
                cv2.rectangle(result_image, (x1, y1), (x2, y2), color, 2)

                # 添加文本标签
                label = f"{name} ({confidence:.2f})"
                cv2.putText(result_image, label, (x1, y1-10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

            except Exception as e:
                logging.error(f"处理人脸 #{i+1} 时出错: {e}")

        # 保存标注后的图像
        result_path = os.path.join(os.path.dirname(
            image_path), "face_recognition_result.jpg")
        cv2.imwrite(result_path, result_image)
        logging.info(f"✓ 已保存识别结果图像: {result_path}")

        return True
    except Exception as e:
        logging.error(f"✗ 测试识别流程时出错: {e}")
        return False


def main():
    logging.info("=== 开始测试人脸模块 ===")

    # 测试人脸检测
    detector_success, _ = test_face_detector()

    # 测试人脸识别
    recognizer_success = test_face_recognizer()

    # 测试完整流程
    pipeline_success = test_face_recognition_pipeline()

    # 测试总结
    logging.info("=== 测试结果摘要 ===")
    logging.info(f"人脸检测: {'✓ 通过' if detector_success else '✗ 失败'}")
    logging.info(f"人脸识别器: {'✓ 通过' if recognizer_success else '✗ 失败'}")
    logging.info(f"完整识别流程: {'✓ 通过' if pipeline_success else '✗ 失败'}")

    if detector_success and recognizer_success and pipeline_success:
        logging.info("✅ 全部测试通过")
    else:
        if not detector_success:
            logging.error("❌ 人脸检测器测试失败，需要修复")
        if not recognizer_success:
            logging.error("❌ 人脸识别器测试失败，需要修复")
        if not pipeline_success:
            logging.error("❌ 完整流程测试失败，需要修复")

    logging.info("=== 测试完成 ===")


if __name__ == "__main__":
    main()
