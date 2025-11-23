"""
视频处理 API
包含基础处理和高级交互式跟踪功能
"""
from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from fastapi.responses import StreamingResponse, JSONResponse
from typing import Optional, List
from pydantic import BaseModel
import logging
import cv2
import numpy as np
import io
import json
import base64

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/video", tags=["video"])

# 全局服务实例
tracking_service = None


def init_tracking_service(service):
    """初始化跟踪服务"""
    global tracking_service
    tracking_service = service


async def decode_uploaded_image(file: UploadFile) -> np.ndarray:
    """
    解码上传的图像文件

    Args:
        file: FastAPI UploadFile对象

    Returns:
        np.ndarray: 解码后的图像

    Raises:
        HTTPException: 如果图像无法解码
    """
    try:
        # 读取文件内容
        contents = await file.read()

        # 验证文件内容
        if not contents or len(contents) == 0:
            logger.error(f"上传的文件为空: {file.filename}")
            raise HTTPException(
                status_code=400,
                detail=f"上传的文件为空: {file.filename}"
            )

        logger.debug(
            f"收到图像文件: {file.filename}, 大小: {len(contents)} bytes, 类型: {file.content_type}")

        # 解码图像
        nparr = np.frombuffer(contents, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if image is None:
            logger.error(
                f"无法解码图像: 文件名={file.filename}, "
                f"类型={file.content_type}, 大小={len(contents)} bytes"
            )
            raise HTTPException(
                status_code=400,
                detail=(
                    f"无法解码图像。请确保上传的是有效的图像文件(jpg/png/bmp等)。"
                    f"文件: {file.filename}, 类型: {file.content_type}"
                )
            )

        logger.debug(f"成功解码图像: {image.shape}")
        return image

    except HTTPException:
        # 重新抛出 HTTPException
        raise
    except Exception as e:
        logger.error(f"解码图像时发生异常: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"处理图像时发生错误: {str(e)}"
        )


@router.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    """上传视频文件"""
    try:
        # 保存上传的视频
        contents = await file.read()

        # 这里可以保存到临时目录或直接处理
        return {
            "status": "success",
            "filename": file.filename,
            "size": len(contents),
            "message": "视频上传成功"
        }
    except Exception as e:
        logger.error(f"上传视频失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/detect")
async def detect_objects(
    file: UploadFile = File(...),
    text_prompt: str = Form("person"),
    threshold: float = Form(0.3)
):
    """
    对上传的图像进行目标检测
    """
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        # 解码图像
        image = await decode_uploaded_image(file)

        # 执行检测
        detections = tracking_service.detect_from_text(
            image, text_prompt, threshold
        )

        # 转换结果
        results = {
            "count": len(detections),
            "detections": []
        }

        if len(detections) > 0:
            for i in range(len(detections)):
                box = detections.xyxy[i].tolist()
                conf = float(
                    detections.confidence[i]) if detections.confidence is not None else 0.0

                detection_data = {
                    "box": box,
                    "confidence": conf,
                    "class_name": detections.data.get("class_names", [])[i] if detections.data else "unknown"
                }
                results["detections"].append(detection_data)

        return results

    except Exception as e:
        logger.error(f"检测失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/process_frame")
async def process_frame(
    file: UploadFile = File(...),
    text_prompt: Optional[str] = Form(None),
    threshold: Optional[float] = Form(0.3),
    enable_face: bool = Form(True),
    enable_zone: bool = Form(True),
    enable_event: bool = Form(True)
):
    """
    处理单帧图像（完整流程）
    """
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        # 解码图像
        frame = await decode_uploaded_image(file)

        # 处理帧
        result = tracking_service.process_frame(
            frame=frame,
            text_prompt=text_prompt,
            threshold=threshold,
            enable_face=enable_face,
            enable_zone=enable_zone,
            enable_event=enable_event
        )

        # 转换结果
        detections = result.get("detections")
        events = result.get("events", [])

        response_data = {
            "detection_count": len(detections),
            "event_count": len(events),
            "detections": [],
            "events": events
        }

        if len(detections) > 0:
            for i in range(len(detections)):
                detection_info = {
                    "box": detections.xyxy[i].tolist(),
                    "tracker_id": int(detections.tracker_id[i]) if detections.tracker_id is not None else None,
                }

                if detections.confidence is not None:
                    detection_info["confidence"] = float(
                        detections.confidence[i])

                if detections.data:
                    if "face_id" in detections.data:
                        detection_info["face_id"] = detections.data["face_id"][i]
                    if "zone_names" in detections.data:
                        detection_info["zones"] = detections.data["zone_names"][i]

                response_data["detections"].append(detection_info)

        return response_data

    except Exception as e:
        logger.error(f"处理帧失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tracker/config")
async def get_tracker_config():
    """获取跟踪器配置"""
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        tracker_config = tracking_service.config.get("tracker", {})
        return {
            "status": "success",
            "config": {
                "type": tracker_config.get("type", "bytetrack"),
                "params": {
                    "track_activation_threshold": tracker_config.get("track_activation_threshold", 0.25),
                    "lost_track_buffer": tracker_config.get("lost_track_buffer", 30),
                    "minimum_matching_threshold": tracker_config.get("minimum_matching_threshold", 0.8),
                    "frame_rate": tracker_config.get("frame_rate", 30)
                }
            }
        }
    except Exception as e:
        logger.error(f"获取跟踪器配置失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tracker/status")
async def get_tracker_status():
    """获取跟踪器状态"""
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        tracker_type = tracking_service.config.get(
            "tracker", {}).get("type", "bytetrack")

        # 获取跟踪器统计信息
        stats = {
            "tracker_type": tracker_type,
            "is_active": tracking_service.tracker is not None,
            "total_processed_frames": 0,  # 可以添加帧计数器
        }

        return {
            "status": "success",
            "tracker_status": stats
        }
    except Exception as e:
        logger.error(f"获取跟踪器状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reset_tracker")
async def reset_tracker():
    """重置跟踪器"""
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        tracking_service.reset_tracker()
        return {"status": "success", "message": "跟踪器已重置"}
    except Exception as e:
        logger.error(f"重置跟踪器失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/track")
async def track_objects(
    file: UploadFile = File(...),
    text_prompt: Optional[str] = Form(None),
    mode: str = Form("auto"),
):
    """
    视频跟踪接口（兼容原版）

    Args:
        file: 图像文件
        text_prompt: 文本提示（用于检测）
        mode: 模式（auto/sam2）
    """
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        # 解码图像
        frame = await decode_uploaded_image(file)

        # 使用跟踪服务处理
        result = tracking_service.process_frame(
            frame=frame,
            text_prompt=text_prompt,
            threshold=0.3,
            enable_face=False,  # 跟踪模式不启用人脸识别
            enable_zone=False,
            enable_event=False
        )

        detections = result.get("detections")

        # 转换结果
        response = {
            "boxes": detections.xyxy.tolist() if len(detections) > 0 else [],
            "confidence": detections.confidence.tolist() if detections.confidence is not None else [],
            "tracker_ids": detections.tracker_id.tolist() if detections.tracker_id is not None else [],
            "meta": {}
        }

        # 如果有额外数据
        if detections.data:
            response["meta"] = {
                k: (v.tolist() if hasattr(v, "tolist") else v)
                for k, v in detections.data.items()
            }

        return response

    except Exception as e:
        logger.error(f"跟踪失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================================
# 高级交互式跟踪功能 (Advanced Interactive Tracking)
# ============================================================================

# 数据模型
class PointPrompt(BaseModel):
    """点提示"""
    coords: List[List[float]]  # [[x, y], [x, y], ...]
    labels: List[int]           # [1, 1, 0, ...]  1=前景, 0=背景


class BoxPrompt(BaseModel):
    """框提示"""
    boxes: List[List[float]]    # [[x1, y1, x2, y2], ...]


class TextPrompt(BaseModel):
    """文本提示"""
    text: str                   # "person wearing red shirt"
    box_threshold: Optional[float] = 0.3
    text_threshold: Optional[float] = 0.25


class TrackingInitRequest(BaseModel):
    """跟踪初始化请求"""
    tracker_type: str           # "deaot" | "sam2"
    prompt_type: str            # "point" | "box" | "text"
    frame_data: str             # base64编码的图像
    point_prompt: Optional[PointPrompt] = None
    box_prompt: Optional[BoxPrompt] = None
    text_prompt: Optional[TextPrompt] = None


class TrackingUpdateRequest(BaseModel):
    """跟踪更新请求"""
    frame_data: str             # base64编码的图像
    frame_idx: int


# API端点
@router.post("/advanced/initialize_tracking")
async def initialize_tracking(request: TrackingInitRequest):
    """
    初始化交互式跟踪

    支持三种提示方式：
    1. 点提示 (Point Prompts): 用户点击图像上的点
    2. 框提示 (Box Prompts): 用户拖拽框选区域
    3. 文本提示 (Text Prompts): 用户输入文本描述
    """
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        # 解码图像
        frame = decode_base64_image(request.frame_data)
        logger.info(
            f"收到跟踪初始化请求: 跟踪器={request.tracker_type}, 提示类型={request.prompt_type}")

        # 根据提示类型和跟踪器类型处理不同的输入
        detections = None
        masks = None
        h, w = frame.shape[:2]
        segmentor = getattr(tracking_service, 'segmentor', None)
        import supervision as sv

        # ========== 处理逻辑：根据跟踪器类型和提示类型 ==========

        if request.tracker_type == "deaot":
            # DeAOT处理逻辑：
            # - 文本提示：检测器 → 分割器 → DeAOT
            # - 点/框提示：分割器 → DeAOT

            if request.prompt_type == "text":
                # 文本提示：检测器给出框 → 分割器给出分割掩码 → DeAOT
                if not request.text_prompt:
                    raise HTTPException(
                        status_code=400, detail="文本提示模式需要提供文本描述")

                text = request.text_prompt.text
                box_threshold = request.text_prompt.box_threshold or 0.3
                logger.info(f"DeAOT文本提示: '{text}' -> 检测器 -> 分割器 -> DeAOT")

                # 步骤1: 使用检测器检测对象
                detections = tracking_service.detect_from_text(
                    frame, text, box_threshold
                )

                if len(detections) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": f"未检测到匹配 '{text}' 的对象",
                        "object_count": 0
                    })

                logger.info(f"检测到 {len(detections)} 个对象")

                # 步骤2: 使用分割器从检测框生成掩码
                if not segmentor:
                    return JSONResponse(content={
                        "success": False,
                        "message": "DeAOT文本提示需要分割服务，但分割服务未初始化",
                        "object_count": 0
                    })

                masks = []
                valid_detections = []
                for i in range(len(detections)):
                    box = detections.xyxy[i]
                    # segment_from_box返回单个掩码或None
                    mask = segmentor.segment_from_box(frame, box)
                    if mask is not None:
                        # 确保mask是numpy数组
                        if isinstance(mask, np.ndarray):
                            # 如果是3D数组，取第一个
                            if mask.ndim == 3:
                                mask = mask[0]
                            if mask.sum() > 0:
                                masks.append(mask)
                                valid_detections.append(i)
                        else:
                            logger.warning(f"检测框 {i} 的分割结果格式不正确: {type(mask)}")

                if len(masks) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": "未能从检测框生成有效的分割掩码",
                        "object_count": 0
                    })

                # 更新detections为有效的检测结果
                if len(valid_detections) < len(detections):
                    detections = sv.Detections(
                        xyxy=detections.xyxy[valid_detections],
                        confidence=detections.confidence[valid_detections] if detections.confidence is not None else np.ones(
                            len(valid_detections)),
                        class_id=detections.class_id[valid_detections] if detections.class_id is not None else np.zeros(
                            len(valid_detections), dtype=int)
                    )

            elif request.prompt_type == "point":
                # 点提示：分割器给出分割掩码 → DeAOT（不需要提取边界框）
                if not request.point_prompt or not request.point_prompt.coords:
                    raise HTTPException(status_code=400, detail="点提示模式需要提供点坐标")

                coords = request.point_prompt.coords
                labels = request.point_prompt.labels
                logger.info(f"DeAOT点提示: {len(coords)} 个点 -> 分割器 -> DeAOT")

                if not segmentor:
                    return JSONResponse(content={
                        "success": False,
                        "message": "DeAOT点提示需要分割服务，但分割服务未初始化",
                        "object_count": 0
                    })

                # 将归一化坐标转换为像素坐标
                pixel_coords = np.array([[int(x * w), int(y * h)]
                                        for x, y in coords])
                point_labels = np.array(labels)

                # 使用分割器从点生成掩码
                masks_result = segmentor.segment_from_points(
                    frame, pixel_coords, point_labels
                )

                if masks_result is None or len(masks_result) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": "未能从点提示生成有效的分割掩码",
                        "object_count": 0
                    })

                # 直接使用掩码，不需要提取边界框
                valid_masks = []
                for mask in masks_result:
                    if mask is not None:
                        # 处理不同维度的掩码
                        if isinstance(mask, np.ndarray):
                            # 如果是3D数组，取第一个
                            if mask.ndim == 3:
                                mask = mask[0]
                            if mask.sum() > 0:
                                valid_masks.append(mask)

                if len(valid_masks) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": "未能从点提示生成有效的分割掩码",
                        "object_count": 0
                    })

                # 创建空的detections（DeAOT只需要掩码）
                detections = sv.Detections.empty()
                masks = valid_masks

            elif request.prompt_type == "box":
                # 框提示：分割器给出分割掩码 → DeAOT
                if not request.box_prompt or not request.box_prompt.boxes:
                    raise HTTPException(status_code=400, detail="框提示模式需要提供边界框")

                boxes = request.box_prompt.boxes
                logger.info(f"DeAOT框提示: {len(boxes)} 个框 -> 分割器 -> DeAOT")

                if not segmentor:
                    return JSONResponse(content={
                        "success": False,
                        "message": "DeAOT框提示需要分割服务，但分割服务未初始化",
                        "object_count": 0
                    })

                # 将归一化坐标转换为像素坐标
                pixel_boxes = []
                for box in boxes:
                    x1, y1, x2, y2 = box
                    pixel_boxes.append([
                        int(x1 * w), int(y1 * h),
                        int(x2 * w), int(y2 * h)
                    ])

                # 使用分割器从框生成掩码
                pixel_boxes_np = np.array(pixel_boxes, dtype=np.float32)
                masks_result = segmentor.segment_from_boxes(
                    frame, pixel_boxes_np
                )

                if masks_result is None or len(masks_result) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": "未能从框提示生成有效的分割掩码",
                        "object_count": 0
                    })

                # 确保掩码数量与框数量一致
                valid_masks = []
                valid_indices = []
                for i, mask in enumerate(masks_result):
                    if mask is not None:
                        # 处理不同维度的掩码
                        if isinstance(mask, np.ndarray):
                            # 如果是3D数组，取第一个
                            if mask.ndim == 3:
                                mask = mask[0]
                            if mask.sum() > 0:
                                valid_masks.append(mask)
                                valid_indices.append(i)

                if len(valid_masks) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": "未能从框提示生成有效的分割掩码",
                        "object_count": 0
                    })

                # 只保留有效掩码对应的框
                valid_pixel_boxes = [pixel_boxes[i] for i in valid_indices]
                xyxy = np.array(valid_pixel_boxes, dtype=np.float32)
                detections = sv.Detections(
                    xyxy=xyxy,
                    confidence=np.ones(len(valid_masks)),
                    class_id=np.zeros(len(valid_masks), dtype=int)
                )
                masks = valid_masks

            else:
                raise HTTPException(
                    status_code=400, detail=f"DeAOT不支持的提示类型: {request.prompt_type}")

            # 初始化DeAOT跟踪器
            from models.tracking.deaot_tracker import DeAOTTracker
            if not isinstance(tracking_service.tracker, DeAOTTracker):
                raise HTTPException(
                    status_code=503, detail="DeAOT跟踪器未正确初始化")

            if masks and len(masks) > 0:
                tracking_service.tracker.initialize(
                    frame, detections, masks)
                logger.info(f"DeAOT跟踪器已初始化，跟踪 {len(masks)} 个对象")
            else:
                return JSONResponse(content={
                    "success": False,
                    "message": "未能生成有效的掩码，无法初始化DeAOT跟踪器",
                    "object_count": 0
                })

        elif request.tracker_type == "sam2":
            # SAM2处理逻辑：
            # - 点/框提示：直接输入到SAM2
            # - 文本提示：检测器 → 分割器 → SAM2

            from models.tracking.sam2_tracker import SAM2Tracker
            if not isinstance(tracking_service.tracker, SAM2Tracker):
                raise HTTPException(
                    status_code=503, detail="SAM2跟踪器未正确初始化")

            if request.prompt_type == "point":
                # 点提示：直接输入到SAM2
                if not request.point_prompt or not request.point_prompt.coords:
                    raise HTTPException(status_code=400, detail="点提示模式需要提供点坐标")

                logger.info(f"SAM2点提示: 直接输入到SAM2")
                pixel_coords = np.array([[int(x * w), int(y * h)]
                                        for x, y in request.point_prompt.coords])
                tracking_service.tracker.initialize_with_points(
                    frame, pixel_coords, np.array(request.point_prompt.labels)
                )

                # 创建detections用于返回（SAM2内部会处理）
                detections = sv.Detections.empty()

            elif request.prompt_type == "box":
                # 框提示：直接输入到SAM2
                if not request.box_prompt or not request.box_prompt.boxes:
                    raise HTTPException(status_code=400, detail="框提示模式需要提供边界框")

                logger.info(f"SAM2框提示: 直接输入到SAM2")
                pixel_boxes = [
                    [int(b[0]*w), int(b[1]*h), int(b[2]*w), int(b[3]*h)]
                    for b in request.box_prompt.boxes
                ]
                tracking_service.tracker.initialize_with_boxes(
                    frame, pixel_boxes)

                # 创建detections用于返回
                xyxy = np.array(pixel_boxes, dtype=np.float32)
                detections = sv.Detections(
                    xyxy=xyxy,
                    confidence=np.ones(len(pixel_boxes)),
                    class_id=np.zeros(len(pixel_boxes), dtype=int)
                )

            elif request.prompt_type == "text":
                # 文本提示：检测器检测对象 → 生成检测框 → 直接输给SAM2（不需要分割器）
                if not request.text_prompt:
                    raise HTTPException(
                        status_code=400, detail="文本提示模式需要提供文本描述")

                text = request.text_prompt.text
                box_threshold = request.text_prompt.box_threshold or 0.3
                logger.info(f"SAM2文本提示: '{text}' -> 检测器 -> SAM2")

                # 使用检测器检测对象
                detections = tracking_service.detect_from_text(
                    frame, text, box_threshold
                )

                if len(detections) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": f"未检测到匹配 '{text}' 的对象",
                        "object_count": 0
                    })

                # 直接将检测框输给SAM2
                pixel_boxes = []
                for i in range(len(detections)):
                    box = detections.xyxy[i]
                    pixel_boxes.append(
                        [int(box[0]), int(box[1]), int(box[2]), int(box[3])])

                tracking_service.tracker.initialize_with_boxes(
                    frame, pixel_boxes)
                logger.info(f"SAM2跟踪器已使用检测框初始化，跟踪 {len(detections)} 个对象")

            else:
                raise HTTPException(
                    status_code=400, detail=f"SAM2不支持的提示类型: {request.prompt_type}")

            logger.info(
                f"SAM2跟踪器已初始化，跟踪 {len(detections) if detections else 0} 个对象")

        elif request.tracker_type == "bytetrack":
            # ByteTrack只需要检测结果，会在后续帧中自动跟踪
            # 对于ByteTrack，需要从文本提示获取检测结果
            if request.prompt_type == "text":
                if not request.text_prompt:
                    raise HTTPException(
                        status_code=400, detail="文本提示模式需要提供文本描述")

                text = request.text_prompt.text
                box_threshold = request.text_prompt.box_threshold or 0.3
                detections = tracking_service.detect_from_text(
                    frame, text, box_threshold
                )

                if len(detections) == 0:
                    return JSONResponse(content={
                        "success": False,
                        "message": f"未检测到匹配 '{text}' 的对象",
                        "object_count": 0
                    })
            elif request.prompt_type == "box":
                if not request.box_prompt or not request.box_prompt.boxes:
                    raise HTTPException(status_code=400, detail="框提示模式需要提供边界框")

                boxes = request.box_prompt.boxes
                pixel_boxes = []
                for box in boxes:
                    x1, y1, x2, y2 = box
                    pixel_boxes.append([
                        int(x1 * w), int(y1 * h),
                        int(x2 * w), int(y2 * h)
                    ])

                xyxy = np.array(pixel_boxes, dtype=np.float32)
                detections = sv.Detections(
                    xyxy=xyxy,
                    confidence=np.ones(len(pixel_boxes)),
                    class_id=np.zeros(len(pixel_boxes), dtype=int)
                )
            else:
                return JSONResponse(content={
                    "success": False,
                    "message": f"ByteTrack不支持提示类型: {request.prompt_type}",
                    "object_count": 0
                })

            logger.info(f"ByteTrack将在后续帧中自动跟踪 {len(detections)} 个对象")

        else:
            # 不支持的跟踪器类型
            return JSONResponse(content={
                "success": False,
                "message": f"不支持的跟踪器类型: {request.tracker_type}",
                "object_count": 0
            })

        # 生成掩码预览
        mask_preview = ""
        if masks:
            # 创建彩色掩码叠加
            overlay = frame.copy()
            colors = [
                (255, 0, 0), (0, 255, 0), (0, 0, 255),
                (255, 255, 0), (255, 0, 255), (0, 255, 255)
            ]

            for i, mask in enumerate(masks):
                color = colors[i % len(colors)]
                colored_mask = np.zeros_like(frame)
                colored_mask[mask > 0] = color
                overlay = cv2.addWeighted(overlay, 1, colored_mask, 0.4, 0)

            # 转换为base64
            mask_preview = encode_image_to_base64(overlay)

        # 确定对象数量（优先使用masks，如果没有则使用detections）
        object_count = len(masks) if masks else (
            len(detections) if detections else 0)

        return JSONResponse(content={
            "success": True,
            "tracker_type": request.tracker_type,
            "prompt_type": request.prompt_type,
            "object_count": object_count,
            "mask_preview": mask_preview,
            "message": f"成功初始化跟踪 {object_count} 个对象",
            "detections": [
                {
                    "box": detections.xyxy[i].tolist(),
                    "confidence": float(detections.confidence[i]) if detections.confidence is not None and i < len(detections.confidence) else 1.0
                }
                for i in range(len(detections))
            ] if detections and len(detections) > 0 else []
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"初始化跟踪失败: {e}")
        raise HTTPException(status_code=500, detail=f"初始化跟踪失败: {str(e)}")


@router.post("/advanced/track_frame")
async def track_frame_advanced(request: TrackingUpdateRequest):
    """
    跟踪下一帧（高级模式）

    在初始化后调用此接口进行持续跟踪
    """
    if not tracking_service:
        raise HTTPException(status_code=503, detail="跟踪服务未初始化")

    try:
        frame = decode_base64_image(request.frame_data)
        logger.debug(f"处理第 {request.frame_idx} 帧")

        # 使用跟踪服务处理帧
        result = tracking_service.process_frame(
            frame=frame,
            text_prompt=None,
            enable_face=False,
            enable_zone=False,
            enable_event=False
        )

        detections = result.get("detections")

        # 如果检测结果没有mask，尝试使用分割服务生成mask
        if len(detections) > 0 and (detections.mask is None or len(detections.mask) == 0):
            logger.debug("跟踪结果缺少mask，尝试使用分割服务生成")
            if tracking_service.segmentor and tracking_service.segmentor.is_available():
                try:
                    # 为每个跟踪框生成mask
                    masks = []
                    for i in range(len(detections)):
                        box = detections.xyxy[i]
                        mask = tracking_service.segmentor.segment_from_box(
                            frame, box)
                        if mask is not None:
                            # 确保mask是2D数组
                            if isinstance(mask, np.ndarray):
                                if mask.ndim == 3:
                                    mask = mask[0]
                                masks.append(mask)
                            else:
                                # 如果分割失败，创建空mask
                                masks.append(
                                    np.zeros(frame.shape[:2], dtype=bool))
                        else:
                            masks.append(np.zeros(frame.shape[:2], dtype=bool))

                    if len(masks) > 0:
                        # 更新detections添加mask
                        detections.mask = np.array(masks)
                        logger.debug(f"成功为 {len(masks)} 个对象生成mask")
                except Exception as e:
                    logger.warning(f"生成mask失败: {e}")
            else:
                logger.debug("分割服务不可用，无法生成mask")

        # 准备返回的对象信息
        tracked_objects = []
        if len(detections) > 0:
            for i in range(len(detections)):
                obj_info = {
                    "id": int(detections.tracker_id[i]) if detections.tracker_id is not None else i,
                    "box": detections.xyxy[i].tolist(),
                    "confidence": float(detections.confidence[i]) if detections.confidence is not None else 1.0
                }

                # 添加掩码信息（如果有）
                center_calculated = False
                if detections.mask is not None and i < len(detections.mask):
                    mask = detections.mask[i]
                    # 计算掩码的中心点和面积
                    if mask.sum() > 0:
                        ys, xs = np.where(mask > 0)
                        obj_info["center"] = [int(xs.mean()), int(ys.mean())]
                        obj_info["area"] = int(mask.sum())
                        center_calculated = True

                # 如果没有mask或mask为空，使用box中心作为降级方案
                if not center_calculated:
                    box = detections.xyxy[i]
                    center_x = int((box[0] + box[2]) / 2)
                    center_y = int((box[1] + box[3]) / 2)
                    obj_info["center"] = [center_x, center_y]
                    box_width = int(box[2] - box[0])
                    box_height = int(box[3] - box[1])
                    obj_info["area"] = box_width * box_height

                tracked_objects.append(obj_info)

        # 生成掩码叠加图（如果有掩码）
        mask_overlay = ""
        if detections.mask is not None and len(detections) > 0:
            overlay = frame.copy()
            colors = [
                (255, 0, 0), (0, 255, 0), (0, 0, 255),
                (255, 255, 0), (255, 0, 255), (0, 255, 255)
            ]

            for i in range(len(detections)):
                if i < len(detections.mask):
                    mask = detections.mask[i]
                    color = colors[i % len(colors)]
                    colored_mask = np.zeros_like(frame)
                    colored_mask[mask > 0] = color
                    overlay = cv2.addWeighted(overlay, 1, colored_mask, 0.4, 0)

            mask_overlay = encode_image_to_base64(overlay)

        return JSONResponse(content={
            "success": True,
            "frame_idx": request.frame_idx,
            "object_count": len(detections),
            "objects": tracked_objects,
            "mask_overlay": mask_overlay,
            "message": f"第 {request.frame_idx} 帧跟踪成功"
        })

    except Exception as e:
        logger.exception(f"跟踪帧失败: {e}")
        raise HTTPException(status_code=500, detail=f"跟踪帧失败: {str(e)}")


@router.get("/advanced/prompt_interface")
async def get_prompt_interface():
    """
    获取前端提示界面配置

    返回前端需要的所有交互配置
    """
    return JSONResponse(content={
        "success": True,
        "interface": {
            "trackers": [
                {
                    "id": "bytetrack",
                    "name": "ByteTrack",
                    "description": "高性能多目标跟踪",
                    "supports": ["text"],
                    "recommended_for": ["实时监控", "多目标场景"]
                },
                {
                    "id": "deaot",
                    "name": "DeAOT",
                    "description": "精确的视频对象分割跟踪",
                    "supports": ["point", "box", "text"],
                    "recommended_for": ["视频编辑", "精确分割"]
                },
                {
                    "id": "sam2",
                    "name": "SAM2",
                    "description": "端到端的视频分割跟踪",
                    "supports": ["point", "box", "text"],
                    "recommended_for": ["交互式标注", "快速原型"]
                }
            ],
            "prompt_types": [
                {
                    "id": "point",
                    "name": "点提示",
                    "icon": "cursor",
                    "description": "点击图像上的点来标记对象",
                    "interaction": "click",
                    "parameters": {
                        "min_points": 1,
                        "max_points": 10,
                        "labels": ["前景 (绿色)", "背景 (红色)"]
                    }
                },
                {
                    "id": "box",
                    "name": "框提示",
                    "icon": "square",
                    "description": "拖拽框选来标记对象区域",
                    "interaction": "drag",
                    "parameters": {
                        "min_boxes": 1,
                        "max_boxes": 5
                    }
                },
                {
                    "id": "text",
                    "name": "文本提示",
                    "icon": "text",
                    "description": "输入文本描述来查找对象",
                    "interaction": "input",
                    "parameters": {
                        "placeholder": "例如: 穿红色衣服的人",
                        "max_length": 100
                    }
                }
            ]
        }
    })


# 辅助函数
def decode_base64_image(base64_str: str) -> np.ndarray:
    """解码base64图像"""
    try:
        # 去除前缀（如果有）
        if ',' in base64_str:
            base64_str = base64_str.split(',')[1]

        # 解码
        img_data = base64.b64decode(base64_str)
        nparr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if frame is None:
            raise ValueError("无法解码图像")

        return frame
    except Exception as e:
        raise ValueError(f"图像解码失败: {e}")


def encode_image_to_base64(image: np.ndarray) -> str:
    """编码图像为base64"""
    _, buffer = cv2.imencode('.png', image)
    img_str = base64.b64encode(buffer).decode('utf-8')
    return f"data:image/png;base64,{img_str}"
