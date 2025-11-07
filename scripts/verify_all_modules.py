"""
验证PowerGuardV2所有核心模块：检测、分割、跟踪、人脸识别
"""
import sys
import os
from pathlib import Path
import logging
import numpy as np

# 设置项目根目录
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "backend"))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def verify_detection_models():
    """验证文本检测模型（OWLv2 / GroundingDINO）"""
    logger.info("="*60)
    logger.info("验证文本检测模型")
    logger.info("="*60)

    results = {'owlv2': False, 'groundingdino': False}

    # 1. 验证 OWLv2
    try:
        logger.info("\n[1/2] 检查 OWLv2 模型...")

        # 检查依赖
        try:
            import transformers
            from transformers import Owlv2Processor, Owlv2ForObjectDetection
            logger.info("✅ transformers 库已安装")
        except ImportError as e:
            logger.error(f"❌ transformers 库未安装: {e}")
            logger.info("   提示: pip install transformers")
            return results

        # 测试导入模型类
        try:
            from backend.models.owlv2_model import OWLv2Model, TRANSFORMERS_AVAILABLE
            if not TRANSFORMERS_AVAILABLE:
                logger.error("❌ OWLv2Model 标记为不可用")
                return results
            logger.info("✅ OWLv2Model 导入成功")
        except Exception as e:
            logger.error(f"❌ OWLv2Model 导入失败: {e}")
            return results

        # 测试初始化（这会下载模型，可能需要时间）
        logger.info("   正在初始化 OWLv2 模型（首次运行会下载）...")
        try:
            model = OWLv2Model(
                model_name="google/owlv2-base-patch16",
                device="cpu",  # 使用CPU避免CUDA问题
                threshold=0.1
            )
            logger.info("✅ OWLv2 模型初始化成功")
            logger.info(f"   - 模型名称: {model.model_name}")
            logger.info(f"   - 运行设备: {model.device}")
            results['owlv2'] = True
        except Exception as e:
            logger.error(f"❌ OWLv2 模型初始化失败: {e}")
            import traceback
            traceback.print_exc()

    except Exception as e:
        logger.error(f"❌ OWLv2 验证失败: {e}")

    # 2. 验证 GroundingDINO
    try:
        logger.info("\n[2/2] 检查 GroundingDINO 模型...")

        checkpoint_path = project_root / "data" / \
            "checkpoints" / "groundingdino_swint_ogc.pth"
        config_path = project_root / "data" / "checkpoints" / \
            "GroundingDINO" / "GroundingDINO_SwinT_OGC.py"

        if not checkpoint_path.exists():
            logger.warning(f"⚠️  GroundingDINO 权重文件不存在: {checkpoint_path}")
            logger.info("   提示: GroundingDINO 是可选的，可以只使用 OWLv2")
        else:
            logger.info(f"✅ GroundingDINO 权重文件存在")

            if not config_path.exists():
                logger.warning(f"⚠️  GroundingDINO 配置文件不存在: {config_path}")
            else:
                logger.info(f"✅ GroundingDINO 配置文件存在")
                results['groundingdino'] = True

    except Exception as e:
        logger.error(f"❌ GroundingDINO 验证失败: {e}")

    logger.info("\n✅ 文本检测模块验证完成\n")
    return results


def verify_segmentation_models():
    """验证分割模型（SAM / SAM2）"""
    logger.info("="*60)
    logger.info("验证分割模型")
    logger.info("="*60)

    results = {'sam': False, 'sam2': False}

    # 1. 验证 SAM
    try:
        logger.info("\n[1/2] 检查 SAM 模型...")

        checkpoint_path = project_root / "data" / \
            "checkpoints" / "sam_vit_b_01ec64.pth"
        if not checkpoint_path.exists():
            logger.error(f"❌ SAM 权重文件不存在: {checkpoint_path}")
        else:
            logger.info(f"✅ SAM 权重文件存在: {checkpoint_path}")

            # 检查文件大小
            size_mb = checkpoint_path.stat().st_size / 1024 / 1024
            logger.info(f"   - 文件大小: {size_mb:.2f} MB")

            # 检查是否可以导入SAM
            try:
                from segment_anything import sam_model_registry, SamPredictor
                logger.info("✅ segment-anything 库已安装")
                results['sam'] = True
            except ImportError:
                logger.warning("⚠️  segment-anything 库未安装")
                logger.info("   提示: pip install segment-anything")

    except Exception as e:
        logger.error(f"❌ SAM 验证失败: {e}")

    # 2. 验证 SAM2
    try:
        logger.info("\n[2/2] 检查 SAM2 模型...")

        checkpoint_path = project_root / "data" / \
            "checkpoints" / "sam2.1_hiera_base_plus.pt"
        if not checkpoint_path.exists():
            logger.warning(f"⚠️  SAM2 权重文件不存在: {checkpoint_path}")
            logger.info("   提示: 运行 python scripts/download_all_weights.py 下载")
        else:
            logger.info(f"✅ SAM2 权重文件存在: {checkpoint_path}")

            # 检查文件大小
            size_mb = checkpoint_path.stat().st_size / 1024 / 1024
            logger.info(f"   - 文件大小: {size_mb:.2f} MB")

            # 尝试导入SAM2跟踪器
            try:
                from backend.models.sam2_tracker import SAM2Tracker
                logger.info("✅ SAM2Tracker 类导入成功")
                results['sam2'] = True
            except ImportError as e:
                logger.warning(f"⚠️  SAM2Tracker 导入失败: {e}")

    except Exception as e:
        logger.error(f"❌ SAM2 验证失败: {e}")

    logger.info("\n✅ 分割模块验证完成\n")
    return results


def verify_tracking_models():
    """验证跟踪模型（ByteTrack / DeAOT / SAM2）"""
    logger.info("="*60)
    logger.info("验证跟踪模型")
    logger.info("="*60)

    results = {'bytetrack': False, 'deaot': False, 'sam2': False}

    # 1. 验证 ByteTrack
    try:
        logger.info("\n[1/3] 检查 ByteTrack...")

        try:
            import supervision as sv
            logger.info("✅ supervision 库已安装")

            # 测试ByteTrack初始化
            tracker = sv.ByteTrack(
                track_activation_threshold=0.25,
                lost_track_buffer=30,
                minimum_matching_threshold=0.8,
                frame_rate=30
            )
            logger.info("✅ ByteTrack 初始化成功")
            results['bytetrack'] = True
        except Exception as e:
            logger.error(f"❌ ByteTrack 初始化失败: {e}")

    except Exception as e:
        logger.error(f"❌ ByteTrack 验证失败: {e}")

    # 2. 验证 DeAOT
    try:
        logger.info("\n[2/3] 检查 DeAOT 跟踪器...")

        checkpoint_path = project_root / "data" / \
            "checkpoints" / "R50_DeAOTL_PRE_YTB_DAV.pth"
        if not checkpoint_path.exists():
            logger.error(f"❌ DeAOT 权重文件不存在: {checkpoint_path}")
        else:
            logger.info(f"✅ DeAOT 权重文件存在")

            # 检查deot目录
            deot_dir = project_root / "deot"
            if not deot_dir.exists():
                logger.error(f"❌ deot 目录不存在: {deot_dir}")
            else:
                logger.info(f"✅ deot 目录存在")

                # 添加到路径并尝试导入
                if str(deot_dir) not in sys.path:
                    sys.path.insert(0, str(deot_dir))

                try:
                    import aot_tracker
                    logger.info("✅ aot_tracker 模块导入成功")

                    from backend.models.deaot_tracker import DeAOTTracker, DEAOT_AVAILABLE
                    if DEAOT_AVAILABLE:
                        logger.info("✅ DeAOTTracker 包装类可用")
                        results['deaot'] = True
                    else:
                        logger.warning("⚠️  DeAOT 标记为不可用")
                except Exception as e:
                    logger.error(f"❌ DeAOT 模块导入失败: {e}")

    except Exception as e:
        logger.error(f"❌ DeAOT 验证失败: {e}")

    # 3. 验证 SAM2 跟踪
    try:
        logger.info("\n[3/3] 检查 SAM2 跟踪器...")

        checkpoint_path = project_root / "data" / \
            "checkpoints" / "sam2.1_hiera_base_plus.pt"
        if not checkpoint_path.exists():
            logger.warning(f"⚠️  SAM2 权重文件不存在: {checkpoint_path}")
        else:
            logger.info(f"✅ SAM2 权重文件存在")

            try:
                from backend.models.sam2_tracker import SAM2Tracker
                logger.info("✅ SAM2Tracker 类可用")
                results['sam2'] = True
            except Exception as e:
                logger.warning(f"⚠️  SAM2Tracker 导入失败: {e}")

    except Exception as e:
        logger.error(f"❌ SAM2 跟踪验证失败: {e}")

    logger.info("\n✅ 跟踪模块验证完成\n")
    return results


def verify_face_recognition():
    """验证人脸识别模块"""
    logger.info("="*60)
    logger.info("验证人脸识别模块")
    logger.info("="*60)

    try:
        # 检查人脸识别模型文件
        model_path = project_root / "data" / "checkpoints" / "buffalo_l.onnx"
        if not model_path.exists():
            logger.error(f"❌ 人脸识别模型不存在: {model_path}")
            return False
        logger.info(f"✅ 人脸识别模型文件存在")

        # 检查模型大小
        model_size = model_path.stat().st_size
        logger.info(f"   - 文件大小: {model_size / 1024 / 1024:.2f} MB")

        # 测试导入
        try:
            from backend.models.face.face_detector import FaceDetector
            from backend.models.face.face_recognizer import FaceRecognizer
            logger.info("✅ 人脸识别模块导入成功")
        except Exception as e:
            logger.error(f"❌ 人脸识别模块导入失败: {e}")
            return False

        # 测试初始化
        try:
            detector = FaceDetector(
                model_selection=0, min_detection_confidence=0.5)
            logger.info("✅ FaceDetector 初始化成功")

            known_faces_dir = project_root / "data" / "faces" / "known"
            known_faces_dir.mkdir(parents=True, exist_ok=True)

            recognizer = FaceRecognizer(
                model_path=str(model_path),
                known_faces_dir=str(known_faces_dir),
                face_detector=detector,
                threshold=0.6
            )

            if recognizer.session:
                logger.info("✅ FaceRecognizer 初始化成功")
                logger.info(
                    f"   - 已知人脸: {len(recognizer.known_face_embeddings)}")
                return True
            else:
                logger.error("❌ FaceRecognizer ONNX会话初始化失败")
                return False

        except Exception as e:
            logger.error(f"❌ 初始化失败: {e}")
            return False

    except Exception as e:
        logger.error(f"❌ 人脸识别验证失败: {e}")
        return False


def verify_service_integration():
    """验证服务集成"""
    logger.info("="*60)
    logger.info("验证服务集成")
    logger.info("="*60)

    try:
        import yaml
        config_path = project_root / "configs" / "app_config.yaml"

        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        logger.info("✅ 配置文件加载成功")

        # 测试导入服务类
        try:
            from backend.services.detection_service import DetectionService
            logger.info("✅ DetectionService 可用")
        except Exception as e:
            logger.warning(f"⚠️  DetectionService 导入失败: {e}")

        try:
            from backend.services.tracking_service import TrackingService
            logger.info("✅ TrackingService 可用")
        except Exception as e:
            logger.warning(f"⚠️  TrackingService 导入失败: {e}")

        try:
            from backend.services.face_service import FaceService
            logger.info("✅ FaceService 可用")
        except Exception as e:
            logger.warning(f"⚠️  FaceService 导入失败: {e}")

        logger.info("\n✅ 服务集成验证完成\n")
        return True

    except Exception as e:
        logger.error(f"❌ 服务集成验证失败: {e}")
        return False


def main():
    """主函数"""
    logger.info("\n" + "="*60)
    logger.info("PowerGuardV2 全模块验证工具")
    logger.info("="*60 + "\n")

    all_results = {}

    # 1. 验证检测模型
    detection_results = verify_detection_models()
    all_results['detection'] = detection_results

    # 2. 验证分割模型
    segmentation_results = verify_segmentation_models()
    all_results['segmentation'] = segmentation_results

    # 3. 验证跟踪模型
    tracking_results = verify_tracking_models()
    all_results['tracking'] = tracking_results

    # 4. 验证人脸识别
    face_result = verify_face_recognition()
    all_results['face'] = face_result

    # 5. 验证服务集成
    integration_result = verify_service_integration()
    all_results['integration'] = integration_result

    # 生成总结报告
    logger.info("="*60)
    logger.info("验证结果总结")
    logger.info("="*60 + "\n")

    logger.info("📊 模块状态:")
    logger.info("-" * 60)

    # 检测模块
    logger.info("文本检测:")
    logger.info(
        f"  - OWLv2:         {'✅ 可用' if all_results['detection']['owlv2'] else '❌ 不可用'}")
    logger.info(
        f"  - GroundingDINO: {'✅ 可用' if all_results['detection']['groundingdino'] else '⚠️  可选'}")

    # 分割模块
    logger.info("\n图像分割:")
    logger.info(
        f"  - SAM:           {'✅ 可用' if all_results['segmentation']['sam'] else '⚠️  可选'}")
    logger.info(
        f"  - SAM2:          {'✅ 可用' if all_results['segmentation']['sam2'] else '⚠️  可选'}")

    # 跟踪模块
    logger.info("\n目标跟踪:")
    logger.info(
        f"  - ByteTrack:     {'✅ 可用' if all_results['tracking']['bytetrack'] else '❌ 不可用'}")
    logger.info(
        f"  - DeAOT:         {'✅ 可用' if all_results['tracking']['deaot'] else '⚠️  可选'}")
    logger.info(
        f"  - SAM2 Tracker:  {'✅ 可用' if all_results['tracking']['sam2'] else '⚠️  可选'}")

    # 人脸识别
    logger.info("\n人脸识别:")
    logger.info(
        f"  - InsightFace:   {'✅ 可用' if all_results['face'] else '❌ 不可用'}")

    # 服务集成
    logger.info("\n服务集成:")
    logger.info(
        f"  - 集成层:        {'✅ 可用' if all_results['integration'] else '❌ 不可用'}")

    logger.info("\n" + "="*60)

    # 检查核心功能
    core_available = (
        all_results['detection']['owlv2'] and
        all_results['tracking']['bytetrack'] and
        all_results['face'] and
        all_results['integration']
    )

    if core_available:
        logger.info("✅ 核心功能完整，系统可以正常运行！")
        logger.info("\n💡 使用建议:")
        logger.info("  1. OWLv2 + ByteTrack + 人脸识别 = 基础配置（推荐）")
        logger.info("  2. 如需高级跟踪，可切换到 DeAOT 或 SAM2")
        logger.info("  3. 如需文本引导分割，可使用 GroundingDINO + SAM")
        logger.info("\n📝 配置文件: configs/app_config.yaml")
        logger.info("  - detection.type: 'owlv2' 或 'groundingdino'")
        logger.info("  - tracker.type: 'bytetrack', 'deaot', 或 'sam2'")
        logger.info("\n🚀 启动命令: python backend/main.py")
    else:
        logger.error("❌ 核心功能不完整，请检查以下问题:")
        if not all_results['detection']['owlv2']:
            logger.error("  - OWLv2 检测模型未安装或加载失败")
        if not all_results['tracking']['bytetrack']:
            logger.error("  - ByteTrack 跟踪器初始化失败")
        if not all_results['face']:
            logger.error("  - 人脸识别模块初始化失败")
        if not all_results['integration']:
            logger.error("  - 服务集成层有问题")
        return 1

    logger.info("="*60 + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
