import os
import sys
import logging
import yaml
import pathlib
import stat
import time
import cv2
import numpy as np

# 设置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# 添加项目根目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '../..'))
sys.path.insert(0, root_dir)

# 测试目标路径
CONFIG_PATHS = [
    "configs/model_configs/face_config.yaml",  # 配置文件路径
]

MODEL_PATHS = [
    "data/checkpoints/buffalo_l.onnx",  # 配置中指定的相对路径
    "models/face/buffalo_l.onnx",  # 可能的实际位置
    "./models/face/buffalo_l.onnx",
    str(pathlib.Path.cwd() / "models" / "face" / "buffalo_l.onnx"),  # 使用pathlib
]


def load_config(config_path):
    """加载配置文件"""
    logging.info(f"尝试加载配置文件: {config_path}")
    try:
        if not os.path.exists(config_path):
            logging.error(f"配置文件不存在: {config_path}")
            return None

        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
            logging.info(f"成功加载配置文件: {config_path}")
            if 'recognizer' in config and 'model_path' in config['recognizer']:
                logging.info(f"配置的模型路径: {config['recognizer']['model_path']}")
            return config
    except Exception as e:
        logging.error(f"加载配置文件出错: {e}")
        return None


def check_file_existence(file_path):
    """检查文件是否存在"""
    logging.info(f"检查文件是否存在: {file_path}")

    # 标准方法
    exists_standard = os.path.exists(file_path)
    logging.info(f"  标准方法 os.path.exists(): {exists_standard}")

    # 路径规范化
    norm_path = os.path.normpath(file_path)
    exists_norm = os.path.exists(norm_path)
    logging.info(f"  规范化路径 os.path.normpath(): {exists_norm}")

    # 检查文件属性
    try:
        file_stat = os.stat(file_path)
        logging.info(f"  文件模式: {file_stat.st_mode}")
        logging.info(f"  文件大小: {file_stat.st_size} 字节")

        # 检查是否是符号链接
        is_symlink = os.path.islink(file_path)
        logging.info(f"  是否是符号链接: {is_symlink}")
        if is_symlink:
            real_path = os.path.realpath(file_path)
            logging.info(f"  符号链接指向: {real_path}")
            logging.info(f"  实际文件是否存在: {os.path.exists(real_path)}")

    except FileNotFoundError:
        logging.error(f"  文件不存在，无法获取属性")
    except Exception as e:
        logging.error(f"  获取文件属性出错: {e}")

    # Pathlib方法
    try:
        path_obj = pathlib.Path(file_path)
        exists_pathlib = path_obj.exists()
        logging.info(f"  Pathlib方法: {exists_pathlib}")
        if exists_pathlib:
            logging.info(f"  文件大小(Pathlib): {path_obj.stat().st_size} 字节")
            if path_obj.is_symlink():
                logging.info(f"  是符号链接(Pathlib): 指向 {path_obj.resolve()}")
    except Exception as e:
        logging.error(f"  Pathlib检查出错: {e}")

    # 尝试直接打开文件
    try:
        with open(file_path, 'rb') as f:
            file_size = len(f.read())
            logging.info(f"  能够打开文件，大小: {file_size} 字节")
            return True
    except Exception as e:
        logging.error(f"  打开文件出错: {e}")
        return False


def test_face_detector():
    """测试人脸检测器加载和基本功能"""
    logging.info("=== 测试人脸检测器 ===")

    try:
        # 导入人脸检测器
        from models.face.face_detector import FaceDetector

        # 尝试创建实例
        detector = FaceDetector()
        logging.info("✓ 成功创建FaceDetector实例")

        # 创建一个简单的测试图像
        test_img = np.ones((200, 200, 3), dtype=np.uint8) * 200  # 灰色背景
        cv2.circle(test_img, (100, 100), 50, (100, 100, 200), -1)  # 添加简单的圆形

        # 测试检测方法
        logging.info("尝试运行人脸检测...")
        start_time = time.time()
        result = detector.detect(test_img)
        end_time = time.time()
        logging.info(f"检测完成，耗时: {(end_time - start_time)*1000:.1f}ms")

        # 检查返回值
        if result is None:
            logging.info("返回了None (这是预期的，因为测试图像中没有真实人脸)")
        elif hasattr(result, 'xyxy'):
            logging.info(f"返回了Detections对象，检测到 {len(result.xyxy)} 个人脸")
        else:
            logging.info(f"返回了数组，包含 {len(result) if result else 0} 个人脸")

        return True
    except ImportError as e:
        logging.error(f"✗ 导入FaceDetector失败: {e}")
        return False
    except Exception as e:
        logging.error(f"✗ 测试FaceDetector时出错: {e}")
        return False


def test_face_recognizer(model_path=None, known_faces_dir=None):
    """测试人脸识别器加载和基本功能"""
    logging.info("=== 测试人脸识别器 ===")

    if not model_path:
        # 尝试从配置中获取模型路径
        config = load_config("configs/model_configs/face_config.yaml")
        if config and 'recognizer' in config and 'model_path' in config['recognizer']:
            model_path = config['recognizer']['model_path']
            logging.info(f"从配置中获取模型路径: {model_path}")
        else:
            # 尝试所有可能的路径
            for path in MODEL_PATHS:
                if os.path.exists(path):
                    model_path = path
                    logging.info(f"找到模型路径: {model_path}")
                    break

            if not model_path:
                logging.error("未找到有效的模型路径")
                return False

    if not known_faces_dir:
        known_faces_dir = os.path.join(root_dir, "data/known_faces")
        if not os.path.exists(known_faces_dir):
            os.makedirs(known_faces_dir, exist_ok=True)
            logging.info(f"创建known_faces目录: {known_faces_dir}")

    try:
        # 导入人脸识别器
        from models.face.face_recognizer import FaceRecognizer

        # 尝试创建实例
        logging.info(f"使用模型路径: {model_path}")
        logging.info(f"使用已知人脸目录: {known_faces_dir}")
        recognizer = FaceRecognizer(
            model_path=model_path, known_faces_dir=known_faces_dir)

        # 检查模型是否加载成功
        if recognizer.is_ready():
            logging.info("✓ 人脸识别模型加载成功")
        else:
            logging.error("✗ 人脸识别模型加载失败")
            return False

        # 创建一个简单的测试图像
        test_img = np.ones((112, 112, 3), dtype=np.uint8) * 200  # 灰色背景
        cv2.circle(test_img, (56, 56), 30, (100, 100, 200), -1)  # 添加简单的圆形

        # 测试特征提取
        logging.info("尝试提取人脸特征...")
        start_time = time.time()
        embedding = recognizer.get_embedding(test_img)
        end_time = time.time()

        if embedding is None:
            logging.warning("特征提取返回None (可能是因为模型需要真实人脸)")
        else:
            logging.info(
                f"特征提取成功，维度: {embedding.shape}, 耗时: {(end_time - start_time)*1000:.1f}ms")

        # 如果已经有get_face_id方法，也测试它
        if hasattr(recognizer, 'get_face_id'):
            logging.info("尝试进行人脸识别...")
            start_time = time.time()
            face_id, confidence = recognizer.get_face_id(test_img)
            end_time = time.time()
            logging.info(
                f"人脸识别结果: ID = {face_id}, 置信度 = {confidence:.2f}, 耗时: {(end_time - start_time)*1000:.1f}ms")

        return True
    except ImportError as e:
        logging.error(f"✗ 导入FaceRecognizer失败: {e}")
        return False
    except Exception as e:
        logging.error(f"✗ 测试FaceRecognizer时出错: {e}")
        return False


def test_metadata():
    """测试人脸元数据加载"""
    metadata_path = os.path.join(root_dir, "data/known_faces_metadata.json")
    logging.info(f"测试元数据文件: {metadata_path}")

    try:
        if not os.path.exists(metadata_path):
            import json
            # 创建一个空的元数据文件
            with open(metadata_path, 'w', encoding='utf-8') as f:
                json.dump({}, f)
            logging.info(f"创建了空的元数据文件: {metadata_path}")
            return True

        import json
        with open(metadata_path, 'r', encoding='utf-8') as f:
            metadata = json.load(f)

        logging.info(f"成功加载元数据，包含 {len(metadata)} 个人物条目")
        if metadata:
            for person_id, data in metadata.items():
                name = data.get('name', person_id)
                logging.info(f"  - {name} ({person_id})")

        return True
    except Exception as e:
        logging.error(f"测试元数据时出错: {e}")
        return False


def main():
    logging.info("=== Face模型测试开始 ===")
    logging.info(f"当前工作目录: {os.getcwd()}")

    # 第1部分：检查文件和配置（原有功能）
    logging.info("### 文件和配置检查 ###")

    # 检查配置文件
    for config_path in CONFIG_PATHS:
        config = load_config(config_path)

    # 检查模型文件
    for model_path in MODEL_PATHS:
        check_file_existence(model_path)

    # 特别检查数据/检查点目录中的buffalo_l.onnx文件
    special_path = "data/checkpoints/buffalo_l.onnx"
    logging.info(f"特别检查符号链接: {special_path}")
    try:
        if os.path.exists(special_path):
            is_link = os.path.islink(special_path)
            logging.info(f"  文件存在，是否是符号链接: {is_link}")
            if is_link:
                target = os.readlink(special_path)
                real_path = os.path.realpath(special_path)
                logging.info(f"  符号链接目标: {target}")
                logging.info(f"  实际路径: {real_path}")
                logging.info(f"  目标文件是否存在: {os.path.exists(real_path)}")

                # 尝试创建一个有效的链接
                if not os.path.exists(real_path):
                    logging.info("  尝试创建一个新的有效链接...")
                    # 删除错误的链接
                    os.remove(special_path)

                    # 尝试找到可用的buffalo_l.onnx
                    for path in MODEL_PATHS:
                        if os.path.exists(path) and not os.path.islink(path):
                            # 创建新的符号链接
                            target_path = os.path.abspath(path)
                            try:
                                os.symlink(target_path, special_path)
                                logging.info(f"  已创建新的符号链接到: {target_path}")
                                break
                            except Exception as e:
                                logging.error(f"  创建新符号链接失败: {e}")
        else:
            logging.info("  文件不存在，无法检查符号链接")
    except Exception as e:
        logging.error(f"  检查符号链接时出错: {e}")

    # 检查配置中的模型路径
    config = load_config(CONFIG_PATHS[0])
    if config and 'recognizer' in config and 'model_path' in config['recognizer']:
        model_path = config['recognizer']['model_path']
        logging.info(f"检查配置中指定的模型路径: {model_path}")
        check_file_existence(model_path)

    # 第2部分：测试模块功能
    logging.info("\n### 模块功能测试 ###")

    # 测试元数据
    metadata_test = test_metadata()

    # 测试人脸检测器
    detector_test = test_face_detector()

    # 测试人脸识别器
    model_path = None
    if config and 'recognizer' in config and 'model_path' in config['recognizer']:
        model_path = config['recognizer']['model_path']
        if not os.path.exists(model_path):
            for path in MODEL_PATHS:
                if os.path.exists(path):
                    model_path = path
                    break

    recognizer_test = test_face_recognizer(model_path)

    # 测试结果汇总
    logging.info("\n=== 测试结果摘要 ===")
    logging.info(f"元数据测试: {'✓ 通过' if metadata_test else '✗ 失败'}")
    logging.info(f"人脸检测器: {'✓ 通过' if detector_test else '✗ 失败'}")
    logging.info(f"人脸识别器: {'✓ 通过' if recognizer_test else '✗ 失败'}")

    if metadata_test and detector_test and recognizer_test:
        logging.info("✅ 全部测试通过")
    else:
        if not metadata_test:
            logging.error("❌ 元数据测试失败")
        if not detector_test:
            logging.error("❌ 人脸检测器测试失败")
        if not recognizer_test:
            logging.error("❌ 人脸识别器测试失败")

    logging.info("=== Face模型测试结束 ===")


if __name__ == "__main__":
    main()
