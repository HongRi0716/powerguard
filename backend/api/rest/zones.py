"""
区域管理 API
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/zones", tags=["zones"])

# 全局服务实例
zone_service = None


def init_zone_service(service):
    """初始化区域服务"""
    global zone_service
    zone_service = service


class ZoneCreate(BaseModel):
    """创建区域请求"""
    name: str
    polygon: List[List[float]]  # [[x1, y1], [x2, y2], ...]
    type: str = "default"
    authorized_persons: List[str] = []
    authorization_required: bool = False
    description: str = ""


class ZoneUpdate(BaseModel):
    """更新区域请求"""
    polygon: Optional[List[List[float]]] = None
    type: Optional[str] = None
    authorized_persons: Optional[List[str]] = None
    authorization_required: Optional[bool] = None
    description: Optional[str] = None


@router.get("/list")
async def list_zones():
    """获取所有区域"""
    if not zone_service:
        raise HTTPException(status_code=503, detail="区域服务未初始化")

    try:
        zones = zone_service.get_zones()
        return {
            "status": "success",
            "count": len(zones),
            "zones": zones
        }
    except Exception as e:
        logger.error(f"获取区域列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/create")
async def create_zone(zone: ZoneCreate):
    """创建新区域"""
    if not zone_service:
        raise HTTPException(status_code=503, detail="区域服务未初始化")

    try:
        zone_data = zone.dict()
        success = zone_service.create_zone(zone_data)

        if success:
            return {
                "status": "success",
                "message": f"成功创建区域: {zone.name}",
                "zone_name": zone.name
            }
        else:
            raise HTTPException(status_code=400, detail="创建区域失败")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建区域失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{zone_name}")
async def delete_zone(zone_name: str):
    """删除区域"""
    if not zone_service:
        raise HTTPException(status_code=503, detail="区域服务未初始化")

    try:
        success = zone_service.remove_zone(zone_name)

        if success:
            return {
                "status": "success",
                "message": f"已删除区域: {zone_name}"
            }
        else:
            raise HTTPException(status_code=404, detail=f"未找到区域: {zone_name}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除区域失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{zone_name}")
async def update_zone(zone_name: str, zone: ZoneUpdate):
    """更新区域配置"""
    if not zone_service:
        raise HTTPException(status_code=503, detail="区域服务未初始化")

    try:
        # 获取当前区域配置
        zones = zone_service.get_zones()
        if zone_name not in zones:
            raise HTTPException(status_code=404, detail=f"未找到区域: {zone_name}")

        # 更新区域配置
        current_zone = zones[zone_name]
        update_data = zone.dict(exclude_unset=True)

        for key, value in update_data.items():
            current_zone[key] = value

        # 保存更新
        success = zone_service.save_zones()

        if success:
            return {
                "status": "success",
                "message": f"成功更新区域: {zone_name}",
                "zone": current_zone
            }
        else:
            raise HTTPException(status_code=500, detail="更新区域失败")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新区域失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{zone_name}")
async def get_zone(zone_name: str):
    """获取单个区域详情"""
    if not zone_service:
        raise HTTPException(status_code=503, detail="区域服务未初始化")

    try:
        zones = zone_service.get_zones()
        if zone_name not in zones:
            raise HTTPException(status_code=404, detail=f"未找到区域: {zone_name}")

        return {
            "status": "success",
            "zone": zones[zone_name]
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取区域详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/save")
async def save_zones(config_path: Optional[str] = None):
    """保存区域配置到文件"""
    if not zone_service:
        raise HTTPException(status_code=503, detail="区域服务未初始化")

    try:
        success = zone_service.save_zones(config_path)

        if success:
            return {
                "status": "success",
                "message": "区域配置已保存"
            }
        else:
            raise HTTPException(status_code=500, detail="保存区域配置失败")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"保存区域配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
