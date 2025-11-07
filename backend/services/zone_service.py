"""
区域监控服务
"""
import logging
import numpy as np
import supervision as sv
from typing import Dict, List, Optional
from pathlib import Path
import sys
import os

logger = logging.getLogger(__name__)

try:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from core.zone_monitor import ZoneMonitor
    ZONE_AVAILABLE = True
except ImportError as e:
    logger.warning(f"区域监控模块不可用: {e}")
    ZONE_AVAILABLE = False


class ZoneService:
    """区域监控服务"""

    def __init__(self, zone_config: dict):
        """
        初始化区域服务

        Args:
            zone_config: 区域配置字典，包含:
                - config_path: 区域配置文件路径
                - video_resolution_wh: 视频分辨率 (width, height)
        """
        self.zone_config = zone_config
        self.zone_monitor = None

        if not ZONE_AVAILABLE:
            logger.warning("区域监控功能不可用")
            return

        # 初始化区域监控器
        config_path = zone_config.get("config_path")
        video_resolution = zone_config.get("video_resolution_wh", (1920, 1080))

        # 确保video_resolution是元组格式
        if isinstance(video_resolution, list):
            video_resolution = tuple(video_resolution)
        elif not isinstance(video_resolution, tuple):
            logger.warning(f"视频分辨率格式不正确: {video_resolution}，使用默认值")
            video_resolution = (1920, 1080)

        # 确保元组长度为2
        if len(video_resolution) != 2:
            logger.warning(f"视频分辨率长度不正确: {video_resolution}，使用默认值")
            video_resolution = (1920, 1080)

        # 解析相对路径
        if config_path and not os.path.isabs(config_path):
            project_root = Path(__file__).parent.parent.parent
            config_path = str(project_root / config_path)

        try:
            self.zone_monitor = ZoneMonitor(config_path, video_resolution)
            logger.info("ZoneService 初始化成功")
        except Exception as e:
            logger.warning(f"ZoneService 初始化失败: {e}")

    def check_zones(self, detections: sv.Detections) -> sv.Detections:
        """检测目标所在区域"""
        if not self.zone_monitor:
            if detections.data is None:
                detections.data = {}
            detections.data['zone_names'] = [[]
                                             for _ in range(len(detections))]
            detections.data['zone_authorization'] = [{}
                                                     for _ in range(len(detections))]
            return detections

        try:
            return self.zone_monitor.check_zones(detections)
        except Exception as e:
            logger.error(f"区域检测失败: {e}")
            return detections

    def create_zone(self, zone_data: dict) -> bool:
        """创建新区域"""
        if not self.zone_monitor:
            logger.warning("区域监控器未初始化")
            return False

        try:
            self.zone_monitor.add_zone(
                name=zone_data.get("name"),
                polygon=zone_data.get("polygon"),
                zone_type=zone_data.get("type", "default"),
                authorized_persons=zone_data.get("authorized_persons", []),
                authorization_required=zone_data.get(
                    "authorization_required", False)
            )
            return True
        except Exception as e:
            logger.error(f"创建区域失败: {e}")
            return False

    def remove_zone(self, zone_name: str) -> bool:
        """删除区域"""
        if not self.zone_monitor:
            return False

        try:
            self.zone_monitor.remove_zone(zone_name)
            return True
        except Exception as e:
            logger.error(f"删除区域失败: {e}")
            return False

    def get_zones(self) -> Dict:
        """获取所有区域"""
        if not self.zone_monitor:
            return {}

        try:
            zones_dict = {}

            # ZoneMonitor本身就是监控器，直接访问其属性
            zone_types = getattr(self.zone_monitor, 'zone_types', {})
            zone_auth_required = getattr(
                self.zone_monitor, 'zone_auth_required', {})
            zone_authorization = getattr(
                self.zone_monitor, 'zone_authorization', {})

            # get_zones() 返回列表，不是字典
            zones_data = self.zone_monitor.get_zones()

            if isinstance(zones_data, list):
                for zone_item in zones_data:
                    zone_name = zone_item.get('name')
                    if zone_name:
                        zones_dict[zone_name] = zone_item
            elif isinstance(zones_data, dict):
                # 兼容性处理：如果返回的是字典
                for zone_name, zone_obj in zones_data.items():
                    zone_info = {
                        'name': zone_name,
                        'polygon': zone_obj.polygon.tolist() if hasattr(zone_obj, 'polygon') else [],
                        'type': zone_types.get(zone_name, 'default'),
                        'authorization_required': zone_auth_required.get(zone_name, False),
                        'authorized_persons': list(zone_authorization.get(zone_name, set())),
                        'description': ''
                    }
                    zones_dict[zone_name] = zone_info

            return zones_dict

        except Exception as e:
            logger.error(f"获取区域列表失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {}

    def save_zones(self, config_path: str = None) -> bool:
        """保存区域配置"""
        if not self.zone_monitor:
            return False

        try:
            if config_path is None:
                config_path = self.zone_config.get("config_path")

            self.zone_monitor.save_zones(config_path)
            return True
        except Exception as e:
            logger.error(f"保存区域配置失败: {e}")
            return False
