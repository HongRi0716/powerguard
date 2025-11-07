"""
PowerGuard V2 - 统一模型权重下载脚本
下载所有必要的模型权重文件
"""
import os
import sys
import logging
import urllib.request
import hashlib
import shutil
from pathlib import Path
import ssl
import zipfile
import gzip

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 项目根目录
SCRIPT_DIR = Path(__file__).parent
ROOT_DIR = SCRIPT_DIR.parent
CHECKPOINTS_DIR = ROOT_DIR / "data" / "checkpoints"
FACES_DIR = ROOT_DIR / "data" / "faces"

# PowerGuard 原始项目路径（用于复制权重）
POWERGARD_DIR = Path(
    "E:/我的口袋/科创/python/创意一_基于视觉语言大模型基座和模型蒸馏演化的全时空巡检天眼系统/model_zoo/powerGuard")
POWERGARD_CHECKPOINTS = POWERGARD_DIR / "data" / "checkpoints"

# 禁用 SSL 验证（如果遇到证书问题）
ssl._create_default_https_context = ssl._create_unverified_context


class ModelDownloader:
    """模型下载器"""

    def __init__(self):
        self.success_count = 0
        self.fail_count = 0
        self.skip_count = 0
        self.local_copy_count = 0  # 从本地复制的计数

    def ensure_dir(self, path):
        """确保目录存在"""
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def download_with_progress(self, url, destination, description=""):
        """带进度的文件下载"""
        try:
            logger.info(f"开始下载: {description or url}")

            # 创建请求
            request = urllib.request.Request(
                url,
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                }
            )

            with urllib.request.urlopen(request, timeout=60) as response:
                total_size = int(response.headers.get('Content-Length', 0))

                with open(destination, 'wb') as f:
                    downloaded = 0
                    block_size = 8192

                    while True:
                        buffer = response.read(block_size)
                        if not buffer:
                            break

                        downloaded += len(buffer)
                        f.write(buffer)

                        if total_size > 0:
                            percent = (downloaded / total_size) * 100
                            print(
                                f"\r进度: {percent:.1f}% ({downloaded}/{total_size} bytes)", end='')

                    print()  # 换行

            logger.info(f"下载完成: {destination}")
            return True

        except Exception as e:
            logger.error(f"下载失败 {url}: {e}")
            if os.path.exists(destination):
                os.remove(destination)
            return False

    def check_file_exists(self, path, min_size=1024):
        """检查文件是否存在且有效"""
        if not os.path.exists(path):
            return False

        size = os.path.getsize(path)
        if size < min_size:
            logger.warning(f"文件大小异常: {path} ({size} bytes)")
            return False

        return True

    def copy_from_local(self, target_path, possible_paths, description=""):
        """尝试从本地路径复制文件"""
        for source_path in possible_paths:
            if os.path.exists(source_path) and os.path.isfile(source_path):
                try:
                    size = os.path.getsize(source_path)
                    logger.info(
                        f"从本地复制 {description}: {source_path} -> {target_path}")

                    # 确保目标目录存在
                    self.ensure_dir(target_path.parent)

                    # 复制文件
                    shutil.copy2(source_path, target_path)

                    # 验证复制结果
                    if self.check_file_exists(target_path, size):
                        logger.info(f"本地复制成功: {target_path} ({size} bytes)")
                        self.local_copy_count += 1
                        return True
                    else:
                        logger.warning(f"本地复制验证失败: {target_path}")
                        if os.path.exists(target_path):
                            os.remove(target_path)

                except Exception as e:
                    logger.error(f"本地复制失败 {source_path}: {e}")

        return False

    def download_huggingface_model(self, model_name, cache_dir=None):
        """下载 HuggingFace 模型"""
        try:
            from transformers import AutoModel, AutoProcessor

            logger.info(f"开始下载 HuggingFace 模型: {model_name}")

            # 设置缓存目录
            if cache_dir:
                os.environ['TRANSFORMERS_CACHE'] = str(cache_dir)

            # 下载模型和处理器
            AutoProcessor.from_pretrained(model_name)
            AutoModel.from_pretrained(model_name)

            logger.info(f"HuggingFace 模型下载完成: {model_name}")
            return True

        except ImportError:
            logger.error("需要安装 transformers: pip install transformers")
            return False
        except Exception as e:
            logger.error(f"下载 HuggingFace 模型失败: {e}")
            return False

    def download_insightface_model(self):
        """下载 InsightFace 人脸识别模型"""
        model_path = CHECKPOINTS_DIR / "buffalo_l.onnx"

        if self.check_file_exists(model_path, min_size=1024*1024*10):  # 至少10MB
            logger.info(f"InsightFace 模型已存在: {model_path}")
            self.skip_count += 1
            return True

        self.ensure_dir(CHECKPOINTS_DIR)

        # 首先尝试从 PowerGuard 文件夹复制
        local_paths = [
            POWERGARD_CHECKPOINTS / "buffalo_l.onnx",
            POWERGARD_DIR / "models" / "face" / "buffalo_l.onnx",
            ROOT_DIR / "backend" / "models" / "face" / "buffalo_l.onnx",
        ]

        if self.copy_from_local(model_path, local_paths, "InsightFace buffalo_l"):
            return True

        # 多个下载源
        urls = [
            "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip",
        ]

        for url in urls:
            temp_path = model_path.with_suffix('.tmp')

            if url.endswith('.zip'):
                # 下载并解压 ZIP
                zip_path = CHECKPOINTS_DIR / "buffalo_l.zip"
                if self.download_with_progress(url, zip_path, "InsightFace buffalo_l"):
                    try:
                        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                            # 查找 .onnx 文件
                            for file in zip_ref.namelist():
                                if file.endswith('.onnx'):
                                    zip_ref.extract(file, CHECKPOINTS_DIR)
                                    extracted = CHECKPOINTS_DIR / file
                                    shutil.move(str(extracted),
                                                str(model_path))
                                    break

                        os.remove(zip_path)

                        if self.check_file_exists(model_path):
                            logger.info(f"InsightFace 模型下载成功: {model_path}")
                            self.success_count += 1
                            return True
                    except Exception as e:
                        logger.error(f"解压失败: {e}")
            else:
                # 直接下载 .onnx
                if self.download_with_progress(url, temp_path, "InsightFace buffalo_l"):
                    if self.check_file_exists(temp_path):
                        shutil.move(str(temp_path), str(model_path))
                        logger.info(f"InsightFace 模型下载成功: {model_path}")
                        self.success_count += 1
                        return True

        logger.error("InsightFace 模型下载失败")
        self.fail_count += 1
        return False

    def download_groundingdino(self):
        """下载 GroundingDINO 模型（可选）"""
        model_dir = CHECKPOINTS_DIR / "GroundingDINO"
        model_path = CHECKPOINTS_DIR / "groundingdino_swint_ogc.pth"
        config_path = model_dir / "GroundingDINO_SwinT_OGC.py"

        if self.check_file_exists(model_path, min_size=1024*1024*100):  # 至少100MB
            logger.info(f"GroundingDINO 模型已存在: {model_path}")
            self.skip_count += 1
            return True

        self.ensure_dir(model_dir)

        # 首先尝试从 PowerGuard 文件夹复制
        local_paths = [
            POWERGARD_CHECKPOINTS / "groundingdino_swint_ogc.pth",
            POWERGARD_DIR / "deot" / "ckpt" / "groundingdino_swint_ogc.pth",
        ]

        if self.copy_from_local(model_path, local_paths, "GroundingDINO 权重"):
            # 检查配置文件
            if not config_path.exists():
                config_sources = [
                    POWERGARD_CHECKPOINTS / "GroundingDINO" / "GroundingDINO_SwinT_OGC.py",
                    POWERGARD_DIR / "deot" / "ckpt" / "GroundingDINO_SwinT_OGC.py",
                ]
                self.copy_from_local(
                    config_path, config_sources, "GroundingDINO 配置")
            return True

        # 下载权重
        weight_url = "https://huggingface.co/ShilongLiu/GroundingDINO/resolve/main/groundingdino_swint_ogc.pth"

        if self.download_with_progress(weight_url, model_path, "GroundingDINO 权重"):
            if self.check_file_exists(model_path):
                logger.info(f"GroundingDINO 模型下载成功: {model_path}")

                # 下载配置文件
                config_url = "https://raw.githubusercontent.com/IDEA-Research/GroundingDINO/main/groundingdino/config/GroundingDINO_SwinT_OGC.py"
                if self.download_with_progress(config_url, config_path, "GroundingDINO 配置"):
                    self.success_count += 1
                    return True

        logger.warning("GroundingDINO 模型下载失败（可选）")
        self.fail_count += 1
        return False

    def download_deaot(self):
        """下载 DeAOT 跟踪模型（可选）"""
        model_path = CHECKPOINTS_DIR / "R50_DeAOTL_PRE_YTB_DAV.pth"

        if self.check_file_exists(model_path, min_size=1024*1024*50):  # 至少50MB
            logger.info(f"DeAOT 模型已存在: {model_path}")
            self.skip_count += 1
            return True

        self.ensure_dir(CHECKPOINTS_DIR)

        # 首先尝试从 PowerGuard 文件夹复制
        local_paths = [
            POWERGARD_CHECKPOINTS / "R50_DeAOTL_PRE_YTB_DAV.pth",
            POWERGARD_CHECKPOINTS / "deaotl_r50_dat.pth",  # 备用文件名
            POWERGARD_DIR / "deot" / "result" /
            "PRE_YTB_DAV_R50_DeAOTL" / "R50_DeAOTL_PRE_YTB_DAV.pth",
        ]

        if self.copy_from_local(model_path, local_paths, "DeAOT 模型"):
            return True

        # Google Drive 链接（需要手动下载）
        logger.warning("""
DeAOT 模型需要从 Google Drive 手动下载:
1. 访问: https://drive.google.com/file/d/1QoChMkTVxdYZ_eBlZhK2acq9KMQZccPJ/view
2. 下载文件 R50_DeAOTL_PRE_YTB_DAV.pth
3. 放置到: {model_path}
        """)

        self.skip_count += 1
        return False

    def download_sam(self):
        """下载 SAM 模型（可选）"""
        model_path = CHECKPOINTS_DIR / "sam_vit_b_01ec64.pth"

        if self.check_file_exists(model_path, min_size=1024*1024*300):  # 至少300MB
            logger.info(f"SAM 模型已存在: {model_path}")
            self.skip_count += 1
            return True

        self.ensure_dir(CHECKPOINTS_DIR)

        # 首先尝试从 PowerGuard 文件夹复制
        local_paths = [
            POWERGARD_CHECKPOINTS / "sam_vit_b_01ec64.pth",
            POWERGARD_DIR / "deot" / "ckpt" / "sam_vit_b_01ec64.pth",
            POWERGARD_DIR / "deot" / "sam" / "checkpoints" / "sam_vit_b_01ec64.pth",
        ]

        if self.copy_from_local(model_path, local_paths, "SAM ViT-B"):
            return True

        # SAM 下载链接
        url = "https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth"

        if self.download_with_progress(url, model_path, "SAM ViT-B"):
            if self.check_file_exists(model_path):
                logger.info(f"SAM 模型下载成功: {model_path}")
                self.success_count += 1
                return True

        logger.warning("SAM 模型下载失败（可选）")
        self.fail_count += 1
        return False

    def download_sam2(self):
        """下载 SAM2 模型（可选）"""
        model_path = CHECKPOINTS_DIR / "sam2.1_hiera_base_plus.pt"

        if self.check_file_exists(model_path, min_size=1024*1024*100):  # 至少100MB
            logger.info(f"SAM2 模型已存在: {model_path}")
            self.skip_count += 1
            return True

        self.ensure_dir(CHECKPOINTS_DIR)

        # 首先尝试从 PowerGuard 文件夹复制
        local_paths = [
            POWERGARD_CHECKPOINTS / "sam2.1_hiera_base_plus.pt",
            POWERGARD_DIR / "deot" / "ckpt" / "sam2.1_hiera_base_plus.pt",
            POWERGARD_DIR / "deot" / "sam" / "checkpoints" / "sam2.1_hiera_base_plus.pt",
        ]

        if self.copy_from_local(model_path, local_paths, "SAM2 模型"):
            return True

        # 尝试从 HuggingFace 下载
        logger.info("尝试从 HuggingFace 下载 SAM2 模型...")
        sam2_urls = [
            "https://huggingface.co/facebook/sam2.1-hiera-base-plus/resolve/main/sam2.1_hiera_base_plus.pt",
            "https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_base_plus.pt",
        ]

        for url in sam2_urls:
            temp_path = model_path.with_suffix('.tmp')

            if self.download_with_progress(url, temp_path, f"SAM2 Hiera Base+ ({url.split('/')[-1]})"):
                if self.check_file_exists(temp_path):
                    shutil.move(str(temp_path), str(model_path))
                    logger.info(f"SAM2 模型下载成功: {model_path}")
                    self.success_count += 1
                    return True

        logger.warning("""
SAM2 模型下载失败。如需手动下载:
1. 访问: https://huggingface.co/facebook/sam2.1-hiera-base-plus
2. 下载 sam2.1_hiera_base_plus.pt
3. 放置到: {model_path}

或者使用其他 SAM2 变体:
- sam2.1_hiera_large.pt (更大更准确)
- sam2.1_hiera_small.pt (更小更快)
        """)

        self.fail_count += 1
        return False

    def download_all(self):
        """下载所有模型"""
        logger.info("=" * 60)
        logger.info("PowerGuard V2 - 模型权重下载")
        logger.info("=" * 60)

        # 1. 必需模型
        logger.info("\n[1/6] 下载 OWLv2 模型（必需）...")
        self.download_huggingface_model("google/owlv2-base-patch16")

        logger.info("\n[2/6] 下载 InsightFace 模型（必需）...")
        self.download_insightface_model()

        # 2. 可选模型
        logger.info("\n[3/6] 下载 GroundingDINO 模型（可选）...")
        try:
            self.download_groundingdino()
        except Exception as e:
            logger.warning(f"GroundingDINO 下载跳过: {e}")

        logger.info("\n[4/6] 下载 SAM 模型（可选）...")
        try:
            self.download_sam()
        except Exception as e:
            logger.warning(f"SAM 下载跳过: {e}")

        logger.info("\n[5/6] 下载 DeAOT 模型（可选）...")
        try:
            self.download_deaot()
        except Exception as e:
            logger.warning(f"DeAOT 下载跳过: {e}")

        logger.info("\n[6/6] 下载 SAM2 模型（可选）...")
        try:
            self.download_sam2()
        except Exception as e:
            logger.warning(f"SAM2 下载跳过: {e}")

        # 总结
        logger.info("\n" + "=" * 60)
        logger.info("下载完成统计:")
        logger.info(f"  下载成功: {self.success_count}")
        logger.info(f"  本地复制: {self.local_copy_count}")
        logger.info(f"  已存在跳过: {self.skip_count}")
        logger.info(f"  下载失败: {self.fail_count}")
        logger.info("=" * 60)

        # 创建必要的目录
        logger.info("\n创建必要的数据目录...")
        self.ensure_dir(FACES_DIR / "known")
        self.ensure_dir(ROOT_DIR / "data" / "events")

        logger.info("\n所有操作完成！")
        logger.info(f"模型文件位置: {CHECKPOINTS_DIR}")

        return self.fail_count == 0 and (self.success_count > 0 or self.local_copy_count > 0)


def main():
    """主函数"""
    downloader = ModelDownloader()

    try:
        success = downloader.download_all()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        logger.info("\n下载被用户中断")
        sys.exit(1)
    except Exception as e:
        logger.error(f"发生错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
