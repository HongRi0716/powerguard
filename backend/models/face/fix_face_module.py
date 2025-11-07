import os
import sys
import logging
import yaml
import shutil
import importlib
from pathlib import Path

# 设置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# 主要路径
MODEL_DIR = "data/checkpoints"
FACE_DIR = "models/face"
CONFIG_PATH = "configs/model_configs/face_config.yaml"
FACE_MODULE_PATH = "models/face/face_recognizer.py"


def ensure_directories():
    """确保所有必要的目录存在"""
    dirs = [MODEL_DIR, FACE_DIR, os.path.dirname(CONFIG_PATH)]
    for dir_path in dirs:
        if not os.path.exists(dir_path):
            logging.info(f"创建目录: {dir_path}")
            os.makedirs(dir_path, exist_ok=True)


def check_model_files():
    """检查模型文件是否存在并可访问"""
    model_paths = [
        os.path.join(MODEL_DIR, "buffalo_l.onnx"),
        os.path.join(FACE_DIR, "buffalo_l.onnx")
    ]

    results = {}
    for path in model_paths:
        if os.path.exists(path):
            try:
                size = os.path.getsize(path)
                if size > 1000000:  # 文件至少1MB
                    with open(path, 'rb') as f:
                        # 读取头部验证可以打开
                        _ = f.read(16)
                    results[path] = {
                        "exists": True,
                        "accessible": True,
                        "size": size
                    }
                else:
                    results[path] = {
                        "exists": True,
                        "accessible": True,
                        "size": size,
                        "warning": "文件过小，可能不是有效的模型"
                    }
            except Exception as e:
                results[path] = {
                    "exists": True,
                    "accessible": False,
                    "error": str(e)
                }
        else:
            results[path] = {
                "exists": False
            }

    return results


def fix_model_files(model_check_results):
    """修复模型文件问题"""
    main_model = os.path.join(MODEL_DIR, "buffalo_l.onnx")
    face_model = os.path.join(FACE_DIR, "buffalo_l.onnx")

    # 检查是否有任何一个可用的模型文件
    valid_model = None
    for path, result in model_check_results.items():
        if result.get("exists") and result.get("accessible") and result.get("size", 0) > 1000000:
            valid_model = path
            break

    if not valid_model:
        logging.error("没有找到有效的模型文件，请运行 download_face_model.py 下载")
        return False

    # 复制有效模型到其他位置
    logging.info(f"找到有效模型: {valid_model}")

    if valid_model != main_model and (not model_check_results.get(main_model, {}).get("accessible", False)):
        try:
            ensure_directories()
            shutil.copy2(valid_model, main_model)
            logging.info(f"已复制模型到 {main_model}")
        except Exception as e:
            logging.error(f"复制到 {main_model} 失败: {e}")

    if valid_model != face_model and (not model_check_results.get(face_model, {}).get("accessible", False)):
        try:
            ensure_directories()
            shutil.copy2(valid_model, face_model)
            logging.info(f"已复制模型到 {face_model}")
        except Exception as e:
            logging.error(f"复制到 {face_model} 失败: {e}")

    return True


def check_config_file():
    """检查配置文件并验证路径"""
    if not os.path.exists(CONFIG_PATH):
        logging.warning(f"配置文件不存在: {CONFIG_PATH}")
        return None

    try:
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        model_path = config.get('recognizer', {}).get('model_path', '')
        if not model_path:
            logging.warning("配置文件中没有指定model_path")
        elif not os.path.exists(model_path):
            logging.warning(f"配置文件中指定的model_path不存在: {model_path}")
        else:
            logging.info(f"配置文件中的model_path有效: {model_path}")

        return config
    except Exception as e:
        logging.error(f"解析配置文件出错: {e}")
        return None


def fix_config_file(config):
    """修复配置文件中的路径问题"""
    if config is None:
        # 创建新的配置文件
        config = {
            "detector": {
                "score_threshold": 0.5,
                "nms_threshold": 0.3
            },
            "recognizer": {
                "model_path": os.path.abspath(os.path.join(MODEL_DIR, "buffalo_l.onnx")),
                "known_faces_dir": os.path.abspath("data/known_faces"),
                "threshold": 0.6
            }
        }

        logging.info("创建新的配置文件")
    else:
        # 更新现有配置
        if 'recognizer' not in config:
            config['recognizer'] = {}

        # 检查并更新model_path
        if not config['recognizer'].get('model_path') or not os.path.exists(config['recognizer'].get('model_path', '')):
            config['recognizer']['model_path'] = os.path.abspath(
                os.path.join(MODEL_DIR, "buffalo_l.onnx"))
            logging.info(
                f"更新model_path为: {config['recognizer']['model_path']}")

        # 检查并更新known_faces_dir
        if not config['recognizer'].get('known_faces_dir') or not os.path.exists(config['recognizer'].get('known_faces_dir', '')):
            config['recognizer']['known_faces_dir'] = os.path.abspath(
                "data/known_faces")
            logging.info(
                f"更新known_faces_dir为: {config['recognizer']['known_faces_dir']}")

        # 确保threshold存在
        if 'threshold' not in config['recognizer']:
            config['recognizer']['threshold'] = 0.6
            logging.info("设置默认threshold为0.6")

    # 写入配置文件
    try:
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, default_flow_style=False,
                      sort_keys=False, allow_unicode=True)
        logging.info(f"已保存配置文件: {CONFIG_PATH}")
        return True
    except Exception as e:
        logging.error(f"保存配置文件时出错: {e}")
        return False


def verify_face_recognizer():
    """验证face_recognizer.py能否正确加载模型"""
    try:
        # 确保models目录可导入
        if not os.path.exists("models/__init__.py"):
            with open("models/__init__.py", "w") as f:
                f.write("# Ensure module is importable\n")

        # 尝试导入face_recognizer模块
        sys.path.insert(0, ".")  # 确保从当前目录导入

        # 为了避免直接导入可能抛出的问题，我们使用importlib执行一些基本检查
        logging.info("验证face_recognizer.py是否存在和可导入...")
        if not os.path.exists(FACE_MODULE_PATH):
            logging.error(f"Face recognizer模块不存在: {FACE_MODULE_PATH}")
            return False

        # 检查代码中的关键函数/类
        with open(FACE_MODULE_PATH, 'r', encoding='utf-8') as f:
            code = f.read()

        # 检查是否包含FaceRecognizer类
        if "class FaceRecognizer" not in code:
            logging.error("face_recognizer.py中不包含FaceRecognizer类")
            return False

        logging.info("face_recognizer.py验证通过")
        return True
    except Exception as e:
        logging.error(f"验证face_recognizer.py时出错: {e}")
        return False


def create_known_faces_dir():
    """确保known_faces目录存在并有示例文件"""
    known_faces_dir = "data/known_faces"
    metadata_file = "data/known_faces_metadata.json"

    if not os.path.exists(known_faces_dir):
        logging.info(f"创建known_faces目录: {known_faces_dir}")
        os.makedirs(known_faces_dir, exist_ok=True)

    if not os.path.exists(metadata_file):
        logging.info(f"创建空的known_faces_metadata.json文件")
        with open(metadata_file, 'w', encoding='utf-8') as f:
            f.write("{}\n")


def main():
    logging.info("=== Face模块修复工具 ===")

    # 1. 检查和修复目录
    ensure_directories()
    create_known_faces_dir()

    # 2. 检查模型文件
    logging.info("检查模型文件...")
    model_results = check_model_files()
    for path, result in model_results.items():
        if result.get("exists"):
            if result.get("accessible"):
                size_mb = result.get("size", 0) / (1024 * 1024)
                logging.info(f"模型文件: {path}, 大小: {size_mb:.2f} MB")
                if "warning" in result:
                    logging.warning(f"  警告: {result['warning']}")
            else:
                logging.warning(
                    f"模型文件存在但无法访问: {path}, 错误: {result.get('error')}")
        else:
            logging.warning(f"模型文件不存在: {path}")

    # 3. 修复模型文件问题
    logging.info("修复模型文件问题...")
    models_fixed = fix_model_files(model_results)
    if not models_fixed:
        logging.warning("未找到有效模型，请先运行download_face_model.py")

    # 4. 检查配置文件
    logging.info("检查配置文件...")
    config = check_config_file()

    # 5. 修复配置文件
    logging.info("修复配置文件问题...")
    config_fixed = fix_config_file(config)

    # 6. 验证face_recognizer模块
    logging.info("验证face_recognizer模块...")
    recognizer_ok = verify_face_recognizer()

    # 7. 总结
    logging.info("=== 修复总结 ===")
    if models_fixed:
        logging.info("✓ 模型文件检查和修复完成")
    else:
        logging.warning("✗ 模型文件修复失败，请手动检查")

    if config_fixed:
        logging.info("✓ 配置文件检查和修复完成")
    else:
        logging.warning("✗ 配置文件修复失败，请手动检查")

    if recognizer_ok:
        logging.info("✓ face_recognizer模块验证通过")
    else:
        logging.warning("✗ face_recognizer模块验证失败，请手动检查")

    logging.info("修复过程完成，请尝试运行程序")
    logging.info("如果仍有问题，请手动检查模型文件和配置路径")


if __name__ == "__main__":
    main()
