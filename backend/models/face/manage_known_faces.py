import os
import sys
import logging
import json
import shutil
import argparse
import time
import cv2
import numpy as np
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

# 定义路径
DATA_DIR = os.path.join(root_dir, "data")
CHECKPOINTS_DIR = os.path.join(DATA_DIR, "checkpoints")
KNOWN_FACES_DIR = os.path.join(DATA_DIR, "known_faces")
FACE_IMAGES_DIR = os.path.join(DATA_DIR, "face_images")
METADATA_PATH = os.path.join(DATA_DIR, "known_faces_metadata.json")
CONFIG_PATH = os.path.join(
    root_dir, "configs", "model_configs", "face_config.yaml")


def load_config():
    """加载face_config.yaml配置文件"""
    try:
        import yaml
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
                return config
        else:
            logging.error(f"配置文件不存在: {CONFIG_PATH}")
            return None
    except Exception as e:
        logging.error(f"加载配置文件出错: {e}")
        return None


def ensure_directories():
    """确保所需目录存在"""
    directories = [
        KNOWN_FACES_DIR,
        FACE_IMAGES_DIR,
        os.path.join(FACE_IMAGES_DIR, "backup"),
    ]

    for directory in directories:
        if not os.path.exists(directory):
            logging.info(f"创建目录: {directory}")
            os.makedirs(directory, exist_ok=True)


def load_metadata():
    """加载人脸元数据"""
    if not os.path.exists(METADATA_PATH):
        logging.info(f"元数据文件不存在，创建新文件: {METADATA_PATH}")
        with open(METADATA_PATH, 'w', encoding='utf-8') as f:
            json.dump({}, f, indent=2)
        return {}

    try:
        with open(METADATA_PATH, 'r', encoding='utf-8') as f:
            metadata = json.load(f)
        return metadata
    except Exception as e:
        logging.error(f"加载元数据文件出错: {e}")
        return {}


def save_metadata(metadata):
    """保存人脸元数据"""
    try:
        with open(METADATA_PATH, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2)
        logging.info(f"已保存元数据到: {METADATA_PATH}")
        return True
    except Exception as e:
        logging.error(f"保存元数据文件出错: {e}")
        return False


def init_face_modules():
    """初始化人脸检测和识别模块"""
    # 加载配置
    config = load_config()

    model_path = os.path.join(CHECKPOINTS_DIR, "buffalo_l.onnx")
    if config and 'recognizer' in config and 'model_path' in config['recognizer']:
        model_path = config['recognizer']['model_path']

    # 初始化人脸检测器
    detector = FaceDetector()

    # 初始化人脸识别器
    recognizer = FaceRecognizer(
        model_path=model_path, known_faces_dir=KNOWN_FACES_DIR)

    if not recognizer.is_ready():
        logging.error("人脸识别模型未正确加载，请检查模型文件")
        return None, None

    return detector, recognizer


def list_faces(verbose=False):
    """列出所有已知人脸"""
    metadata = load_metadata()

    if not metadata:
        logging.info("没有已注册的人脸")
        return

    logging.info(f"共有 {len(metadata)} 个已注册人脸:")

    for person_id, data in metadata.items():
        name = data.get('name', person_id)
        role = data.get('role', '未指定')
        zones = ', '.join(data.get('authorized_zones', [])) or '无'

        logging.info(f"ID: {person_id}")
        logging.info(f"  姓名: {name}")

        if verbose:
            logging.info(f"  角色: {role}")
            logging.info(f"  授权区域: {zones}")
            reg_time = data.get('registration_time', '未知')
            update_time = data.get('last_update', '未知')
            logging.info(f"  注册时间: {reg_time}")
            logging.info(f"  最后更新: {update_time}")

            # 检查嵌入向量文件
            embedding_file = os.path.join(KNOWN_FACES_DIR, f"{person_id}.npy")
            if os.path.exists(embedding_file):
                logging.info(
                    f"  嵌入向量: 存在 ({os.path.getsize(embedding_file)/1024:.1f} KB)")
            else:
                logging.warning(f"  嵌入向量: 不存在")

            # 检查图像目录
            image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
            if os.path.exists(image_dir):
                image_files = [f for f in os.listdir(image_dir)
                               if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
                logging.info(f"  人脸图像: {len(image_files)} 张")
            else:
                logging.warning(f"  人脸图像: 目录不存在")

        logging.info("---------------------")


def batch_register_from_directory(base_dir, default_role="员工", default_zones=None):
    """从目录批量注册人脸"""
    if not os.path.exists(base_dir):
        logging.error(f"指定的目录不存在: {base_dir}")
        return

    # 初始化模块
    detector, recognizer = init_face_modules()
    if detector is None or recognizer is None:
        return

    # 加载元数据
    metadata = load_metadata()

    # 扫描目录
    person_dirs = [d for d in os.listdir(base_dir)
                   if os.path.isdir(os.path.join(base_dir, d))]

    if not person_dirs:
        logging.error(f"目录中没有子目录: {base_dir}")
        logging.info("目录结构应为: base_dir/person_id/image1.jpg, image2.jpg, ...")
        return

    logging.info(f"找到 {len(person_dirs)} 个人物目录")

    # 遍历每个人物目录
    successful = 0
    skipped = 0
    failed = 0

    for person_id in person_dirs:
        person_dir = os.path.join(base_dir, person_id)
        image_files = [f for f in os.listdir(person_dir)
                       if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

        if not image_files:
            logging.warning(f"目录中没有图像文件: {person_dir}")
            skipped += 1
            continue

        # 检查是否已存在
        if person_id in metadata:
            logging.warning(f"人物ID已存在: {person_id}")
            choice = input(f"是否覆盖? (y/n): ").lower()
            if choice != 'y':
                logging.info(f"跳过: {person_id}")
                skipped += 1
                continue

            # 如果选择覆盖，使用现有元数据的一部分
            name = metadata[person_id].get('name', person_id)
            role = metadata[person_id].get('role', default_role)
            zones = metadata[person_id].get(
                'authorized_zones', default_zones or [])
        else:
            # 使用目录名作为姓名，除非提供其他信息
            name = person_id
            role = default_role
            zones = default_zones or []

        # 构建图像路径
        image_paths = [os.path.join(person_dir, f) for f in image_files]

        # 创建元数据条目
        metadata_entry = {
            "name": name,
            "role": role,
            "authorized_zones": zones,
            "registration_time": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "last_update": time.strftime("%Y-%m-%dT%H:%M:%S")
        }

        # 注册人脸
        logging.info(
            f"正在注册人脸: {person_id} ({name}), 使用 {len(image_paths)} 张图像")

        try:
            success = recognizer.add_new_known_face(
                person_id=person_id,
                image_paths=image_paths,
                metadata_path=METADATA_PATH,
                metadata_entry=metadata_entry
            )

            if success:
                logging.info(f"✓ 成功注册: {person_id}")

                # 复制图像到标准位置
                target_dir = os.path.join(FACE_IMAGES_DIR, person_id)
                os.makedirs(target_dir, exist_ok=True)

                for img_path in image_paths:
                    img_name = os.path.basename(img_path)
                    target_path = os.path.join(target_dir, img_name)
                    shutil.copy2(img_path, target_path)

                logging.info(f"✓ 已复制 {len(image_paths)} 张图像到 {target_dir}")
                successful += 1
            else:
                logging.error(f"✗ 注册失败: {person_id}")
                failed += 1
        except Exception as e:
            logging.error(f"处理 {person_id} 时出错: {e}")
            failed += 1

    # 汇总结果
    logging.info("=== 批量注册完成 ===")
    logging.info(f"成功: {successful}, 跳过: {skipped}, 失败: {failed}")


def batch_update_metadata(metadata_file=None):
    """批量更新元数据"""
    # 加载现有元数据
    current_metadata = load_metadata()

    if metadata_file:
        # 从文件加载新元数据
        try:
            with open(metadata_file, 'r', encoding='utf-8') as f:
                new_metadata = json.load(f)

            if not isinstance(new_metadata, dict):
                logging.error("元数据文件格式错误，应为JSON对象")
                return

            logging.info(f"从文件加载了 {len(new_metadata)} 条元数据记录")

            # 合并元数据
            updated = 0
            added = 0

            for person_id, data in new_metadata.items():
                if person_id in current_metadata:
                    # 更新现有记录
                    current_metadata[person_id].update(data)
                    # 更新时间戳
                    current_metadata[person_id]['last_update'] = time.strftime(
                        "%Y-%m-%dT%H:%M:%S")
                    updated += 1
                else:
                    # 添加新记录
                    current_metadata[person_id] = data
                    # 添加时间戳
                    if 'registration_time' not in current_metadata[person_id]:
                        current_metadata[person_id]['registration_time'] = time.strftime(
                            "%Y-%m-%dT%H:%M:%S")
                    current_metadata[person_id]['last_update'] = time.strftime(
                        "%Y-%m-%dT%H:%M:%S")
                    added += 1

            # 保存更新后的元数据
            if save_metadata(current_metadata):
                logging.info(f"✓ 元数据更新成功: 更新 {updated} 条, 添加 {added} 条")
            else:
                logging.error("✗ 元数据更新失败")
        except Exception as e:
            logging.error(f"处理元数据文件时出错: {e}")
    else:
        # 批量更新权限区域
        if not current_metadata:
            logging.error("没有找到元数据记录")
            return

        logging.info("批量更新授权区域")
        logging.info("示例: A,B,C 表示授予A、B、C三个区域的权限，或输入'all'表示所有区域")
        logging.info("留空则不修改")

        all_zones = set()
        for person_id, data in current_metadata.items():
            zones = data.get('authorized_zones', [])
            for zone in zones:
                all_zones.add(zone)

        logging.info(
            f"当前系统中的所有区域: {', '.join(sorted(all_zones)) if all_zones else '无'}")

        updated = 0
        for person_id, data in current_metadata.items():
            name = data.get('name', person_id)
            current_zones = data.get('authorized_zones', [])

            logging.info(f"ID: {person_id}, 姓名: {name}")
            logging.info(
                f"  当前授权区域: {', '.join(current_zones) if current_zones else '无'}")

            zones_input = input(f"  新授权区域 (留空不修改): ")
            if zones_input:
                if zones_input.lower() == 'all':
                    # 授予所有区域权限
                    new_zones = list(all_zones)
                else:
                    # 解析输入的区域
                    new_zones = [z.strip()
                                 for z in zones_input.split(',') if z.strip()]

                # 更新元数据
                current_metadata[person_id]['authorized_zones'] = new_zones
                current_metadata[person_id]['last_update'] = time.strftime(
                    "%Y-%m-%dT%H:%M:%S")
                logging.info(
                    f"  ✓ 已更新区域: {', '.join(new_zones) if new_zones else '无'}")
                updated += 1

        # 保存更新后的元数据
        if updated > 0:
            if save_metadata(current_metadata):
                logging.info(f"✓ 已更新 {updated} 条元数据记录")
            else:
                logging.error("✗ 元数据更新失败")
        else:
            logging.info("没有修改任何元数据记录")


def verify_faces():
    """验证人脸数据的完整性"""
    # 加载元数据
    metadata = load_metadata()

    if not metadata:
        logging.error("没有找到元数据记录")
        return

    # 初始化模块
    detector, recognizer = init_face_modules()
    if detector is None or recognizer is None:
        return

    # 验证结果
    total = len(metadata)
    valid_metadata = 0
    valid_embedding = 0
    valid_images = 0
    issues = []

    logging.info(f"开始验证 {total} 个人脸记录")

    for person_id, data in metadata.items():
        name = data.get('name', person_id)
        logging.info(f"验证: {person_id} ({name})")

        issues_found = []

        # 检查元数据完整性
        required_fields = ['name', 'role',
                           'authorized_zones', 'registration_time']
        missing_fields = [
            field for field in required_fields if field not in data]

        if missing_fields:
            issues_found.append(f"元数据缺少字段: {', '.join(missing_fields)}")
        else:
            valid_metadata += 1

        # 检查嵌入向量
        embedding_file = os.path.join(KNOWN_FACES_DIR, f"{person_id}.npy")
        if not os.path.exists(embedding_file):
            issues_found.append("嵌入向量文件不存在")
        else:
            try:
                embedding = np.load(embedding_file)
                if embedding.size == 0:
                    issues_found.append("嵌入向量为空")
                else:
                    valid_embedding += 1
            except Exception as e:
                issues_found.append(f"加载嵌入向量出错: {e}")

        # 检查图像目录
        image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
        if not os.path.exists(image_dir):
            issues_found.append("图像目录不存在")
        else:
            image_files = [f for f in os.listdir(image_dir)
                           if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

            if not image_files:
                issues_found.append("图像目录中没有图像文件")
            else:
                valid_images += 1

        # 记录问题
        if issues_found:
            issues.append((person_id, name, issues_found))
            logging.warning(f"  发现问题: {', '.join(issues_found)}")
        else:
            logging.info(f"  ✓ 验证通过")

    # 汇总结果
    logging.info("=== 验证完成 ===")
    logging.info(f"总计: {total} 条记录")
    logging.info(f"有效元数据: {valid_metadata}/{total}")
    logging.info(f"有效嵌入向量: {valid_embedding}/{total}")
    logging.info(f"有效图像目录: {valid_images}/{total}")

    if issues:
        logging.warning(f"发现 {len(issues)} 条记录存在问题:")
        for person_id, name, person_issues in issues:
            logging.warning(
                f"  {person_id} ({name}): {', '.join(person_issues)}")
    else:
        logging.info("✓ 所有记录验证通过")


def backup_faces():
    """备份所有人脸数据"""
    backup_time = time.strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join(DATA_DIR, f"face_backup_{backup_time}")

    logging.info(f"开始备份人脸数据到: {backup_dir}")

    try:
        # 创建备份目录
        os.makedirs(backup_dir, exist_ok=True)

        # 备份元数据
        if os.path.exists(METADATA_PATH):
            shutil.copy2(METADATA_PATH, os.path.join(
                backup_dir, "known_faces_metadata.json"))
            logging.info(f"✓ 已备份元数据文件")

        # 备份嵌入向量
        embeddings_backup_dir = os.path.join(backup_dir, "known_faces")
        os.makedirs(embeddings_backup_dir, exist_ok=True)

        if os.path.exists(KNOWN_FACES_DIR):
            embedding_files = [f for f in os.listdir(
                KNOWN_FACES_DIR) if f.endswith('.npy')]
            for f in embedding_files:
                shutil.copy2(os.path.join(KNOWN_FACES_DIR, f),
                             os.path.join(embeddings_backup_dir, f))
            logging.info(f"✓ 已备份 {len(embedding_files)} 个嵌入向量文件")

        # 备份图像
        images_backup_dir = os.path.join(backup_dir, "face_images")
        os.makedirs(images_backup_dir, exist_ok=True)

        if os.path.exists(FACE_IMAGES_DIR):
            person_dirs = [d for d in os.listdir(FACE_IMAGES_DIR)
                           if os.path.isdir(os.path.join(FACE_IMAGES_DIR, d))]

            for person_id in person_dirs:
                person_dir = os.path.join(FACE_IMAGES_DIR, person_id)
                person_backup_dir = os.path.join(images_backup_dir, person_id)
                os.makedirs(person_backup_dir, exist_ok=True)

                image_files = [f for f in os.listdir(person_dir)
                               if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

                for f in image_files:
                    shutil.copy2(os.path.join(person_dir, f),
                                 os.path.join(person_backup_dir, f))

            logging.info(f"✓ 已备份 {len(person_dirs)} 个人物的图像文件")

        logging.info(f"✓ 备份完成: {backup_dir}")
        return backup_dir
    except Exception as e:
        logging.error(f"备份数据时出错: {e}")
        return None


def restore_faces(backup_dir):
    """从备份恢复人脸数据"""
    if not os.path.exists(backup_dir):
        logging.error(f"备份目录不存在: {backup_dir}")
        return False

    logging.info(f"开始从备份恢复人脸数据: {backup_dir}")

    try:
        # 恢复元数据
        metadata_backup = os.path.join(backup_dir, "known_faces_metadata.json")
        if os.path.exists(metadata_backup):
            # 备份当前元数据
            current_time = time.strftime("%Y%m%d_%H%M%S")
            if os.path.exists(METADATA_PATH):
                backup_file = f"{METADATA_PATH}.bak.{current_time}"
                shutil.copy2(METADATA_PATH, backup_file)
                logging.info(f"已备份当前元数据到: {backup_file}")

            # 恢复元数据
            shutil.copy2(metadata_backup, METADATA_PATH)
            logging.info(f"✓ 已恢复元数据文件")
        else:
            logging.warning("备份中没有找到元数据文件")

        # 恢复嵌入向量
        embeddings_backup_dir = os.path.join(backup_dir, "known_faces")
        if os.path.exists(embeddings_backup_dir):
            # 确保目录存在
            os.makedirs(KNOWN_FACES_DIR, exist_ok=True)

            # 恢复嵌入向量
            embedding_files = [f for f in os.listdir(
                embeddings_backup_dir) if f.endswith('.npy')]
            for f in embedding_files:
                shutil.copy2(os.path.join(embeddings_backup_dir, f),
                             os.path.join(KNOWN_FACES_DIR, f))
            logging.info(f"✓ 已恢复 {len(embedding_files)} 个嵌入向量文件")
        else:
            logging.warning("备份中没有找到嵌入向量目录")

        # 恢复图像
        images_backup_dir = os.path.join(backup_dir, "face_images")
        if os.path.exists(images_backup_dir):
            # 确保目录存在
            os.makedirs(FACE_IMAGES_DIR, exist_ok=True)

            # 恢复图像
            person_dirs = [d for d in os.listdir(images_backup_dir)
                           if os.path.isdir(os.path.join(images_backup_dir, d))]

            for person_id in person_dirs:
                person_backup_dir = os.path.join(images_backup_dir, person_id)
                person_dir = os.path.join(FACE_IMAGES_DIR, person_id)
                os.makedirs(person_dir, exist_ok=True)

                image_files = [f for f in os.listdir(person_backup_dir)
                               if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

                for f in image_files:
                    shutil.copy2(os.path.join(person_backup_dir, f),
                                 os.path.join(person_dir, f))

            logging.info(f"✓ 已恢复 {len(person_dirs)} 个人物的图像文件")
        else:
            logging.warning("备份中没有找到图像目录")

        logging.info(f"✓ 恢复完成")
        return True
    except Exception as e:
        logging.error(f"恢复数据时出错: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="人脸数据库管理工具")

    subparsers = parser.add_subparsers(dest="command", help="命令")

    # 列出人脸命令
    list_parser = subparsers.add_parser("list", help="列出所有已知人脸")
    list_parser.add_argument(
        "--verbose", "-v", action="store_true", help="显示详细信息")

    # 批量注册命令
    batch_register_parser = subparsers.add_parser(
        "batch-register", help="批量注册人脸")
    batch_register_parser.add_argument(
        "--dir", required=True, help="包含人物目录的基础目录")
    batch_register_parser.add_argument(
        "--role", default="员工", help="默认角色(默认: 员工)")
    batch_register_parser.add_argument(
        "--zones", nargs="+", default=[], help="默认授权区域列表")

    # 批量更新元数据命令
    update_parser = subparsers.add_parser("update", help="批量更新元数据")
    update_parser.add_argument("--file", help="包含元数据的JSON文件")

    # 验证人脸数据命令
    verify_parser = subparsers.add_parser("verify", help="验证人脸数据的完整性")

    # 备份命令
    backup_parser = subparsers.add_parser("backup", help="备份所有人脸数据")

    # 恢复命令
    restore_parser = subparsers.add_parser("restore", help="从备份恢复人脸数据")
    restore_parser.add_argument("--dir", required=True, help="备份目录路径")

    args = parser.parse_args()

    ensure_directories()

    if args.command == "list":
        list_faces(args.verbose)
    elif args.command == "batch-register":
        batch_register_from_directory(args.dir, args.role, args.zones)
    elif args.command == "update":
        batch_update_metadata(args.file)
    elif args.command == "verify":
        verify_faces()
    elif args.command == "backup":
        backup_faces()
    elif args.command == "restore":
        restore_faces(args.dir)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
