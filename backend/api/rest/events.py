"""
事件管理 API
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/events", tags=["events"])

# 全局服务实例
event_service = None


def init_event_service(service):
    """初始化事件服务"""
    global event_service
    event_service = service


@router.get("/list")
async def list_events(
    start_time: Optional[str] = Query(None, description="开始时间 (ISO格式)"),
    end_time: Optional[str] = Query(None, description="结束时间 (ISO格式)"),
    event_type: Optional[str] = Query(None, description="事件类型"),
    limit: int = Query(100, ge=1, le=1000, description="返回数量限制")
):
    """
    获取事件列表

    Args:
        start_time: 开始时间
        end_time: 结束时间
        event_type: 事件类型筛选
        limit: 返回数量限制
    """
    if not event_service:
        raise HTTPException(status_code=503, detail="事件服务未初始化")

    try:
        events = event_service.get_events(
            start_time=start_time,
            end_time=end_time,
            event_type=event_type,
            limit=limit
        )

        return {
            "status": "success",
            "count": len(events),
            "events": events
        }
    except Exception as e:
        logger.error(f"获取事件列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{event_id}")
async def get_event_detail(event_id: str):
    """获取单个事件详情"""
    if not event_service:
        raise HTTPException(status_code=503, detail="事件服务未初始化")

    try:
        events = event_service.get_events(limit=10000)

        # 查找匹配的事件
        event = next((e for e in events if e.get(
            "event_id") == event_id), None)

        if not event:
            # 尝试用索引查找
            try:
                idx = int(event_id)
                if 0 <= idx < len(events):
                    event = events[idx]
            except ValueError:
                pass

        if not event:
            raise HTTPException(status_code=404, detail=f"未找到事件: {event_id}")

        return {
            "status": "success",
            "event": event
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取事件详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/statistics")
async def event_statistics(
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None)
):
    """
    获取事件统计信息
    """
    if not event_service:
        raise HTTPException(status_code=503, detail="事件服务未初始化")

    try:
        events = event_service.get_events(
            start_time=start_time,
            end_time=end_time,
            limit=10000
        )

        # 统计不同类型的事件
        stats = {}
        for event in events:
            event_type = event.get("classified", "UNKNOWN")
            stats[event_type] = stats.get(event_type, 0) + 1

        return {
            "status": "success",
            "total_count": len(events),
            "statistics": stats
        }
    except Exception as e:
        logger.error(f"获取事件统计失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/export/csv")
async def export_events_csv(
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None),
    event_type: Optional[str] = Query(None)
):
    """导出事件为CSV格式"""
    from fastapi.responses import StreamingResponse
    import io
    import csv

    if not event_service:
        raise HTTPException(status_code=503, detail="事件服务未初始化")

    try:
        events = event_service.get_events(
            start_time=start_time,
            end_time=end_time,
            event_type=event_type,
            limit=10000
        )

        # 创建CSV
        output = io.StringIO()
        writer = csv.writer(output)

        # 写入表头
        if events:
            headers = ["时间", "事件类型", "严重程度", "描述", "区域", "人员", "跟踪ID"]
            writer.writerow(headers)

            # 写入数据
            for event in events:
                row = [
                    event.get("timestamp", ""),
                    event.get("event_type", ""),
                    event.get("classified", ""),
                    event.get("description", ""),
                    event.get("zone_name", ""),
                    event.get("person_id", ""),
                    event.get("tracker_id", "")
                ]
                writer.writerow(row)

        output.seek(0)

        return StreamingResponse(
            io.BytesIO(output.getvalue().encode(
                'utf-8-sig')),  # 使用utf-8-sig支持中文Excel
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=events_export.csv"
            }
        )

    except Exception as e:
        logger.error(f"导出事件失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
