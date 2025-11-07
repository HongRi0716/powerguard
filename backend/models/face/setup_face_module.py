import os
import sys
import logging
import json
import yaml
import shutil
import importlib.util
from pathlib import Path

# 设置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# 添加项目根目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '../..'))
sys.path.insert(0, root_dir)

# 定义关键路径
DATA_DIR = os.path.join(root_dir, "data")
CHECKPOINTS_DIR = os.path.join(DATA_DIR, "checkpoints")
MODEL_PATH = os.path.join(CHECKPOINTS_DIR, "buffalo_l.onnx")
BACKUP_MODEL_PATH = os.path.join(current_dir, "buffalo_l.onnx")
CONFIG_DIR = os.path.join(root_dir, "configs", "model_configs")
CONFIG_PATH = os.path.join(CONFIG_DIR, "face_config.yaml")
METADATA_PATH = os.path.join(DATA_DIR, "known_faces_metadata.json")


def ensure_directories():
    """确保所有必要的目录存在"""
    directories = [DATA_DIR, CHECKPOINTS_DIR, CONFIG_DIR,
                   os.path.join(DATA_DIR, "known_faces")]

    for directory in directories:
        if not os.path.exists(directory):
            logging.info(f"创建目录: {directory}")
            os.makedirs(directory, exist_ok=True)
        else:
            logging.debug(f"目录已存在: {directory}")

    return True


def create_default_config():
    """创建默认的Face模块配置文件（如果不存在）"""
    if os.path.exists(CONFIG_PATH):
        logging.info(f"配置文件已存在: {CONFIG_PATH}")
        return True

    logging.info(f"创建默认配置文件: {CONFIG_PATH}")

    default_config = {
        "detector": {
            "backend": "retinaface",
            "model_path": None,  # 使用默认内部模型
            "threshold": 0.5,
            "device": "cuda" if is_cuda_available() else "cpu",
            "align": True
        },
        "recognizer": {
            "backend": "arcface",
            "model_path": "./data/checkpoints/buffalo_l.onnx",
            "threshold": 0.45,
            "device": "cuda" if is_cuda_available() else "cpu"
        },
        "known_faces_dir": "./data/known_faces",
        "metadata_path": "./data/known_faces_metadata.json",
        "enable_face_recognition": True,
        "enable_face_tracking": True
    }

    try:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            yaml.dump(default_config, f,
                      default_flow_style=False, sort_keys=False)
        return True
    except Exception as e:
        logging.error(f"创建配置文件时出错: {e}")
        return False


def create_metadata_file():
    """创建人脸元数据文件（如果不存在）"""
    if os.path.exists(METADATA_PATH):
        # 检查现有文件是否有faces字段
        try:
            with open(METADATA_PATH, 'r', encoding='utf-8') as f:
                metadata = json.load(f)

            if "faces" not in metadata:
                logging.warning(f"元数据文件缺少faces字段，将更新文件")
                metadata["faces"] = {}
                with open(METADATA_PATH, 'w', encoding='utf-8') as f:
                    json.dump(metadata, f, indent=2, ensure_ascii=False)
                logging.info(f"已更新元数据文件: {METADATA_PATH}")
            else:
                logging.info(f"元数据文件已存在且包含faces字段: {METADATA_PATH}")
            return True
        except Exception as e:
            logging.error(f"读取/更新元数据文件时出错: {e}")
            # 如果读取失败，尝试创建新文件
            pass

    logging.info(f"创建默认元数据文件: {METADATA_PATH}")

    default_metadata = {
        "faces": {}
    }

    try:
        os.makedirs(os.path.dirname(METADATA_PATH), exist_ok=True)
        with open(METADATA_PATH, 'w', encoding='utf-8') as f:
            json.dump(default_metadata, f, indent=2, ensure_ascii=False)
        logging.info(f"成功创建元数据文件: {METADATA_PATH}")
        return True
    except Exception as e:
        logging.error(f"创建元数据文件时出错: {e}")
        return False


def fix_model_paths():
    """检查并修复模型路径"""
    # 检查模型文件是否存在
    if os.path.exists(MODEL_PATH):
        logging.info(f"模型文件存在: {MODEL_PATH}")
        return True

    logging.warning(f"模型文件不存在: {MODEL_PATH}")

    # 检查备份文件
    if os.path.exists(BACKUP_MODEL_PATH):
        logging.info(f"使用备份模型文件: {BACKUP_MODEL_PATH}")
        try:
            shutil.copy2(BACKUP_MODEL_PATH, MODEL_PATH)
            logging.info(f"成功复制模型文件: {BACKUP_MODEL_PATH} -> {MODEL_PATH}")
            return True
        except Exception as e:
            logging.error(f"复制备份模型时出错: {e}")

    # 如果备份也不存在，尝试下载
    logging.warning("未找到模型文件，将尝试下载")
    return False


def run_download_model():
    """运行模型下载脚本"""
    logging.info("运行模型下载脚本")

    download_script = os.path.join(current_dir, "download_face_model.py")
    if not os.path.exists(download_script):
        logging.error(f"下载脚本不存在: {download_script}")
        return False

    try:
        # 准备执行脚本
        spec = importlib.util.spec_from_file_location(
            "download_module", download_script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        # 执行主函数
        if hasattr(module, 'main'):
            success = module.main()
            if success:
                logging.info("模型下载成功")
                return True
            else:
                logging.error("模型下载失败")
                return False
        else:
            logging.error("下载脚本缺少main函数")
            return False
    except Exception as e:
        logging.error(f"执行下载脚本时出错: {e}")
        return False


def run_fix_module():
    """运行模型修复脚本（如果存在）"""
    fix_script = os.path.join(current_dir, "fix_face_module.py")

    if not os.path.exists(fix_script):
        logging.info("未找到修复脚本，跳过修复步骤")
        return True

    logging.info("运行模型修复脚本")
    try:
        # 准备执行脚本
        spec = importlib.util.spec_from_file_location("fix_module", fix_script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        # 执行主函数
        if hasattr(module, 'main'):
            success = module.main()
            logging.info(f"修复脚本执行{'成功' if success else '失败'}")
            return success
        else:
            logging.warning("修复脚本缺少main函数")
            return False
    except Exception as e:
        logging.error(f"执行修复脚本时出错: {e}")
        return False


def run_test_model():
    """测试人脸识别模型是否正常工作"""
    logging.info("测试人脸识别模型")

    try:
        # 尝试导入insightface模块
        import_result = import_module("insightface")
        if not import_result:
            logging.error("无法导入insightface模块，请确保安装了正确的依赖")
            return False

        # 检查face_recognizer.py是否存在
        face_recognizer_path = os.path.join(current_dir, "face_recognizer.py")
        if not os.path.exists(face_recognizer_path):
            logging.error(f"人脸识别器不存在: {face_recognizer_path}")
            return False

        # 尝试导入FaceRecognizer类
        spec = importlib.util.spec_from_file_location(
            "face_recognizer", face_recognizer_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        if not hasattr(module, 'FaceRecognizer'):
            logging.error("face_recognizer.py中未找到FaceRecognizer类")
            return False

        # 尝试初始化FaceRecognizer
        try:
            recognizer = module.FaceRecognizer(config_path=CONFIG_PATH)
            logging.info("FaceRecognizer初始化成功")

            # 检查必要的方法
            required_methods = ['detect_faces', 'recognize_face']
            for method in required_methods:
                if not hasattr(recognizer, method):
                    logging.error(f"FaceRecognizer缺少必要的方法: {method}")
                    return False

            logging.info("FaceRecognizer包含所有必要的方法")
            return True
        except Exception as e:
            logging.error(f"初始化FaceRecognizer时出错: {e}")
            return False
    except Exception as e:
        logging.error(f"测试模型时出错: {e}")
        return False


def check_get_face_id_method():
    """检查并确保FaceRecognizer类有get_face_id方法"""
    face_recognizer_path = os.path.join(current_dir, "face_recognizer.py")
    if not os.path.exists(face_recognizer_path):
        logging.error(f"人脸识别器不存在: {face_recognizer_path}")
        return False

    try:
        # 读取文件内容
        with open(face_recognizer_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 检查是否已经有get_face_id方法
        if "def get_face_id" in content:
            logging.info("FaceRecognizer已包含get_face_id方法")
            return True

        # 如果没有，添加get_face_id方法
        logging.info("FaceRecognizer缺少get_face_id方法，添加中...")

        # 查找类定义结束的位置
        lines = content.split('\n')
        class_end_idx = len(lines)

        for i in range(len(lines)):
            if lines[i].startswith("class FaceRecognizer"):
                # 从类定义开始向后找，直到找到一个不是方法或内部类的行
                for j in range(i+1, len(lines)):
                    if (j == len(lines) - 1 or
                            (lines[j].strip() and not lines[j].startswith(" ") and not lines[j].startswith("\t"))):
                        class_end_idx = j
                        break

        # 添加get_face_id方法
        get_face_id_method = '''
    def get_face_id(self, face_embedding, threshold=None):
        """根据人脸特征向量获取匹配的ID"""
        if threshold is None:
            threshold = self.config["recognizer"]["threshold"]
            
        best_match = None
        best_similarity = -1
        
        for face_id, stored_embedding in self.known_face_embeddings.items():
            similarity = self._calculate_similarity(face_embedding, stored_embedding)
            if similarity > threshold and similarity > best_similarity:
                best_similarity = similarity
                best_match = face_id
                
        return best_match, best_similarity if best_match else None, 0.0
        '''

        # 插入方法
        new_lines = lines[:class_end_idx] + \
            [get_face_id_method] + lines[class_end_idx:]
        new_content = '\n'.join(new_lines)

        # 写回文件
        with open(face_recognizer_path, 'w', encoding='utf-8') as f:
            f.write(new_content)

        logging.info("成功添加get_face_id方法")
        return True
    except Exception as e:
        logging.error(f"检查/添加get_face_id方法时出错: {e}")
        return False


def import_module(module_name):
    """尝试导入模块，如果失败则返回False"""
    try:
        __import__(module_name)
        return True
    except ImportError:
        return False


def is_cuda_available():
    """检查CUDA是否可用"""
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False


def verify_setup():
    """验证设置是否完成"""
    logging.info("验证Face模块设置")

    checks = [
        {
            "name": "配置目录",
            "path": CONFIG_DIR,
            "is_dir": True,
            "required": True
        },
        {
            "name": "配置文件",
            "path": CONFIG_PATH,
            "is_dir": False,
            "required": True
        },
        {
            "name": "数据目录",
            "path": DATA_DIR,
            "is_dir": True,
            "required": True
        },
        {
            "name": "模型文件",
            "path": MODEL_PATH,
            "is_dir": False,
            "required": True
        },
        {
            "name": "元数据文件",
            "path": METADATA_PATH,
            "is_dir": False,
            "required": True
        },
        {
            "name": "已知人脸目录",
            "path": os.path.join(DATA_DIR, "known_faces"),
            "is_dir": True,
            "required": True
        }
    ]

    all_passed = True

    for check in checks:
        exists = os.path.exists(check["path"])
        is_dir = os.path.isdir(check["path"]) if exists else False
        is_file = os.path.isfile(check["path"]) if exists else False

        passed = exists and ((check["is_dir"] and is_dir) or (
            not check["is_dir"] and is_file))

        status = "✓" if passed else "✗"
        logging.info(f"{status} {check['name']}: {check['path']}")

        if not passed and check["required"]:
            all_passed = False

    # 检查配置文件内容
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)

            # 检查关键配置字段
            required_keys = ["detector", "recognizer",
                             "known_faces_dir", "metadata_path"]
            for key in required_keys:
                if key not in config:
                    logging.error(f"配置文件缺少关键字段: {key}")
                    all_passed = False
        except Exception as e:
            logging.error(f"读取配置文件时出错: {e}")
            all_passed = False

    # 检查元数据文件内容
    if os.path.exists(METADATA_PATH):
        try:
            with open(METADATA_PATH, 'r', encoding='utf-8') as f:
                metadata = json.load(f)

            if "faces" not in metadata:
                logging.error("元数据文件缺少faces字段")
                all_passed = False
        except Exception as e:
            logging.error(f"读取元数据文件时出错: {e}")
            all_passed = False

    return all_passed


def main():
    """主函数"""
    logging.info("=== Face模块初始化与诊断工具 ===")

    # 确保目录存在
    ensure_directories()

    # 创建配置文件
    create_default_config()

    # 创建元数据文件
    create_metadata_file()

    # 修复模型路径
    if not fix_model_paths():
        # 如果模型不存在，尝试下载
        if not run_download_model():
            logging.error("无法下载模型，请手动下载并放置到正确位置")
            logging.info(f"期望的模型路径: {MODEL_PATH}")
            return False

    # 运行修复脚本
    run_fix_module()

    # 检查get_face_id方法
    check_get_face_id_method()

    # 测试模型
    if not run_test_model():
        logging.warning("模型测试失败，但将继续设置过程")

    # 验证设置
    if verify_setup():
        logging.info("=== Face模块设置成功 ===")
        logging.info(f"配置文件: {CONFIG_PATH}")
        logging.info(f"模型文件: {MODEL_PATH}")
        logging.info(f"元数据文件: {METADATA_PATH}")
        return True
    else:
        logging.error("=== Face模块设置未完成 ===")
        logging.error("请修复上述错误后重新运行此脚本")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
