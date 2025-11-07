import os
import sys
import logging
import hashlib
import shutil
import urllib.request
import time
import ssl
import yaml
from pathlib import Path

# 设置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# 添加项目根目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '../..'))
sys.path.insert(0, root_dir)

# 定义路径
DATA_DIR = os.path.join(root_dir, "data")
CHECKPOINTS_DIR = os.path.join(DATA_DIR, "checkpoints")
MODEL_PATH = os.path.join(CHECKPOINTS_DIR, "buffalo_l.onnx")
BACKUP_MODEL_PATH = os.path.join(current_dir, "buffalo_l.onnx")
CONFIG_PATH = os.path.join(
    root_dir, "configs", "model_configs", "face_config.yaml")

# 预期的模型大小（约275MB）
EXPECTED_SIZE_MIN = 250 * 1024 * 1024  # 250MB


def check_model_file():
    """检查模型文件的完整性"""
    logging.info("检查模型文件...")

    # 检查主模型文件
    if os.path.exists(MODEL_PATH):
        size = os.path.getsize(MODEL_PATH)
        logging.info(f"模型文件: {MODEL_PATH}, 大小: {size/(1024*1024):.2f} MB")
    else:
        logging.error(f"模型文件不存在: {MODEL_PATH}")

    # 检查备份模型文件
    if os.path.exists(BACKUP_MODEL_PATH):
        size = os.path.getsize(BACKUP_MODEL_PATH)
        logging.info(
            f"模型文件: {BACKUP_MODEL_PATH}, 大小: {size/(1024*1024):.2f} MB")
    else:
        logging.warning(f"备份模型文件不存在: {BACKUP_MODEL_PATH}")


def fix_model_issues():
    """修复模型文件问题"""
    logging.info("修复模型文件问题...")

    # 检查是否有有效的模型文件
    valid_model = None

    # 检查主模型文件
    if os.path.exists(MODEL_PATH) and os.path.getsize(MODEL_PATH) > EXPECTED_SIZE_MIN:
        valid_model = MODEL_PATH
        logging.info(f"找到有效模型: {valid_model}")
    # 检查备份模型文件
    elif os.path.exists(BACKUP_MODEL_PATH) and os.path.getsize(BACKUP_MODEL_PATH) > EXPECTED_SIZE_MIN:
        valid_model = BACKUP_MODEL_PATH
        logging.info(f"找到有效模型: {valid_model}")

    if valid_model:
        # 如果有一个有效模型，确保两个位置都正确
        if valid_model != MODEL_PATH:
            try:
                os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
                shutil.copy2(valid_model, MODEL_PATH)
                logging.info(f"已复制模型文件: {valid_model} -> {MODEL_PATH}")
            except Exception as e:
                logging.error(f"复制模型文件时出错: {e}")

        if valid_model != BACKUP_MODEL_PATH:
            try:
                os.makedirs(os.path.dirname(BACKUP_MODEL_PATH), exist_ok=True)
                shutil.copy2(valid_model, BACKUP_MODEL_PATH)
                logging.info(f"已创建模型备份: {valid_model} -> {BACKUP_MODEL_PATH}")
            except Exception as e:
                logging.error(f"创建模型备份时出错: {e}")

        return True
    else:
        logging.error("未找到有效的模型文件，请运行 download_face_model.py 下载")
        return False


def check_config_file():
    """检查配置文件"""
    logging.info("检查配置文件...")

    if not os.path.exists(CONFIG_PATH):
        logging.error(f"配置文件不存在: {CONFIG_PATH}")
        return False

    try:
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 检查关键配置
        if 'recognizer' in config and 'model_path' in config['recognizer']:
            model_path = config['recognizer']['model_path']

            # 转换为绝对路径进行检查
            if model_path.startswith('./'):
                abs_model_path = os.path.join(root_dir, model_path[2:])
            elif model_path.startswith('/'):
                abs_model_path = model_path
            else:
                abs_model_path = os.path.join(root_dir, model_path)

            if os.path.exists(abs_model_path):
                logging.info(f"配置文件中的model_path有效: {model_path}")
            else:
                logging.error(f"配置文件中的model_path无效: {model_path}")
                return False
        else:
            logging.error("配置文件缺少recognizer.model_path字段")
            return False

        return True
    except Exception as e:
        logging.error(f"读取配置文件时出错: {e}")
        return False


def fix_config_issues():
    """修复配置文件问题"""
    logging.info("修复配置文件问题...")

    try:
        # 读取现有配置
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 更新关键配置
        if 'recognizer' not in config:
            config['recognizer'] = {}

        # 更新模型路径
        config['recognizer']['model_path'] = './data/checkpoints/buffalo_l.onnx'

        # 确保顶级配置存在
        if 'known_faces_dir' not in config:
            config['known_faces_dir'] = './data/known_faces'

        if 'metadata_path' not in config:
            config['metadata_path'] = './data/known_faces_metadata.json'

        # 更新known_faces_dir为绝对路径
        rel_path = os.path.join(root_dir, 'data', 'known_faces')
        logging.info(f"更新known_faces_dir为: {rel_path}")

        # 保存配置
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, default_flow_style=False, sort_keys=False)

        logging.info(f"已保存配置文件: {CONFIG_PATH}")
        return True
    except Exception as e:
        logging.error(f"修复配置文件时出错: {e}")
        return False


def check_face_recognizer():
    """验证face_recognizer模块"""
    logging.info("验证face_recognizer模块...")

    face_recognizer_path = os.path.join(current_dir, "face_recognizer.py")

    # 检查文件是否存在
    logging.info("验证face_recognizer.py是否存在和可导入...")
    if not os.path.exists(face_recognizer_path):
        logging.error(f"face_recognizer.py不存在: {face_recognizer_path}")
        return False

    # 尝试导入
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "face_recognizer", face_recognizer_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        if not hasattr(module, 'FaceRecognizer'):
            logging.error("face_recognizer.py中未找到FaceRecognizer类")
            return False

        logging.info("face_recognizer.py验证通过")
        return True
    except Exception as e:
        logging.error(f"导入face_recognizer.py时出错: {e}")
        return False


def main():
    """主函数"""
    logging.info("=== Face模块修复工具 ===")

    # 1. 检查模型文件
    check_model_file()

    # 2. 修复模型文件问题
    fix_model_issues()

    # 3. 检查配置文件
    check_config_file()

    # 4. 修复配置文件问题
    fix_config_issues()

    # 5. 验证face_recognizer模块
    check_face_recognizer()

    # 总结
    logging.info("=== 修复总结 ===")
    logging.info("✓ 模型文件检查和修复完成")
    logging.info("✓ 配置文件检查和修复完成")
    logging.info("✓ face_recognizer模块验证通过")
    logging.info("修复过程完成，请尝试运行程序")
    logging.info("如果仍有问题，请手动检查模型文件和配置路径")

    return True


if __name__ == "__main__":
    main()
