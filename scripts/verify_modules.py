"""
验证人脸识别和DeAOT跟踪模块
"""
import sys
import os
from pathlib import Path
import logging

# 设置项目根目录
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(project_root / "backend"))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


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
        logger.info(f"✅ 人脸识别模型文件存在: {model_path}")

        # 检查模型大小
        model_size = model_path.stat().st_size
        expected_min_size = 100 * 1024 * 1024  # 至少100MB
        if model_size < expected_min_size:
            logger.error(f"❌ 模型文件大小异常: {model_size / 1024 / 1024:.2f} MB")
            return False
        logger.info(f"✅ 模型文件大小正常: {model_size / 1024 / 1024:.2f} MB")

        # 测试导入人脸检测器和识别器
        try:
            from backend.models.face.face_detector import FaceDetector
            logger.info("✅ FaceDetector 导入成功")
        except Exception as e:
            logger.error(f"❌ FaceDetector 导入失败: {e}")
            return False

        try:
            from backend.models.face.face_recognizer import FaceRecognizer
            logger.info("✅ FaceRecognizer 导入成功")
        except Exception as e:
            logger.error(f"❌ FaceRecognizer 导入失败: {e}")
            return False

        # 测试初始化人脸检测器
        try:
            detector = FaceDetector(
                model_selection=0, min_detection_confidence=0.5)
            logger.info("✅ FaceDetector 初始化成功")
        except Exception as e:
            logger.error(f"❌ FaceDetector 初始化失败: {e}")
            return False

        # 测试初始化人脸识别器
        try:
            known_faces_dir = project_root / "data" / "faces" / "known"
            known_faces_dir.mkdir(parents=True, exist_ok=True)

            recognizer = FaceRecognizer(
                model_path=str(model_path),
                known_faces_dir=str(known_faces_dir),
                face_detector=detector,
                threshold=0.6
            )

            if recognizer.session is None:
                logger.error("❌ FaceRecognizer ONNX 模型加载失败")
                return False

            logger.info("✅ FaceRecognizer 初始化成功")
            logger.info(f"   - 输入名称: {recognizer.input_name}")
            logger.info(f"   - 输入形状: {recognizer.input_shape}")
            logger.info(f"   - 输出名称: {recognizer.output_name}")
            logger.info(
                f"   - 已知人脸数量: {len(recognizer.known_face_embeddings)}")

        except Exception as e:
            logger.error(f"❌ FaceRecognizer 初始化失败: {e}")
            import traceback
            traceback.print_exc()
            return False

        logger.info("✅ 人脸识别模块验证成功\n")
        return True

    except Exception as e:
        logger.error(f"❌ 人脸识别模块验证失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def verify_deaot_tracker():
    """验证DeAOT跟踪模块"""
    logger.info("="*60)
    logger.info("验证DeAOT跟踪模块")
    logger.info("="*60)

    try:
        # 检查DeAOT权重文件
        checkpoint_path = project_root / "data" / \
            "checkpoints" / "R50_DeAOTL_PRE_YTB_DAV.pth"
        if not checkpoint_path.exists():
            logger.error(f"❌ DeAOT 权重文件不存在: {checkpoint_path}")
            return False
        logger.info(f"✅ DeAOT 权重文件存在: {checkpoint_path}")

        # 检查权重大小
        checkpoint_size = checkpoint_path.stat().st_size
        expected_min_size = 100 * 1024 * 1024  # 至少100MB
        if checkpoint_size < expected_min_size:
            logger.error(f"❌ 权重文件大小异常: {checkpoint_size / 1024 / 1024:.2f} MB")
            return False
        logger.info(f"✅ 权重文件大小正常: {checkpoint_size / 1024 / 1024:.2f} MB")

        # 检查deot目录
        deot_dir = project_root / "deot"
        if not deot_dir.exists():
            logger.error(f"❌ deot 目录不存在: {deot_dir}")
            return False
        logger.info(f"✅ deot 目录存在: {deot_dir}")

        # 检查aot_tracker.py
        aot_tracker_file = deot_dir / "aot_tracker.py"
        if not aot_tracker_file.exists():
            logger.error(f"❌ aot_tracker.py 不存在: {aot_tracker_file}")
            return False
        logger.info(f"✅ aot_tracker.py 存在")

        # 添加deot到路径
        if str(deot_dir) not in sys.path:
            sys.path.insert(0, str(deot_dir))

        # 测试导入aot_tracker
        try:
            import aot_tracker
            logger.info("✅ aot_tracker 模块导入成功")
        except Exception as e:
            logger.error(f"❌ aot_tracker 模块导入失败: {e}")
            logger.info("   提示: 这可能需要安装额外的依赖")
            return False

        # 测试导入DeAOTTracker包装类
        try:
            from backend.models.deaot_tracker import DeAOTTracker, DEAOT_AVAILABLE
            if not DEAOT_AVAILABLE:
                logger.error("❌ DeAOT 模块标记为不可用")
                return False
            logger.info("✅ DeAOTTracker 包装类导入成功")
        except Exception as e:
            logger.error(f"❌ DeAOTTracker 包装类导入失败: {e}")
            return False

        logger.info("✅ DeAOT跟踪模块验证成功\n")
        logger.info("⚠️  注意: 完整的DeAOT功能需要在实际运行时测试")
        return True

    except Exception as e:
        logger.error(f"❌ DeAOT跟踪模块验证失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def verify_config():
    """验证配置文件"""
    logger.info("="*60)
    logger.info("验证配置文件")
    logger.info("="*60)

    try:
        import yaml
        config_path = project_root / "configs" / "app_config.yaml"

        if not config_path.exists():
            logger.error(f"❌ 配置文件不存在: {config_path}")
            return False

        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        logger.info("✅ 配置文件加载成功")

        # 检查人脸配置
        face_config = config.get('face', {})
        recognizer_config = face_config.get('recognizer', {})
        model_path = recognizer_config.get('model_path')

        if model_path:
            logger.info(f"✅ 人脸识别模型路径配置: {model_path}")
        else:
            logger.warning("⚠️  人脸识别模型路径未配置")

        # 检查跟踪器配置
        tracker_config = config.get('tracker', {})
        tracker_type = tracker_config.get('type')

        logger.info(f"✅ 跟踪器类型: {tracker_type}")

        if tracker_type == 'deaot':
            logger.info("   提示: 当前配置使用 DeAOT 跟踪器")
            logger.info("   建议取消注释配置文件中的 checkpoint_path")
        elif tracker_type == 'sam2':
            logger.info("   提示: 当前配置使用 SAM2 跟踪器")
        else:
            logger.info(f"   提示: 当前配置使用 {tracker_type} 跟踪器")

        logger.info("✅ 配置文件验证成功\n")
        return True

    except Exception as e:
        logger.error(f"❌ 配置文件验证失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """主函数"""
    logger.info("\n" + "="*60)
    logger.info("PowerGuardV2 模块验证工具")
    logger.info("="*60 + "\n")

    results = {}

    # 验证配置
    results['config'] = verify_config()

    # 验证人脸识别
    results['face'] = verify_face_recognition()

    # 验证DeAOT
    results['deaot'] = verify_deaot_tracker()

    # 总结
    logger.info("="*60)
    logger.info("验证结果总结")
    logger.info("="*60)

    all_passed = True
    for module, passed in results.items():
        status = "✅ 通过" if passed else "❌ 失败"
        logger.info(f"{module.upper()}: {status}")
        if not passed:
            all_passed = False

    logger.info("="*60)

    if all_passed:
        logger.info("🎉 所有模块验证通过！")
        logger.info("\n下一步:")
        logger.info("1. 如需使用DeAOT跟踪器，请在 configs/app_config.yaml 中:")
        logger.info("   - 设置 tracker.type: 'deaot'")
        logger.info("   - 取消注释 checkpoint_path 配置")
        logger.info(
            "2. 如需注册人脸，请运行: python backend/models/face/register_face.py")
        logger.info("3. 启动服务器: python backend/main.py")
    else:
        logger.error("❌ 部分模块验证失败，请检查上述错误信息")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
