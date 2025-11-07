"""
人脸识别服务
"""
import logging
import numpy as np
import cv2
import supervision as sv
from pathlib import Path
import sys
from typing import Optional, List, Dict, Any
import json
import os

logger = logging.getLogger(__name__)

# 尝试导入人脸识别模块
try:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from models.face.face_detector import FaceDetector
    from models.face.face_recognizer import FaceRecognizer
    from core.id_association import IdAssociationModule
    FACE_AVAILABLE = True
except ImportError as e:
    logger.warning(f"人脸识别模块不可用: {e}")
    FACE_AVAILABLE = False


class FaceService:
    """人脸识别服务"""

    def __init__(self, face_config: dict):
        """
        初始化人脸服务

        Args:
            face_config: 人脸配置字典，包含:
                - detector_model: 检测模型配置
                - recognizer_model_path: 识别模型路径
                - known_faces_dir: 已知人脸目录
                - metadata_path: 元数据文件路径
                - threshold: 识别阈值
        """
        self.face_config = face_config
        self.face_detector = None
        self.face_recognizer = None
        self.id_association = None

        if not FACE_AVAILABLE:
            logger.warning("人脸识别功能不可用")
            return

        # 初始化人脸检测器
        try:
            detector_config = face_config.get("detector", {})
            self.face_detector = FaceDetector(
                model_selection=detector_config.get("model_selection", 0),
                min_detection_confidence=detector_config.get(
                    "min_detection_confidence", 0.5)
            )
            logger.info("人脸检测器初始化成功")
        except Exception as e:
            logger.warning(f"人脸检测器初始化失败: {e}")

        # 初始化人脸识别器
        if self.face_detector:
            try:
                recognizer_config = face_config.get("recognizer", {})
                model_path = recognizer_config.get("model_path")
                known_faces_dir = recognizer_config.get("known_faces_dir")

                # 解析相对路径
                project_root = Path(__file__).parent.parent.parent
                if model_path and not os.path.isabs(model_path):
                    model_path = str(project_root / model_path)
                if known_faces_dir and not os.path.isabs(known_faces_dir):
                    known_faces_dir = str(project_root / known_faces_dir)
                    os.makedirs(known_faces_dir, exist_ok=True)

                self.face_recognizer = FaceRecognizer(
                    model_path=model_path,
                    known_faces_dir=known_faces_dir,
                    face_detector=self.face_detector,
                    threshold=recognizer_config.get("threshold", 0.6)
                )
                logger.info("人脸识别器初始化成功")
            except Exception as e:
                logger.warning(f"人脸识别器初始化失败: {e}")

        # 初始化 ID 关联模块
        if self.face_detector and self.face_recognizer:
            try:
                metadata_path = face_config.get("metadata_path")
                if metadata_path and not os.path.isabs(metadata_path):
                    project_root = Path(__file__).parent.parent.parent
                    metadata_path = str(project_root / metadata_path)
                    os.makedirs(os.path.dirname(metadata_path), exist_ok=True)

                    # 创建空元数据文件
                    if not os.path.exists(metadata_path):
                        with open(metadata_path, 'w', encoding='utf-8') as f:
                            json.dump({}, f)

                self.id_association = IdAssociationModule(
                    face_detector=self.face_detector,
                    face_recognizer=self.face_recognizer,
                    metadata_path=metadata_path
                )
                logger.info("ID 关联模块初始化成功")
            except Exception as e:
                logger.warning(f"ID 关联模块初始化失败: {e}")

    def detect_faces(self, image: np.ndarray) -> sv.Detections:
        """检测图像中的人脸"""
        if not self.face_detector:
            return sv.Detections.empty()

        try:
            return self.face_detector.detect(image)
        except Exception as e:
            logger.error(f"人脸检测失败: {e}")
            return sv.Detections.empty()

    def recognize_face(self, face_image: np.ndarray) -> dict:
        """识别图像中的人脸，返回最佳匹配以及所有检测结果"""
        if not self.face_recognizer or not self.face_detector:
            return {
                'face_id': 'Unknown',
                'confidence': 0.0,
                'similarity': 0.0,
                'faces': [],
                'message': 'Face recognizer not initialized'
            }

        try:
            detections = self.face_detector.detect(face_image)

            if detections is None or len(detections) == 0:
                return {
                    'face_id': 'Unknown',
                    'confidence': 0.0,
                    'similarity': 0.0,
                    'faces': [],
                    'message': 'No face detected'
                }

            results = []
            h, w = face_image.shape[:2]

            for i in range(len(detections)):
                x1, y1, x2, y2 = detections.xyxy[i]
                x1, y1, x2, y2 = map(int, [x1, y1, x2, y2])

                # 限制在图像范围内，避免裁剪空数组
                x1 = max(0, min(w - 1, x1))
                y1 = max(0, min(h - 1, y1))
                x2 = max(x1 + 1, min(w, x2))
                y2 = max(y1 + 1, min(h, y2))

                face_crop = face_image[y1:y2, x1:x2]
                if face_crop.size == 0:
                    continue

                rec_result = self.face_recognizer.recognize(face_crop)
                rec_result['box'] = [x1, y1, x2, y2]
                results.append(rec_result)

            if not results:
                return {
                    'face_id': 'Unknown',
                    'confidence': 0.0,
                    'similarity': 0.0,
                    'faces': [],
                    'message': 'Failed to process detected faces'
                }

            best = max(results, key=lambda r: r.get('similarity', 0.0))
            return {
                'face_id': best.get('face_id', 'Unknown'),
                'confidence': best.get('confidence', 0.0),
                'similarity': best.get('similarity', 0.0),
                'box': best.get('box'),
                'faces': results
            }

        except Exception as e:
            logger.error(f"人脸识别失败: {e}")
            return {
                'face_id': 'Unknown',
                'confidence': 0.0,
                'similarity': 0.0,
                'faces': [],
                'message': str(e)
            }

    def associate_ids(self, frame: np.ndarray, detections: sv.Detections) -> sv.Detections:
        """关联跟踪 ID 和人脸 ID"""
        if not self.id_association:
            return detections

        try:
            return self.id_association.process_frame(frame, detections)
        except Exception as e:
            logger.error(f"ID 关联失败: {e}")
            return detections

    def register_face(
        self,
        face_images: List[np.ndarray],
        person_name: str,
        metadata: Optional[Dict] = None
    ) -> bool:
        """注册新的人脸"""
        if not self.face_recognizer:
            logger.warning("人脸识别器未初始化")
            return False

        try:
            import tempfile

            image_paths = []
            temp_files = []

            for i, img in enumerate(face_images):
                if img is None:
                    continue

                temp_file = tempfile.NamedTemporaryFile(
                    delete=False, suffix='.jpg',
                    prefix=f'face_register_{person_name}_{i}_'
                )
                temp_path = temp_file.name
                temp_file.close()

                cv2.imwrite(temp_path, img)
                image_paths.append(temp_path)
                temp_files.append(temp_path)

            if not image_paths:
                logger.error("没有有效的图像可以保存")
                return False

            # 注册人脸
            metadata_path = self.face_config.get("metadata_path")
            if hasattr(self.face_recognizer, 'add_new_known_face'):
                success = self.face_recognizer.add_new_known_face(
                    person_id=person_name,
                    image_paths=image_paths,
                    metadata_path=metadata_path,
                    metadata_entry=metadata
                )
            else:
                # 简单注册
                success = False
                for img in face_images:
                    if self.face_recognizer.register_face(img, person_name):
                        success = True
                        break

            # 清理临时文件
            for temp_path in temp_files:
                try:
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                except:
                    pass

            if success:
                logger.info(f"已注册人脸: {person_name}")
            return success

        except Exception as e:
            logger.error(f"注册人脸失败: {e}")
            return False

    def get_known_faces(self) -> List[Dict]:
        """获取已知人脸列表"""
        faces = []

        if self.face_recognizer and hasattr(self.face_recognizer, 'known_face_embeddings'):
            face_ids = list(self.face_recognizer.known_face_embeddings.keys())
        else:
            face_ids = []

        # 加载元数据
        metadata_path = self.face_config.get("metadata_path")
        metadata_dict = {}
        if metadata_path and os.path.exists(metadata_path):
            try:
                with open(metadata_path, 'r', encoding='utf-8') as f:
                    metadata_dict = json.load(f)
            except:
                pass

        # 合并数据
        all_ids = set(face_ids) | set(metadata_dict.keys())

        for person_id in sorted(all_ids):
            face_data = {
                "person_name": person_id,
                "face_id": person_id if person_id in face_ids else "N/A",
            }

            if person_id in metadata_dict:
                meta = metadata_dict[person_id]
                face_data["metadata"] = meta
                face_data["role"] = meta.get("role")
                face_data["authorized_zones"] = meta.get(
                    "authorized_zones", [])
                face_data["notes"] = meta.get("notes")

            faces.append(face_data)

        return faces

    def remove_face(self, person_name: str) -> bool:
        """删除已知人脸"""
        if not self.face_recognizer:
            return False

        try:
            if hasattr(self.face_recognizer, 'known_face_embeddings'):
                if person_name in self.face_recognizer.known_face_embeddings:
                    del self.face_recognizer.known_face_embeddings[person_name]
                    logger.info(f"已删除人脸: {person_name}")
                    return True
            return False
        except Exception as e:
            logger.error(f"删除人脸失败: {e}")
            return False
