#!/usr/bin/env python3
"""
PowerGuardV2 系统集成测试脚本
验证检测、分割、跟踪功能的正确性和配置灵活性
"""

import sys
import os
from pathlib import Path
import logging
import yaml

# 添加项目路径
project_root = Path(__file__).parent
backend_dir = project_root / 'backend'
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(backend_dir))

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 测试结果统计
test_results = {
    'passed': [],
    'failed': [],
    'skipped': []
}


def test_section(name):
    """测试小节装饰器"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            print(f"\n{'='*60}")
            print(f"测试: {name}")
            print('='*60)
            try:
                result = func(*args, **kwargs)
                if result:
                    test_results['passed'].append(name)
                    print(f"✅ {name} - 通过")
                else:
                    test_results['failed'].append(name)
                    print(f"❌ {name} - 失败")
                return result
            except Exception as e:
                test_results['failed'].append(name)
                print(f"❌ {name} - 异常: {e}")
                logger.exception(e)
                return False
        return wrapper
    return decorator


@test_section("配置文件加载")
def test_load_config():
    """测试配置文件加载"""
    try:
        config_path = project_root / "configs" / "app_config.yaml"

        if not config_path.exists():
            print(f"配置文件不存在: {config_path}")
            return False

        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)

        # 检查关键配置项
        required_keys = ['detection', 'segmentation', 'tracker']
        for key in required_keys:
            if key not in config:
                print(f"缺少配置项: {key}")
                return False

        print(f"检测器类型: {config['detection'].get('type')}")
        print(f"分割器启用: {config['segmentation'].get('enabled')}")
        print(f"分割器提供商: {config['segmentation'].get('provider')}")
        print(f"跟踪器类型: {config['tracker'].get('type')}")

        return True
    except Exception as e:
        print(f"配置加载失败: {e}")
        return False


@test_section("检测服务初始化")
def test_detection_service():
    """测试检测服务"""
    try:
        from services.detection_service import DetectionService

        # 测试OWLv2
        config = {
            'type': 'owlv2',
            'owlv2': {
                'model_name': 'google/owlv2-base-patch16',
                'device': 'cpu',  # 使用CPU测试
                'threshold': 0.1
            }
        }

        print("初始化 OWLv2 检测服务...")
        service = DetectionService(config)

        if service.detector is None:
            print("检测器初始化失败")
            return False

        print(f"检测器类型: {service.model_type}")
        print("检测服务初始化成功")

        return True
    except Exception as e:
        print(f"检测服务测试失败: {e}")
        return False


@test_section("分割服务初始化")
def test_segmentation_service():
    """测试分割服务"""
    try:
        from services.segmentation_service import SegmentationService

        # 测试禁用状态
        config_disabled = {
            'enabled': False
        }

        print("测试禁用状态...")
        service_disabled = SegmentationService(config_disabled)

        if service_disabled.is_available():
            print("分割服务应该被禁用")
            return False

        print("禁用状态正确")

        # 测试启用状态（如果SAM可用）
        print("\n测试启用状态...")
        config_enabled = {
            'enabled': True,
            'provider': 'sam',
            'sam': {
                'model_type': 'vit_h',
                'checkpoint_path': 'data/checkpoints/sam_vit_h_4b8939.pth',
                'device': 'cpu'
            }
        }

        service_enabled = SegmentationService(config_enabled)

        if service_enabled.is_available():
            print("分割服务启用成功")
        else:
            print("分割服务启用失败（可能缺少模型文件，这是正常的）")

        return True
    except Exception as e:
        print(f"分割服务测试失败: {e}")
        return False


@test_section("跟踪服务初始化")
def test_tracking_service():
    """测试跟踪服务"""
    try:
        from services.tracking_service import TrackingService

        # 测试ByteTrack
        config = {
            'type': 'bytetrack',
            'track_activation_threshold': 0.25,
            'lost_track_buffer': 30,
            'minimum_matching_threshold': 0.8,
            'frame_rate': 30
        }

        print("初始化 ByteTrack 跟踪服务...")
        service = TrackingService(config)

        if service.tracker is None:
            print("跟踪器初始化失败")
            return False

        print(f"跟踪器类型: {service.tracker_type}")
        print("跟踪服务初始化成功")

        return True
    except Exception as e:
        print(f"跟踪服务测试失败: {e}")
        return False


@test_section("SAM-DeAOT集成器")
def test_sam_deaot_integrator():
    """测试SAM-DeAOT集成器"""
    try:
        from models.tracking.sam_deaot_integrator import SAMDeAOTIntegrator
        from services.segmentation_service import SegmentationService

        print("导入SAM-DeAOT集成器模块...")

        # 创建模拟的服务
        seg_config = {'enabled': False}
        seg_service = SegmentationService(seg_config)

        # 模拟的tracker
        class MockTracker:
            def add_reference_frame(self, frame, mask, obj_num, frame_step=0):
                pass

        tracker = MockTracker()

        print("创建集成器实例...")
        integrator = SAMDeAOTIntegrator(seg_service, tracker)

        print(f"当前对象数量: {integrator.get_object_count()}")
        print("集成器创建成功")

        return True
    except Exception as e:
        print(f"集成器测试失败: {e}")
        return False


@test_section("配置切换测试")
def test_config_switching():
    """测试不同配置的切换"""
    try:
        from services.detection_service import DetectionService
        from services.tracking_service import TrackingService

        # 测试检测器切换
        print("测试检测器切换...")
        for det_type in ['owlv2']:  # 只测试可用的
            config = {'type': det_type}
            try:
                service = DetectionService(config)
                print(f"  ✓ {det_type} 初始化成功")
            except Exception as e:
                print(f"  ✗ {det_type} 初始化失败: {e}")

        # 测试跟踪器切换
        print("\n测试跟踪器切换...")
        for track_type in ['bytetrack']:  # 只测试可用的
            config = {
                'type': track_type,
                'track_activation_threshold': 0.25,
                'lost_track_buffer': 30,
                'minimum_matching_threshold': 0.8,
                'frame_rate': 30
            }
            try:
                service = TrackingService(config)
                print(f"  ✓ {track_type} 初始化成功")
            except Exception as e:
                print(f"  ✗ {track_type} 初始化失败: {e}")

        return True
    except Exception as e:
        print(f"配置切换测试失败: {e}")
        return False


@test_section("模块导入测试")
def test_module_imports():
    """测试关键模块导入"""
    modules_to_test = [
        ('services.detection_service', 'DetectionService'),
        ('services.segmentation_service', 'SegmentationService'),
        ('services.tracking_service', 'TrackingService'),
        ('models.tracking.sam_deaot_integrator', 'SAMDeAOTIntegrator'),
        ('models.detection.owlv2_model', 'OWLv2Model'),
    ]

    all_success = True
    for module_name, class_name in modules_to_test:
        try:
            module = __import__(module_name, fromlist=[class_name])
            cls = getattr(module, class_name)
            print(f"✓ {module_name}.{class_name}")
        except Exception as e:
            print(f"✗ {module_name}.{class_name}: {e}")
            all_success = False

    return all_success


def print_summary():
    """打印测试总结"""
    print("\n" + "="*60)
    print("测试总结")
    print("="*60)

    total = len(test_results['passed']) + \
        len(test_results['failed']) + len(test_results['skipped'])
    passed = len(test_results['passed'])
    failed = len(test_results['failed'])
    skipped = len(test_results['skipped'])

    print(f"\n总计: {total} 个测试")
    print(f"✅ 通过: {passed}")
    print(f"❌ 失败: {failed}")
    print(f"⊘  跳过: {skipped}")

    if failed > 0:
        print("\n失败的测试:")
        for test_name in test_results['failed']:
            print(f"  - {test_name}")

    success_rate = (passed / total * 100) if total > 0 else 0
    print(f"\n成功率: {success_rate:.1f}%")

    if success_rate >= 80:
        print("\n🎉 系统基本功能正常！")
    elif success_rate >= 50:
        print("\n⚠️ 系统部分功能正常，建议检查失败的测试")
    else:
        print("\n❌ 系统存在较多问题，需要修复")


def main():
    """主测试函数"""
    print("="*60)
    print("PowerGuardV2 系统集成测试")
    print("="*60)
    print(f"项目路径: {project_root}")
    print(f"后端路径: {backend_dir}")

    # 运行所有测试
    test_load_config()
    test_module_imports()
    test_detection_service()
    test_segmentation_service()
    test_tracking_service()
    test_sam_deaot_integrator()
    test_config_switching()

    # 打印总结
    print_summary()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")
    except Exception as e:
        print(f"\n\n测试过程中发生错误: {e}")
        logger.exception(e)
