import os
import sys
import logging
import argparse
import json
import cv2
import time
from pathlib import Path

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


def load_config():
    """加载face_config.yaml配置文件"""
    try:
        import yaml
        config_path = os.path.join(
            root_dir, "configs/model_configs/face_config.yaml")
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                return config
        else:
            logging.error(f"配置文件不存在: {config_path}")
            return None
    except Exception as e:
        logging.error(f"加载配置文件出错: {e}")
        return None


def ensure_directories():
    """确保所需目录存在"""
    directories = [
        os.path.join(root_dir, "data/checkpoints"),
        os.path.join(root_dir, "data/known_faces"),
        os.path.join(root_dir, "data/face_images"),
        os.path.join(root_dir, "data/results")
    ]

    for directory in directories:
        if not os.path.exists(directory):
            logging.info(f"创建目录: {directory}")
            os.makedirs(directory, exist_ok=True)


def create_person_directory(person_id):
    """创建人物ID对应的图像目录"""
    face_images_dir = os.path.join(root_dir, "data/face_images", person_id)
    if not os.path.exists(face_images_dir):
        logging.info(f"创建人脸图像目录: {face_images_dir}")
        os.makedirs(face_images_dir, exist_ok=True)
    return face_images_dir


def capture_face_images(person_id, num_images=5):
    """使用摄像头捕获人脸图像"""
    face_images_dir = create_person_directory(person_id)

    # 初始化人脸检测器
    detector = FaceDetector()

    # 初始化摄像头
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        logging.error("无法打开摄像头")
        return []

    captured_images = []
    image_count = 0

    logging.info(f"准备捕获 {num_images} 张人脸图像...")
    logging.info("按下空格键捕获图像，按下ESC键退出")

    while image_count < num_images:
        ret, frame = cap.read()
        if not ret:
            logging.error("无法从摄像头读取图像")
            break

        # 检测人脸
        face_results = detector.detect(frame)

        # 处理检测结果
        has_faces = False
        if hasattr(face_results, 'xyxy') and len(face_results.xyxy) > 0:
            has_faces = True
            boxes = face_results.xyxy
        elif face_results is not None and len(face_results) > 0:
            has_faces = True
            boxes = face_results

        # 在图像上标记人脸
        display_frame = frame.copy()
        if has_faces:
            for box in boxes:
                x1, y1, x2, y2 = map(int, box[:4])
                cv2.rectangle(display_frame, (x1, y1),
                              (x2, y2), (0, 255, 0), 2)

        # 显示图像
        cv2.putText(display_frame, f"已捕获: {image_count}/{num_images}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.putText(display_frame, "空格: 捕获 | ESC: 退出", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.imshow("人脸捕获", display_frame)

        key = cv2.waitKey(1)
        if key == 27:  # ESC键
            break
        elif key == 32 and has_faces:  # 空格键
            # 保存图像
            timestamp = int(time.time())
            image_path = os.path.join(
                face_images_dir, f"{person_id}_{timestamp}.jpg")
            cv2.imwrite(image_path, frame)
            captured_images.append(image_path)
            image_count += 1
            logging.info(f"已捕获图像 {image_count}/{num_images}: {image_path}")
            time.sleep(0.5)  # 防止连续捕获

    # 释放资源
    cap.release()
    cv2.destroyAllWindows()

    return captured_images


def register_face_from_images(person_id, name, role, image_paths, authorized_zones=None):
    """从指定的图像路径注册人脸"""
    config = load_config()
    model_path = os.path.join(root_dir, "data/checkpoints/buffalo_l.onnx")
    known_faces_dir = os.path.join(root_dir, "data/known_faces")

    if config and 'recognizer' in config:
        if 'model_path' in config['recognizer']:
            model_path = config['recognizer']['model_path']
        if 'known_faces_dir' in config['recognizer']:
            known_faces_dir = config['recognizer']['known_faces_dir']

    # 确保路径存在
    if not os.path.exists(model_path):
        logging.error(f"模型文件不存在: {model_path}")
        logging.info("请先运行 python models/face/download_face_model.py 下载模型")
        return False

    os.makedirs(known_faces_dir, exist_ok=True)

    # 初始化人脸识别器
    recognizer = FaceRecognizer(
        model_path=model_path, known_faces_dir=known_faces_dir)

    if not recognizer.is_ready():
        logging.error("人脸识别模型未正确加载")
        return False

    if len(image_paths) < 1:
        logging.error("没有提供人脸图像")
        return False

    # 创建元数据
    metadata_entry = {
        "name": name,
        "role": role,
        "authorized_zones": authorized_zones or [],
        "registration_time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "last_update": time.strftime("%Y-%m-%dT%H:%M:%S")
    }

    metadata_path = os.path.join(root_dir, "data/known_faces_metadata.json")

    # 注册人脸
    logging.info(f"正在注册人脸: ID={person_id}, 姓名={name}, 角色={role}")
    success = recognizer.add_new_known_face(
        person_id=person_id,
        image_paths=image_paths,
        metadata_path=metadata_path,
        metadata_entry=metadata_entry
    )

    if success:
        logging.info(f"✓ 成功注册人脸: {person_id}")
    else:
        logging.error(f"✗ 注册人脸失败: {person_id}")

    return success


def list_known_faces():
    """列出所有已知人脸"""
    metadata_path = os.path.join(root_dir, "data/known_faces_metadata.json")
    if not os.path.exists(metadata_path):
        logging.info("没有找到元数据文件，没有已注册的人脸")
        return

    try:
        with open(metadata_path, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

        if not metadata:
            logging.info("元数据文件为空，没有已注册的人脸")
            return

        logging.info("=== 已注册的人脸 ===")
        for person_id, data in metadata.items():
            name = data.get('name', person_id)
            role = data.get('role', '未指定')
            zones = ', '.join(data.get('authorized_zones', [])) or '无'
            reg_time = data.get('registration_time', '未知')

            logging.info(f"ID: {person_id}")
            logging.info(f"  姓名: {name}")
            logging.info(f"  角色: {role}")
            logging.info(f"  授权区域: {zones}")
            logging.info(f"  注册时间: {reg_time}")
            logging.info("---------------------")

    except Exception as e:
        logging.error(f"读取元数据文件出错: {e}")


def remove_known_face(person_id):
    """删除指定ID的已知人脸"""
    config = load_config()
    model_path = os.path.join(root_dir, "data/checkpoints/buffalo_l.onnx")
    known_faces_dir = os.path.join(root_dir, "data/known_faces")

    if config and 'recognizer' in config:
        if 'model_path' in config['recognizer']:
            model_path = config['recognizer']['model_path']
        if 'known_faces_dir' in config['recognizer']:
            known_faces_dir = config['recognizer']['known_faces_dir']

    # 初始化人脸识别器
    recognizer = FaceRecognizer(
        model_path=model_path, known_faces_dir=known_faces_dir)

    metadata_path = os.path.join(root_dir, "data/known_faces_metadata.json")
    if not os.path.exists(metadata_path):
        logging.error("元数据文件不存在")
        return False

    # 检查ID是否存在
    try:
        with open(metadata_path, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

        if person_id not in metadata:
            logging.error(f"未找到ID: {person_id}")
            return False

        name = metadata[person_id].get('name', person_id)
        logging.info(f"正在删除人脸: ID={person_id}, 姓名={name}")

    except Exception as e:
        logging.error(f"读取元数据文件出错: {e}")
        return False

    # 删除人脸
    success = recognizer.remove_known_face(person_id, metadata_path)

    if success:
        logging.info(f"✓ 成功删除人脸: {person_id}")

        # 尝试删除图像目录
        face_images_dir = os.path.join(root_dir, "data/face_images", person_id)
        if os.path.exists(face_images_dir):
            try:
                import shutil
                shutil.rmtree(face_images_dir)
                logging.info(f"✓ 已删除图像目录: {face_images_dir}")
            except Exception as e:
                logging.warning(f"删除图像目录出错: {e}")
    else:
        logging.error(f"✗ 删除人脸失败: {person_id}")

    return success


def main():
    parser = argparse.ArgumentParser(description="人脸注册与管理工具")

    subparsers = parser.add_subparsers(dest="command", help="命令")

    # 注册人脸命令
    register_parser = subparsers.add_parser("register", help="注册新人脸")
    register_parser.add_argument("--id", required=True, help="人物ID")
    register_parser.add_argument("--name", required=True, help="人物姓名")
    register_parser.add_argument("--role", default="员工", help="人物角色(默认: 员工)")
    register_parser.add_argument(
        "--zones", nargs="+", default=[], help="授权区域列表")
    register_parser.add_argument("--images-dir", help="包含人脸图像的目录")
    register_parser.add_argument(
        "--capture", action="store_true", help="使用摄像头捕获图像")
    register_parser.add_argument(
        "--num-images", type=int, default=5, help="要捕获的图像数量(默认: 5)")

    # 列出人脸命令
    list_parser = subparsers.add_parser("list", help="列出所有已注册的人脸")

    # 删除人脸命令
    remove_parser = subparsers.add_parser("remove", help="删除已注册的人脸")
    remove_parser.add_argument("--id", required=True, help="要删除的人物ID")

    args = parser.parse_args()

    ensure_directories()

    if args.command == "register":
        if args.capture:
            # 使用摄像头捕获图像
            image_paths = capture_face_images(args.id, args.num_images)
            if not image_paths:
                logging.error("未捕获到任何图像")
                return
        elif args.images_dir:
            # 使用指定目录中的图像
            if not os.path.exists(args.images_dir):
                logging.error(f"指定的目录不存在: {args.images_dir}")
                return

            image_paths = [
                os.path.join(args.images_dir, f) for f in os.listdir(args.images_dir)
                if f.lower().endswith(('.jpg', '.jpeg', '.png'))
            ]

            if not image_paths:
                logging.error(f"在指定目录中未找到图像: {args.images_dir}")
                return
        else:
            # 如果既未指定捕获也未指定目录，则创建一个空目录
            face_dir = create_person_directory(args.id)
            logging.info(f"已创建人脸图像目录: {face_dir}")
            logging.info("请将人脸图像放入该目录，然后再次运行注册命令")
            return

        # 注册人脸
        register_face_from_images(
            args.id, args.name, args.role, image_paths, args.zones)

    elif args.command == "list":
        list_known_faces()

    elif args.command == "remove":
        remove_known_face(args.id)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
