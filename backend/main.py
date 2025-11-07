"""
PowerGuard V2 后端主入口
前后端完全分离架构
"""
import logging
import os
from pathlib import Path
from typing import Dict, Any
import yaml

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# API 路由
from api.rest import video, face, zones, events, rules
from api.websocket import video_stream

# 服务层
from services.tracking_service import TrackingService
from services.face_service import FaceService
from services.zone_service import ZoneService
from services.event_service import EventService

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# FastAPI 应用
app = FastAPI(
    title="PowerGuard V2 API",
    description="基于前后端分离架构的全时空巡检天眼系统",
    version="2.0.0",
)

# CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def load_config(config_path: str = None) -> Dict[str, Any]:
    """加载配置文件"""
    if config_path is None:
        backend_dir = Path(__file__).parent
        config_path = backend_dir.parent / "configs" / "app_config.yaml"

    config_path = Path(config_path)
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
            return data
    else:
        logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
    return {}


@app.on_event("startup")
async def startup_event():
    """应用启动时初始化所有服务"""
    logger.info("正在初始化 PowerGuard V2 后端服务...")

    # 加载配置
    config = load_config()
    app.state.config = config

    # 确认前端目录
    backend_dir = Path(__file__).parent
    frontend_dir = backend_dir.parent / "frontend" / "web"
    app.state.frontend_dir = frontend_dir

    if frontend_dir.exists():
        logger.info(f"前端目录: {frontend_dir}")
    else:
        logger.warning(f"前端目录不存在: {frontend_dir}")

    # 初始化人脸识别服务
    face_service_instance = None
    try:
        face_config = config.get("face", {})
        if face_config:
            face_service_instance = FaceService(face_config)
            face.init_face_service(face_service_instance)
            logger.info("人脸识别服务初始化成功")
    except Exception as e:
        logger.warning(f"人脸识别服务初始化失败: {e}")

    # 初始化区域监控服务
    zone_service_instance = None
    try:
        zone_config = config.get("zone", {})
        if zone_config:
            zone_service_instance = ZoneService(zone_config)
            zones.init_zone_service(zone_service_instance)
            logger.info("区域监控服务初始化成功")
    except Exception as e:
        logger.warning(f"区域监控服务初始化失败: {e}")

    # 初始化事件处理服务
    event_service_instance = None
    try:
        event_config = config.get("event", {})
        if event_config:
            event_service_instance = EventService(
                event_config, zone_service_instance)
            events.init_event_service(event_service_instance)
            logger.info("事件处理服务初始化成功")
    except Exception as e:
        logger.warning(f"事件处理服务初始化失败: {e}")

    # 初始化规则管理服务
    try:
        event_config = config.get("event", {})
        alert_config_path = event_config.get("alert_config_path")
        if alert_config_path:
            # 转换为绝对路径
            if not os.path.isabs(alert_config_path):
                project_root = Path(__file__).parent.parent
                alert_config_path = str(project_root / alert_config_path)
            rules.init_rules_service(alert_config_path)
            logger.info("规则管理服务初始化成功")
    except Exception as e:
        logger.warning(f"规则管理服务初始化失败: {e}")

    # 初始化跟踪服务（集成所有功能）
    tracking_service_instance = None
    try:
        tracking_service_instance = TrackingService(
            config=config,
            face_service=face_service_instance,
            zone_service=zone_service_instance,
            event_service=event_service_instance
        )

        # 注入到各个 API 模块
        video.init_tracking_service(tracking_service_instance)
        video_stream.init_tracking_service(tracking_service_instance)

        logger.info("跟踪服务初始化成功（已集成所有功能）")
    except Exception as e:
        logger.warning(f"跟踪服务初始化失败: {e}")

    logger.info("所有服务初始化完成")


# 注册 REST API 路由
app.include_router(video.router, prefix="/api/v1")
app.include_router(face.router, prefix="/api/v1")
app.include_router(zones.router, prefix="/api/v1")
app.include_router(events.router, prefix="/api/v1")
app.include_router(rules.router, prefix="/api/v1")

# 注册 WebSocket 路由
app.add_websocket_route("/ws/video", video_stream.video_stream)


# 根路径 - 返回前端首页
@app.get("/")
async def root():
    """返回前端首页"""
    frontend_dir = app.state.frontend_dir
    index_file = frontend_dir / "index.html"

    if index_file.exists():
        return FileResponse(str(index_file))
    else:
        return {
            "name": "PowerGuard V2 API",
            "version": "2.0.0",
            "status": "running",
            "docs": "/docs",
            "message": "前端文件未找到，请访问 /docs 查看 API 文档",
        }


@app.get("/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy", "version": "2.0.0"}


@app.get("/favicon.ico")
async def favicon():
    """Favicon"""
    from fastapi.responses import Response
    return Response(status_code=204)


# 静态文件服务
STATIC_EXTENSIONS = [".css", ".js", ".jpg", ".jpeg", ".png",
                     ".gif", ".svg", ".ico", ".woff", ".woff2", ".ttf", ".eot"]


def is_static_file(path: str) -> bool:
    """检查是否是静态文件"""
    return any(path.endswith(ext) for ext in STATIC_EXTENSIONS)


@app.get("/{file_path:path}")
async def serve_files(file_path: str):
    """提供静态文件和HTML页面"""
    frontend_dir = app.state.frontend_dir

    # 处理 /web/* 路径
    if file_path.startswith("web/"):
        # 移除 web/ 前缀，直接在 frontend/web 目录查找
        relative_path = file_path[4:]  # 移除 "web/"
        file = frontend_dir / relative_path
        if file.exists() and file.is_file():
            return FileResponse(str(file))

    # 尝试直接文件路径（相对于 frontend/web）
    file = frontend_dir / file_path
    if file.exists() and file.is_file():
        return FileResponse(str(file))

    # 尝试 pages 子目录（用于HTML页面）
    if file_path.endswith('.html'):
        pages_file = frontend_dir / "pages" / file_path
        if pages_file.exists() and pages_file.is_file():
            return FileResponse(str(pages_file))

    # 返回 404
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=404, content={"error": "Not found", "path": file_path})


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
