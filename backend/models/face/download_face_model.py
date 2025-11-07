import os
import sys
import logging
import hashlib
import shutil
import urllib.request
import time
import ssl
from pathlib import Path

# 设置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# 添加项目根目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '../..'))
sys.path.insert(0, root_dir)

# 目标路径
DATA_DIR = os.path.join(root_dir, "data")
CHECKPOINTS_DIR = os.path.join(DATA_DIR, "checkpoints")
TARGET_PATH = os.path.join(CHECKPOINTS_DIR, "buffalo_l.onnx")
LOCAL_COPY = os.path.join(current_dir, "buffalo_l.onnx")

# 模型URL列表（按优先级排序）
MODEL_URLS = [
    "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip",
    "https://github.com/ashishpatel26/Insightface-model/raw/main/1k3d68.onnx",
    "https://huggingface.co/spaces/hysts/insightface/resolve/main/buffalo_l.onnx",
    "https://huggingface.co/datasets/ferdous/insightface-models/resolve/main/buffalo_l.onnx",
]

# 预期MD5（如果需要验证）
EXPECTED_MD5 = None  # 设置为实际MD5值进行验证


def calculate_md5(file_path):
    """计算文件的MD5哈希值"""
    md5_hash = hashlib.md5()
    with open(file_path, "rb") as f:
        # 分块读取以处理大文件
        for chunk in iter(lambda: f.read(4096), b""):
            md5_hash.update(chunk)
    return md5_hash.hexdigest()


def ensure_directories():
    """确保所有必要的目录存在"""
    directories = [DATA_DIR, CHECKPOINTS_DIR]

    for directory in directories:
        if not os.path.exists(directory):
            logging.info(f"创建目录: {directory}")
            os.makedirs(directory, exist_ok=True)
        else:
            logging.debug(f"目录已存在: {directory}")


def download_with_progress(url, target_path, timeout=30):
    """下载文件并显示进度"""
    start_time = time.time()

    try:
        # 设置请求头，模拟浏览器
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3'
        }

        # 创建请求对象
        request = urllib.request.Request(url, headers=headers)

        # 创建SSL上下文以忽略证书验证
        context = ssl._create_unverified_context()

        # 打开URL
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            file_size = int(response.info().get('Content-Length', 0))
            downloaded = 0

            # 打开目标文件进行写入
            with open(target_path, 'wb') as out_file:
                block_size = 8192  # 8KB块
                while True:
                    buffer = response.read(block_size)
                    if not buffer:
                        break

                    # 写入数据
                    out_file.write(buffer)
                    downloaded += len(buffer)

                    # 计算进度
                    elapsed_time = time.time() - start_time
                    speed = downloaded / \
                        (1024 * elapsed_time) if elapsed_time > 0 else 0
                    percent = min(100, downloaded * 100 /
                                  file_size) if file_size > 0 else 0

                    # 显示下载进度
                    sys.stdout.write(
                        f"\r下载进度: {percent:.1f}% | {downloaded/(1024*1024):.1f}MB/{file_size/(1024*1024):.1f}MB | {speed:.1f}KB/s")
                    sys.stdout.flush()

        print()  # 换行，结束进度显示
        logging.info(f"下载完成，用时: {time.time() - start_time:.1f}秒")
        return True

    except urllib.error.HTTPError as e:
        logging.error(f"HTTP错误: {e.code} - {e.reason}")
        return False
    except urllib.error.URLError as e:
        logging.error(f"URL错误: {e.reason}")
        return False
    except Exception as e:
        logging.error(f"下载时发生错误: {str(e)}")
        return False


def verify_model(file_path):
    """验证模型文件的完整性"""
    # 检查文件是否存在
    if not os.path.exists(file_path):
        logging.error(f"文件不存在: {file_path}")
        return False

    # 检查文件大小
    file_size = os.path.getsize(file_path)
    if file_size < 1024 * 1024:  # 小于1MB
        logging.error(f"文件过小 ({file_size/1024:.1f}KB)，可能下载不完整")
        return False

    # 检查MD5（如果提供了预期值）
    if EXPECTED_MD5:
        actual_md5 = calculate_md5(file_path)
        if actual_md5 != EXPECTED_MD5:
            logging.error(f"MD5校验失败: 预期{EXPECTED_MD5}，实际{actual_md5}")
            return False
        logging.info(f"MD5校验通过: {actual_md5}")

    logging.info(f"模型文件验证通过: {file_path} ({file_size/(1024*1024):.1f}MB)")
    return True


def create_symlink(source, target):
    """创建符号链接（如果在支持的系统上）"""
    # 确保目标目录存在
    os.makedirs(os.path.dirname(target), exist_ok=True)

    # 删除可能存在的目标文件
    if os.path.exists(target):
        if os.path.islink(target):
            os.unlink(target)
        else:
            os.remove(target)

    # 在Unix系统上创建符号链接，在Windows上复制文件
    try:
        if os.name == 'nt':  # Windows
            shutil.copy2(source, target)
            logging.info(f"已复制文件: {source} -> {target}")
        else:  # Unix
            os.symlink(source, target)
            logging.info(f"已创建符号链接: {source} -> {target}")
        return True
    except Exception as e:
        logging.error(f"创建链接或复制文件时错误: {e}")
        return False


def download_model():
    """下载face识别模型"""
    ensure_directories()

    # 如果目标文件已存在且有效，则跳过下载
    if os.path.exists(TARGET_PATH) and verify_model(TARGET_PATH):
        logging.info(f"模型文件已存在并且有效: {TARGET_PATH}")
        return True

    # 如果本地副本存在，直接复制
    if os.path.exists(LOCAL_COPY) and verify_model(LOCAL_COPY):
        logging.info(f"使用本地存在的模型文件: {LOCAL_COPY}")
        return create_symlink(LOCAL_COPY, TARGET_PATH)

    # 尝试从URL列表下载模型
    logging.info("开始下载人脸识别模型")

    for i, url in enumerate(MODEL_URLS):
        logging.info(f"尝试下载源 {i+1}/{len(MODEL_URLS)}: {url}")

        temp_path = f"{TARGET_PATH}.temp"
        if download_with_progress(url, temp_path):
            if verify_model(temp_path):
                # 下载成功且验证通过
                os.replace(temp_path, TARGET_PATH)

                # 创建本地副本
                try:
                    shutil.copy2(TARGET_PATH, LOCAL_COPY)
                    logging.info(f"已创建本地备份: {LOCAL_COPY}")
                except Exception as e:
                    logging.warning(f"创建本地备份时出错: {e}")

                logging.info("模型下载成功")
                return True
            else:
                # 验证失败，删除临时文件
                if os.path.exists(temp_path):
                    os.remove(temp_path)

        logging.warning(f"从源 {i+1} 下载失败，尝试下一个源")

    logging.error("所有下载源尝试失败，模型下载失败")
    return False


def main():
    """主函数"""
    try:
        if download_model():
            logging.info("人脸识别模型设置完成")
            return True
        else:
            logging.error("人脸识别模型设置失败")
            return False
    except Exception as e:
        logging.error(f"下载过程中出错: {e}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
