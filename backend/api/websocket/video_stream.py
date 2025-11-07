"""
WebSocket 视频流处理
"""
from fastapi import WebSocket, WebSocketDisconnect
import logging
import cv2
import numpy as np
import json
import base64

logger = logging.getLogger(__name__)

# 全局跟踪服务
tracking_service = None


def init_tracking_service(service):
    """初始化跟踪服务"""
    global tracking_service
    tracking_service = service


async def video_stream(websocket: WebSocket):
    """
    WebSocket 视频流处理端点

    接收格式：
    {
        "type": "frame",
        "data": "base64_encoded_image",
        "config": {
            "text_prompt": "person",
            "threshold": 0.3,
            "enable_face": true,
            "enable_zone": true,
            "enable_event": true
        }
    }

    返回格式：
    {
        "type": "result",
        "detections": [...],
        "events": [...],
        "annotated_frame": "base64_encoded_image"
    }
    """
    await websocket.accept()
    logger.info("WebSocket 连接已建立")

    try:
        while True:
            # 接收消息
            data = await websocket.receive_text()
            message = json.loads(data)

            msg_type = message.get("type")

            if msg_type == "frame":
                # 处理帧数据
                await handle_frame(websocket, message)

            elif msg_type == "reset":
                # 重置跟踪器
                if tracking_service:
                    tracking_service.reset_tracker()
                await websocket.send_json({
                    "type": "reset_success",
                    "message": "跟踪器已重置"
                })

            elif msg_type == "config":
                # 配置更新
                await websocket.send_json({
                    "type": "config_updated",
                    "message": "配置已更新"
                })

            elif msg_type == "ping":
                # 心跳
                await websocket.send_json({"type": "pong"})

            else:
                await websocket.send_json({
                    "type": "error",
                    "message": f"未知消息类型: {msg_type}"
                })

    except WebSocketDisconnect:
        logger.info("WebSocket 连接已断开")
    except Exception as e:
        logger.error(f"WebSocket 错误: {e}")
        try:
            await websocket.send_json({
                "type": "error",
                "message": str(e)
            })
        except:
            pass


async def handle_frame(websocket: WebSocket, message: dict):
    """处理单帧数据"""
    try:
        if not tracking_service:
            await websocket.send_json({
                "type": "error",
                "message": "跟踪服务未初始化"
            })
            return

        # 解码图像
        frame_data = message.get("data", "")
        config = message.get("config", {})

        # Base64 解码
        frame_bytes = base64.b64decode(frame_data)
        nparr = np.frombuffer(frame_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if frame is None:
            await websocket.send_json({
                "type": "error",
                "message": "无法解码图像"
            })
            return

        # 提取配置
        text_prompt = config.get("text_prompt", "person")
        threshold = config.get("threshold", 0.3)
        enable_face = config.get("enable_face", True)
        enable_zone = config.get("enable_zone", True)
        enable_event = config.get("enable_event", True)

        # 处理帧
        result = tracking_service.process_frame(
            frame=frame,
            text_prompt=text_prompt,
            threshold=threshold,
            enable_face=enable_face,
            enable_zone=enable_zone,
            enable_event=enable_event
        )

        # 构建响应
        detections = result.get("detections")
        events = result.get("events", [])

        response = {
            "type": "result",
            "detection_count": len(detections),
            "event_count": len(events),
            "detections": [],
            "events": events
        }

        # 转换检测结果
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
                    if "class_names" in detections.data:
                        detection_info["class_name"] = detections.data["class_names"][i]

                response["detections"].append(detection_info)

        # 可选：返回标注后的图像
        if config.get("return_annotated", False):
            annotated_frame = draw_annotations(frame, detections)
            _, buffer = cv2.imencode('.jpg', annotated_frame)
            frame_base64 = base64.b64encode(buffer).decode('utf-8')
            response["annotated_frame"] = frame_base64

        await websocket.send_json(response)

    except Exception as e:
        logger.error(f"处理帧失败: {e}")
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })


def draw_annotations(frame: np.ndarray, detections) -> np.ndarray:
    """在图像上绘制标注"""
    import supervision as sv

    annotated = frame.copy()

    if len(detections) == 0:
        return annotated

    # 绘制边界框
    box_annotator = sv.BoxAnnotator()
    label_annotator = sv.LabelAnnotator()

    # 构建标签
    labels = []
    for i in range(len(detections)):
        label_parts = []

        if detections.tracker_id is not None:
            label_parts.append(f"ID:{detections.tracker_id[i]}")

        if detections.data and "face_id" in detections.data:
            face_id = detections.data["face_id"][i]
            if face_id and face_id != "Unknown":
                label_parts.append(f"Face:{face_id}")

        if detections.data and "class_names" in detections.data:
            label_parts.append(detections.data["class_names"][i])

        labels.append(" | ".join(label_parts) if label_parts else "Object")

    annotated = box_annotator.annotate(annotated, detections)
    annotated = label_annotator.annotate(annotated, detections, labels)

    return annotated
