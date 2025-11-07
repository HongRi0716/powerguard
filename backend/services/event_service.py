"""
事件处理服务
"""
import logging
import supervision as sv
from typing import Dict, List, Any, Optional
from datetime import datetime
import json
import os
from pathlib import Path
import sys

logger = logging.getLogger(__name__)

try:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from core.event_processor import EventProcessor
    EVENT_AVAILABLE = True
except ImportError as e:
    logger.warning(f"事件处理模块不可用: {e}")
    EVENT_AVAILABLE = False


class EventService:
    """事件处理服务"""

    def __init__(self, event_config: dict, zone_service=None):
        """
        初始化事件服务

        Args:
            event_config: 事件配置字典，包含:
                - alert_config_path: 告警规则配置文件路径
                - storage_path: 事件存储路径（可选）
            zone_service: ZoneService 实例
        """
        self.event_config = event_config
        self.zone_service = zone_service
        self.event_processor = None

        if not EVENT_AVAILABLE:
            logger.warning("事件处理功能不可用")
            return

        # 初始化事件处理器
        alert_config_path = event_config.get("alert_config_path")
        if alert_config_path and not os.path.isabs(alert_config_path):
            project_root = Path(__file__).parent.parent.parent
            alert_config_path = str(project_root / alert_config_path)

        zone_monitor = zone_service.zone_monitor if zone_service else None

        try:
            self.event_processor = EventProcessor(
                alert_config_path, zone_monitor)
            logger.info("EventService 初始化成功")
        except Exception as e:
            logger.warning(f"EventService 初始化失败: {e}")

        # 事件存储
        self.storage_path = event_config.get("storage_path")
        if self.storage_path and not os.path.isabs(self.storage_path):
            project_root = Path(__file__).parent.parent.parent
            self.storage_path = str(project_root / self.storage_path)

        self.events_buffer = []
        self.max_buffer_size = 1000

    def generate_events(self, detections: sv.Detections) -> List[Dict[str, Any]]:
        """生成事件"""
        if not self.event_processor:
            return []

        try:
            events = self.event_processor.process_detections(detections)

            for event in events:
                self.store_event(event)

            return events
        except Exception as e:
            logger.error(f"生成事件失败: {e}")
            return []

    def classify_event(self, event: Dict[str, Any]) -> str:
        """事件分类"""
        event_type = event.get("event_type", "UNKNOWN")

        if "UNAUTHORIZED" in event_type:
            return "CRITICAL"
        elif "AUTHORIZED" in event_type:
            return "INFO"
        elif "EXIT" in event_type:
            return "INFO"
        else:
            return "WARN"

    def store_event(self, event: Dict[str, Any]) -> bool:
        """存储事件"""
        try:
            event['timestamp'] = datetime.now().isoformat()
            event['classified'] = self.classify_event(event)

            self.events_buffer.append(event)

            if len(self.events_buffer) >= self.max_buffer_size:
                self._flush_buffer()

            return True
        except Exception as e:
            logger.error(f"存储事件失败: {e}")
            return False

    def _flush_buffer(self):
        """将缓冲区事件写入文件"""
        if not self.storage_path or len(self.events_buffer) == 0:
            return

        try:
            existing_events = []
            if os.path.exists(self.storage_path):
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    existing_events = json.load(f)

            existing_events.extend(self.events_buffer)

            os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
            with open(self.storage_path, 'w', encoding='utf-8') as f:
                json.dump(existing_events, f, indent=2, ensure_ascii=False)

            self.events_buffer = []
            logger.info(f"已保存 {len(existing_events)} 个事件")
        except Exception as e:
            logger.error(f"保存事件失败: {e}")

    def get_events(
        self,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """获取事件"""
        events = []

        if self.storage_path and os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, 'r', encoding='utf-8') as f:
                    events = json.load(f)
            except Exception as e:
                logger.error(f"加载事件失败: {e}")

        events.extend(self.events_buffer)

        # 筛选
        if start_time:
            events = [e for e in events if e.get(
                'timestamp', '') >= start_time]
        if end_time:
            events = [e for e in events if e.get('timestamp', '') <= end_time]
        if event_type:
            events = [e for e in events if e.get('event_type') == event_type]

        events.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        return events[:limit]
