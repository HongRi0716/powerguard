"""
人脸管理 API
"""
from fastapi import APIRouter, UploadFile, File, HTTPException, Form
from typing import List, Optional
import logging
import cv2
import numpy as np
import json

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/face", tags=["face"])

# 全局服务实例
face_service = None


def init_face_service(service):
    """初始化人脸服务"""
    global face_service
    face_service = service


@router.get("/list")
async def list_faces():
    """获取已知人脸列表"""
    if not face_service:
        raise HTTPException(status_code=503, detail="人脸服务未初始化")

    try:
        faces = face_service.get_known_faces()
        return {
            "status": "success",
            "count": len(faces),
            "faces": faces
        }
    except Exception as e:
        logger.error(f"获取人脸列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/register")
async def register_face(
    person_name: str = Form(...),
    files: List[UploadFile] = File(...),
    role: Optional[str] = Form(None),
    authorized_zones: Optional[str] = Form(None),
    notes: Optional[str] = Form(None)
):
    """
    注册新的人脸

    Args:
        person_name: 人员姓名
        files: 人脸图像文件列表
        role: 角色（可选）
        authorized_zones: 授权区域（JSON字符串，可选）
        notes: 备注（可选）
    """
    if not face_service:
        raise HTTPException(status_code=503, detail="人脸服务未初始化")

    try:
        # 读取图像
        face_images = []
        for file in files:
            contents = await file.read()
            nparr = np.frombuffer(contents, np.uint8)
            image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if image is not None:
                face_images.append(image)

        if not face_images:
            raise HTTPException(status_code=400, detail="没有有效的图像")

        # 构建元数据
        metadata = {}
        if role:
            metadata["role"] = role
        if authorized_zones:
            try:
                metadata["authorized_zones"] = json.loads(authorized_zones)
            except:
                metadata["authorized_zones"] = []
        if notes:
            metadata["notes"] = notes

        # 注册人脸
        success = face_service.register_face(
            face_images, person_name, metadata)

        if success:
            return {
                "status": "success",
                "message": f"成功注册人脸: {person_name}",
                "person_name": person_name
            }
        else:
            raise HTTPException(status_code=400, detail="注册失败，可能未检测到人脸")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"注册人脸失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{person_name}")
async def delete_face(person_name: str):
    """删除已知人脸"""
    if not face_service:
        raise HTTPException(status_code=503, detail="人脸服务未初始化")

    try:
        success = face_service.remove_face(person_name)

        if success:
            return {
                "status": "success",
                "message": f"已删除人脸: {person_name}"
            }
        else:
            raise HTTPException(
                status_code=404, detail=f"未找到人脸: {person_name}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除人脸失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{person_name}/details")
async def get_face_details(person_name: str):
    """获取人脸详细信息"""
    if not face_service:
        raise HTTPException(status_code=503, detail="人脸服务未初始化")

    try:
        # 获取人员信息
        faces = face_service.get_known_faces()
        person = next(
            (f for f in faces if f["person_name"] == person_name), None)

        if not person:
            raise HTTPException(
                status_code=404, detail=f"未找到人员: {person_name}")

        # 获取人脸图片文件列表
        known_faces_dir = face_service.face_recognizer.known_faces_dir if face_service.face_recognizer else None
        image_files = []

        if known_faces_dir:
            person_dir = Path(known_faces_dir) / person_name
            if person_dir.exists():
                # 获取所有图片文件
                for ext in ['.jpg', '.jpeg', '.png']:
                    image_files.extend(
                        [f.name for f in person_dir.glob(f'*{ext}')])

        return {
            "status": "success",
            "person": {
                **person,
                "image_files": image_files,
                "image_count": len(image_files)
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取人脸详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{person_name}/image/{image_name}")
async def get_face_image(person_name: str, image_name: str):
    """获取人脸图片"""
    if not face_service:
        raise HTTPException(status_code=503, detail="人脸服务未初始化")

    try:
        from fastapi.responses import FileResponse

        known_faces_dir = face_service.face_recognizer.known_faces_dir if face_service.face_recognizer else None

        if not known_faces_dir:
            raise HTTPException(status_code=503, detail="人脸存储目录未配置")

        image_path = Path(known_faces_dir) / person_name / image_name

        if not image_path.exists():
            raise HTTPException(status_code=404, detail="图片文件不存在")

        return FileResponse(str(image_path))

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取人脸图片失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{person_name}")
async def update_face(
    person_name: str,
    role: Optional[str] = Form(None),
    authorized_zones: Optional[str] = Form(None),
    notes: Optional[str] = Form(None)
):
    """更新人员信息"""
    if not face_service:
        raise HTTPException(status_code=503, detail="人脸服务未初始化")

    try:
        # 检查人员是否存在
        faces = face_service.get_known_faces()
        person = next(
            (f for f in faces if f["person_name"] == person_name), None)

        if not person:
            raise HTTPException(
                status_code=404, detail=f"未找到人员: {person_name}")

        # 更新元数据
        metadata = {}
        if role:
            metadata["role"] = role
        if authorized_zones:
            try:
                metadata["authorized_zones"] = json.loads(authorized_zones)
            except:
                metadata["authorized_zones"] = []
        if notes:
            metadata["notes"] = notes

        # 加载现有元数据
        metadata_path = face_service.face_config.get("metadata_path")
        if metadata_path:
            project_root = Path(__file__).parent.parent.parent.parent
            if not os.path.isabs(metadata_path):
                metadata_path = str(project_root / metadata_path)

            try:
                with open(metadata_path, 'r', encoding='utf-8') as f:
                    all_metadata = json.load(f)
            except:
                all_metadata = {}

            # 更新特定人员的元数据
            if person_name not in all_metadata:
                all_metadata[person_name] = {}

            all_metadata[person_name].update(metadata)

            # 保存元数据
            with open(metadata_path, 'w', encoding='utf-8') as f:
                json.dump(all_metadata, f, ensure_ascii=False, indent=2)

            return {
                "status": "success",
                "message": f"成功更新人员信息: {person_name}",
                "metadata": all_metadata[person_name]
            }
        else:
            raise HTTPException(status_code=500, detail="元数据路径未配置")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新人员信息失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/recognize")
async def recognize_face(file: UploadFile = File(...)):
    """识别单个人脸"""
    if not face_service:
        raise HTTPException(status_code=503, detail="人脸服务未初始化")

    try:
        # 读取图像
        contents = await file.read()
        nparr = np.frombuffer(contents, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if image is None:
            raise HTTPException(status_code=400, detail="无法解码图像")

        # 识别人脸
        result = face_service.recognize_face(image)

        return {
            "status": "success",
            "result": result
        }

    except Exception as e:
        logger.error(f"识别人脸失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
