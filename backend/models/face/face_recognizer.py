# Face recognizer implementation

# Relative import within the same package
from .face_detector import FaceDetector
import numpy as np
import logging
import os
import cv2
import json  # Example for saving/loading database
import glob  # For finding embedding files

# Placeholder for actual face recognition library imports
# Example using DeepFace (install with: pip install deepface)
# try:
#     from deepface import DeepFace
#     DEEPFACE_AVAILABLE = True
# except ImportError:
#     logging.warning("DeepFace library not found. Face recognition functionality will be limited.")
#     DeepFace = None
#     DEEPFACE_AVAILABLE = False

# ONNX Runtime for inference
try:
    import onnxruntime as ort
except ImportError:
    ort = None
    logging.warning(
        "onnxruntime not found. Face recognition functionality will be disabled.")

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# Define constants for face IDs
FACE_ID_UNKNOWN = "Unknown"
FACE_ID_UNAUTHORIZED = "Unauthorized"  # Detected but not in database
DEFAULT_REC_THRESHOLD = 0.6  # Example threshold for cosine similarity

# Import FaceDetector


class FaceRecognizer:
    """Handles loading a face recognition model and comparing faces."""

    def __init__(self, model_path: str | None, known_faces_dir: str | None,
                 face_detector: FaceDetector | None = None,
                 threshold: float = DEFAULT_REC_THRESHOLD):
        """
        Initializes the face recognizer.

        Args:
            model_path (str | None): Path to the ONNX face recognition model.
            known_faces_dir (str | None): Path to the directory containing known face embeddings (.npy files).
                                        Each file should be named 'PersonName.npy'.
            face_detector (FaceDetector | None): An instance of FaceDetector for finding faces in images during registration.
            threshold (float): Cosine similarity threshold for recognizing a face.
        """
        self.model_path = model_path
        self.known_faces_dir = known_faces_dir
        self.face_detector = face_detector
        self.threshold = threshold
        self.session = None
        self.input_name = None
        self.output_name = None
        self.input_shape = None  # Usually needed, e.g., (1, 3, 112, 112)

        # Dictionary to store known faces: {name: embedding_vector}
        self.known_face_embeddings: dict[str, np.ndarray] = {}

        # Load model and known faces if paths are provided
        if ort and self.model_path:
            self._load_model()
        else:
            logging.warning(
                f"Face Recognizer disabled: ONNX Runtime not available or model path not provided ('{self.model_path}')")

        if self.known_faces_dir:
            self._load_known_faces()
        else:
            logging.warning(
                "Known faces directory not provided. No registered faces.")

    def _load_model(self):
        """Loads the ONNX face recognition model."""
        if not os.path.exists(self.model_path):
            logging.error(
                f"Face recognition model not found at: {self.model_path}")
            return

        try:
            logging.info(
                f"Loading ONNX face recognition model from: {self.model_path}")
            # Consider providing execution providers (e.g., CUDAExecutionProvider, CPUExecutionProvider)
            providers = ort.get_available_providers()
            # Prioritize CUDA if available
            chosen_provider = 'CPUExecutionProvider'  # Default
            if 'CUDAExecutionProvider' in providers:
                chosen_provider = 'CUDAExecutionProvider'
            elif 'OpenVINOExecutionProvider' in providers:  # Example for OpenVINO
                chosen_provider = 'OpenVINOExecutionProvider'

            logging.info(f"Using ONNX Runtime provider: {chosen_provider}")
            self.session = ort.InferenceSession(
                self.model_path, providers=[chosen_provider])

            # Get model input/output details
            self.input_name = self.session.get_inputs()[0].name
            self.output_name = self.session.get_outputs()[0].name
            self.input_shape = self.session.get_inputs()[0].shape
            # Often (1, 3, 112, 112) - Batch, Channel, Height, Width
            logging.info(
                f"Model loaded. Input: '{self.input_name}' Shape: {self.input_shape}, Output: '{self.output_name}'")

        except Exception as e:
            logging.exception(
                f"Failed to load ONNX face recognition model: {e}")
            self.session = None

    def _load_known_faces(self):
        """Loads known face embeddings from the specified directory."""
        if not os.path.isdir(self.known_faces_dir):
            logging.error(
                f"Known faces directory not found or not a directory: {self.known_faces_dir}")
            return

        logging.info(
            f"Loading known face embeddings from: {self.known_faces_dir}")
        self.known_face_embeddings = {}
        # 新增多嵌入向量支持 - 存储每个人的多个embedding
        self.known_face_multi_embeddings = {}
        found_embeddings = 0
        try:
            # 方式1：直接从知名人脸目录加载.npy文件（向后兼容）
            for filepath in glob.glob(os.path.join(self.known_faces_dir, "*.npy")):
                filename = os.path.basename(filepath)
                # Use filename (without ext) as name
                person_name = os.path.splitext(filename)[0]
                try:
                    embedding = np.load(filepath)
                    # Normalize embedding for cosine similarity comparison
                    norm = np.linalg.norm(embedding)
                    if norm == 0:
                        logging.warning(
                            f"Skipping zero-norm embedding for {person_name} in {filename}")
                        continue
                    normalized_embedding = embedding / norm
                    self.known_face_embeddings[person_name] = normalized_embedding
                    # 添加到多嵌入向量字典
                    if person_name not in self.known_face_multi_embeddings:
                        self.known_face_multi_embeddings[person_name] = []
                    self.known_face_multi_embeddings[person_name].append(
                        normalized_embedding)
                    found_embeddings += 1
                    logging.debug(f"Loaded embedding for: {person_name}")
                except Exception as e:
                    logging.error(
                        f"Failed to load or normalize embedding from {filepath}: {e}")
                    continue

            # 方式2：从每个人的子目录中加载embedding.npy文件（新格式）
            for person_dir in os.listdir(self.known_faces_dir):
                person_path = os.path.join(self.known_faces_dir, person_dir)
                # 确保是目录
                if os.path.isdir(person_path):
                    # 初始化多嵌入向量列表
                    if person_dir not in self.known_face_multi_embeddings:
                        self.known_face_multi_embeddings[person_dir] = []

                    # 首先查找标准的embedding.npy文件
                    embedding_file = os.path.join(person_path, "embedding.npy")
                    if os.path.exists(embedding_file):
                        try:
                            embedding = np.load(embedding_file)
                            # Normalize embedding for cosine similarity comparison
                            norm = np.linalg.norm(embedding)
                            if norm == 0:
                                logging.warning(
                                    f"Skipping zero-norm embedding for {person_dir} in {embedding_file}")
                                continue
                            normalized_embedding = embedding / norm
                            self.known_face_embeddings[person_dir] = normalized_embedding
                            self.known_face_multi_embeddings[person_dir].append(
                                normalized_embedding)
                            found_embeddings += 1
                            logging.debug(
                                f"Loaded main embedding for: {person_dir} from subdirectory")
                        except Exception as e:
                            logging.error(
                                f"Failed to load or normalize embedding from {embedding_file}: {e}")
                            continue

                    # 搜索子目录中的其他embedding文件（支持多张照片）
                    for embedding_file in glob.glob(os.path.join(person_path, "embedding_*.npy")):
                        try:
                            embedding = np.load(embedding_file)
                            # Normalize embedding
                            norm = np.linalg.norm(embedding)
                            if norm == 0:
                                logging.warning(
                                    f"Skipping zero-norm additional embedding for {person_dir} in {embedding_file}")
                                continue
                            normalized_embedding = embedding / norm
                            # 只添加到多嵌入向量字典，不覆盖主embedding
                            self.known_face_multi_embeddings[person_dir].append(
                                normalized_embedding)
                            found_embeddings += 1
                            logging.debug(
                                f"Loaded additional embedding for: {person_dir} from {embedding_file}")
                        except Exception as e:
                            logging.error(
                                f"Failed to load or normalize additional embedding from {embedding_file}: {e}")
                            continue

            logging.info(
                f"Successfully loaded {found_embeddings} known face embeddings for {len(self.known_face_multi_embeddings)} persons.")

            # 为每个人计算平均嵌入向量
            for person_id, embeddings in self.known_face_multi_embeddings.items():
                if len(embeddings) > 1:
                    # 计算平均embedding
                    avg_embedding = np.mean(embeddings, axis=0)
                    # 归一化
                    norm = np.linalg.norm(avg_embedding)
                    if norm > 0:
                        avg_embedding = avg_embedding / norm
                        # 更新主embedding为平均值
                        self.known_face_embeddings[person_id] = avg_embedding
                        logging.debug(
                            f"Computed average embedding for {person_id} from {len(embeddings)} vectors")

            if found_embeddings == 0:
                logging.warning(
                    "No valid .npy embedding files found in the directory.")

        except Exception as e:
            logging.exception(
                f"An error occurred while scanning known faces directory: {e}")

    def get_embedding(self, face_image: np.ndarray) -> np.ndarray | None:
        """
        Extracts the face embedding from a given face image.

        Args:
            face_image (np.ndarray): The input face image.

        Returns:
            np.ndarray | None: The extracted face embedding, or None if extraction fails.
        """
        if face_image is None or face_image.size == 0:
            logging.warning("Received empty image for embedding extraction.")
            return None

        # Ensure the input face image is preprocessed correctly for the model
        # Common steps: Resize to input shape (e.g., 112x112), Convert to RGB (if needed),
        # Normalize (e.g., scale to [0,1] or [-1,1], subtract mean, divide by std),
        # Convert to NCHW format (Batch, Channel, Height, Width)

        try:
            # --- Preprocessing Steps ---
            # 1. Resize (Example: Assuming model expects 112x112)
            target_h, target_w = self.input_shape[2], self.input_shape[3]
            resized_face = cv2.resize(face_image, (target_w, target_h))

            # 2. Color conversion? Model dependent. Assume BGR->RGB if standard.
            # face_rgb = cv2.cvtColor(resized_face, cv2.COLOR_BGR2RGB)
            face_rgb = resized_face  # Assuming input is already RGB or model's training data!
            # Verify based on your model's training data!

            # 3. Normalize (Example: Scale to [0, 1] then maybe standardize)
            # Check model documentation for correct normalization!
            # Example 1: Simple scale to [-1, 1]
            # normalized_face = (face_rgb.astype(np.float32) / 255.0) * 2.0 - 1.0
            # Example 2: InsightFace standard normalization
            normalized_face = (face_rgb.astype(np.float32) - 127.5) / 128.0

            # 4. Transpose to NCHW format (1, C, H, W)
            input_blob = np.expand_dims(np.transpose(
                normalized_face, (2, 0, 1)), axis=0).astype(np.float32)

            # --- Inference ---
            result = self.session.run(
                [self.output_name], {self.input_name: input_blob})
            # Result is often shape (1, embedding_dim)
            embedding = result[0][0]

            # Normalize the output embedding for consistent comparison
            norm = np.linalg.norm(embedding)
            if norm == 0:
                return None
            normalized_embedding = embedding / norm
            return normalized_embedding

        except Exception as e:
            logging.exception(f"Error during face embedding extraction: {e}")
            return None

    def recognize(self, face_image: np.ndarray) -> dict:
        """
        识别人脸图像，返回匹配结果

        Args:
            face_image: 人脸图像数组

        Returns:
            dict: {
                'face_id': str,  # 匹配的人脸ID或'Unknown'/'Unauthorized'
                'confidence': float,  # 置信度（0-1）
                'similarity': float  # 相似度（0-1）
            }
        """
        if not self.is_ready():
            return {'face_id': 'Unknown', 'confidence': 0.0, 'similarity': 0.0}

        try:
            # 提取嵌入向量
            embedding = self.get_embedding(face_image)
            if embedding is None:
                return {'face_id': 'Unknown', 'confidence': 0.0, 'similarity': 0.0}

            # 比较并获取匹配结果
            face_id, similarity = self.compare_face(embedding)

            # 计算置信度（基于相似度和阈值）
            # 相似度范围是-1到1，但通常归一化到0-1范围
            # 将相似度从[-1, 1]映射到[0, 1]
            normalized_similarity = (similarity + 1.0) / 2.0

            # 如果超过阈值，计算置信度；否则为0
            if similarity >= self.threshold:
                # 置信度基于超过阈值的程度
                threshold_normalized = (self.threshold + 1.0) / 2.0
                confidence = min(
                    1.0, (normalized_similarity - threshold_normalized) / (1.0 - threshold_normalized))
            else:
                confidence = 0.0

            return {
                'face_id': face_id,
                'confidence': float(confidence),
                'similarity': float(normalized_similarity)  # 返回归一化后的相似度
            }
        except Exception as e:
            logging.exception(f"人脸识别失败: {e}")
            return {'face_id': 'Unknown', 'confidence': 0.0, 'similarity': 0.0}

    def compare_face(self, face_embedding: np.ndarray) -> tuple[str, float]:
        """
        Compares a given face embedding to the known faces database.

        Args:
            face_embedding (np.ndarray): The face embedding to compare.

        Returns:
            tuple: (face_id, similarity)
                   face_id (str): The ID of the matched face, FACE_ID_UNAUTHORIZED, or FACE_ID_UNKNOWN.
                   similarity (float): The similarity score between 0 and 1.
        """
        if not self.known_face_embeddings:
            # logging.debug("No known faces loaded for comparison.")
            return FACE_ID_UNAUTHORIZED, 0.0  # Treat as unauthorized if no known faces?

        if face_embedding is None:
            return FACE_ID_UNKNOWN, 0.0

        best_match_name = FACE_ID_UNAUTHORIZED
        highest_similarity = -1  # Cosine similarity is between -1 and 1

        # Ensure the input embedding is normalized (get_embedding should handle this)
        # norm = np.linalg.norm(face_embedding)
        # if norm == 0: return FACE_ID_UNKNOWN, 0.0
        # normalized_embedding = face_embedding / norm
        normalized_embedding = face_embedding  # Assume already normalized

        # 使用多个嵌入向量进行比较，并选择最高相似度
        for name, embeddings_list in self.known_face_multi_embeddings.items():
            # 与每个embedding计算相似度，找出最高值
            person_highest_similarity = -1

            for known_embedding in embeddings_list:
                # 计算余弦相似度
                similarity = np.dot(normalized_embedding, known_embedding)
                if similarity > person_highest_similarity:
                    person_highest_similarity = similarity

            # 记录该人的最高相似度
            if person_highest_similarity > highest_similarity:
                highest_similarity = person_highest_similarity
                # 检查是否超过阈值
                if person_highest_similarity >= self.threshold:
                    best_match_name = name

        # 如果没有一个人的相似度超过阈值，维持Unauthorized状态
        if best_match_name == FACE_ID_UNAUTHORIZED and highest_similarity < self.threshold:
            logging.debug(
                f"Face matched as Unauthorized. Highest similarity: {highest_similarity:.4f} (Threshold: {self.threshold})")
        elif best_match_name != FACE_ID_UNAUTHORIZED:
            logging.debug(
                f"Face matched as {best_match_name}. Similarity: {highest_similarity:.4f} (Threshold: {self.threshold})")

        # 确保返回的相似度在合理范围内（如果没找到匹配，返回0.0）
        if highest_similarity < 0:
            highest_similarity = 0.0

        return best_match_name, float(highest_similarity)

    def is_ready(self) -> bool:
        """Checks if the recognition model is loaded and ready for inference."""
        # Basic check: model session loaded?
        # Might add checks for input/output names, known_faces_dir existence etc. if needed
        return self.session is not None

    # --- Methods for Face Management ---

    def add_new_known_face(self, person_id: str, image_paths: list[str], metadata_path: str, metadata_entry: dict | None) -> bool:
        """
        Adds a new known face by processing images, extracting embeddings, and updating metadata.

        Args:
            person_id: Unique identifier for the person.
            image_paths: List of paths to images of the person's face.
            metadata_path: Path to the JSON file containing face metadata.
            metadata_entry: Optional dictionary containing additional metadata for the person
                           (e.g., {'role': 'employee', 'authorized_zones': ['zone1', 'zone2']})

        Returns:
            bool: True if successfully added, False otherwise.
        """
        if not self.is_ready() or not self.face_detector:
            logging.error(
                "Face recognizer or detector not ready for adding new face.")
            return False

        if not image_paths:
            logging.error("No image paths provided for new face registration.")
            return False

        # First ensure metadata file exists
        metadata_dict = {}
        if metadata_path and os.path.exists(metadata_path):
            try:
                with open(metadata_path, 'r') as f:
                    metadata_dict = json.load(f)
                    if not isinstance(metadata_dict, dict):
                        logging.error(
                            f"Metadata file exists but is not a dictionary: {metadata_path}")
                        metadata_dict = {}
            except json.JSONDecodeError:
                logging.error(
                    f"Error parsing metadata JSON file: {metadata_path}")
                metadata_dict = {}
            except Exception as e:
                logging.error(
                    f"Error reading metadata file {metadata_path}: {e}")
                metadata_dict = {}

        # Create directories for new face
        person_dir = os.path.join(self.known_faces_dir, person_id)
        os.makedirs(person_dir, exist_ok=True)

        # Process images and extract face embeddings
        successful_embeddings = []
        for i, img_path in enumerate(image_paths):
            try:
                img = cv2.imread(img_path)
                if img is None:
                    logging.warning(f"Could not read image: {img_path}")
                    continue

                # Detect faces in the image
                detections = self.face_detector.detect(img)
                if not detections or len(detections) == 0:
                    logging.warning(f"No faces detected in image: {img_path}")
                    continue

                # If multiple faces, use the largest one
                if len(detections) > 1:
                    logging.warning(
                        f"Multiple faces ({len(detections)}) detected in {img_path}. Using largest face.")
                    # Sort by area of bounding box (descending)
                    areas = [(detections.xyxy[i][2] - detections.xyxy[i][0]) *
                             (detections.xyxy[i][3] - detections.xyxy[i][1])
                             for i in range(len(detections))]
                    largest_idx = np.argmax(areas)
                else:
                    largest_idx = 0

                # Extract face from image
                x1, y1, x2, y2 = map(int, detections.xyxy[largest_idx])
                face_img = img[y1:y2, x1:x2]

                # Extract embedding
                embedding = self.get_embedding(face_img)
                if embedding is None:
                    logging.warning(
                        f"Failed to extract embedding from face in {img_path}")
                    continue

                # Save embedding and face image
                embedding_file = os.path.join(person_dir, f"embedding_{i}.npy")
                np.save(embedding_file, embedding)

                # Save face image for reference
                face_img_file = os.path.join(person_dir, f"face_{i}.jpg")
                cv2.imwrite(face_img_file, face_img)

                successful_embeddings.append(embedding)
                logging.info(
                    f"Successfully processed face {i+1}/{len(image_paths)} for {person_id}")

            except Exception as e:
                logging.error(f"Error processing image {img_path}: {e}")

        # If we didn't get any successful embeddings, fail
        if not successful_embeddings:
            logging.error(
                f"Failed to extract any valid embeddings for {person_id}")
            return False

        # Create averaged embedding as the main one if multiple were successful
        if len(successful_embeddings) > 1:
            avg_embedding = np.mean(successful_embeddings, axis=0)
            # Normalize
            norm = np.linalg.norm(avg_embedding)
            if norm > 0:
                avg_embedding = avg_embedding / norm
            main_embedding_file = os.path.join(person_dir, "embedding.npy")
            np.save(main_embedding_file, avg_embedding)
        else:
            # Just copy the single embedding as main
            main_embedding_file = os.path.join(person_dir, "embedding.npy")
            np.save(main_embedding_file, successful_embeddings[0])

        # Update known faces in memory
        self._load_known_faces()

        # Update metadata
        if metadata_path:
            # Prepare metadata entry
            entry = metadata_entry if metadata_entry else {}

            # Ensure required fields
            if 'registration_time' not in entry:
                from datetime import datetime
                entry['registration_time'] = datetime.now().strftime(
                    "%Y-%m-%d %H:%M:%S")

            # Ensure authorized_zones is a list
            if 'authorized_zones' in entry and not isinstance(entry['authorized_zones'], list):
                entry['authorized_zones'] = [str(entry['authorized_zones'])]
            elif 'authorized_zones' not in entry:
                entry['authorized_zones'] = []

            # If no role is specified, use a default
            if 'role' not in entry:
                entry['role'] = "default"

            # Add name field if not present
            if 'name' not in entry:
                entry['name'] = person_id

            # Update the metadata dictionary
            metadata_dict[person_id] = entry

            # Save updated metadata
            try:
                with open(metadata_path, 'w') as f:
                    json.dump(metadata_dict, f, indent=2)
                logging.info(
                    f"Updated metadata for {person_id} in {metadata_path}")
            except Exception as e:
                logging.error(f"Error saving metadata to {metadata_path}: {e}")
                # Continue despite metadata save failure - embedding was saved

        return True

    def remove_known_face(self, person_id: str, metadata_path: str) -> bool:
        """ Removes embedding file and metadata entry for a person. """
        logging.info(f"Attempting to remove face data for ID: {person_id}")
        if not person_id:
            logging.error("Cannot remove face: person_id is empty.")
            return False

        npy_removed = False
        metadata_updated = False

        # 1. Delete .npy file
        if not self.known_faces_dir:
            logging.error(
                "Cannot remove .npy file: known_faces_dir is not set.")
            return False  # Cannot proceed without directory

        npy_path = os.path.join(self.known_faces_dir, f"{person_id}.npy")
        try:
            if os.path.exists(npy_path):
                os.remove(npy_path)
                logging.info(f"Removed embedding file: {npy_path}")
                npy_removed = True
            else:
                logging.warning(
                    f"Embedding file not found, skipping removal: {npy_path}")
                npy_removed = True  # Treat as success if file doesn't exist
        except OSError as e:
            logging.error(f"Error removing embedding file {npy_path}: {e}")
            # Decide if we should still try to remove metadata? For now, let's stop.
            return False

        # 2. Update metadata JSON file (remove entry)
        if not metadata_path:
            logging.error("Cannot update metadata: metadata_path is not set.")
            return False  # Cannot proceed without path

        current_metadata = {}
        try:
            if os.path.exists(metadata_path):
                with open(metadata_path, 'r') as f:
                    current_metadata = json.load(f)
            else:
                logging.warning(
                    f"Metadata file not found ({metadata_path}), cannot remove entry.")
                # If npy was removed, maybe still count as success?
                metadata_updated = True  # File didn't exist, so entry effectively removed

            if person_id in current_metadata:
                del current_metadata[person_id]
                # Save the modified metadata back
                with open(metadata_path, 'w') as f:
                    json.dump(current_metadata, f, indent=2)
                logging.info(
                    f"Removed entry for '{person_id}' from metadata file: {metadata_path}")
                metadata_updated = True
            else:
                logging.info(
                    f"Entry for '{person_id}' not found in metadata file, no update needed.")
                metadata_updated = True  # Entry wasn't there, counts as success

        except (IOError, json.JSONDecodeError) as e:
            logging.error(
                f"Error reading or writing metadata file {metadata_path}: {e}")
            return False  # Failed to update metadata
        except Exception as e:
            logging.exception(
                f"Unexpected error updating metadata for {person_id}: {e}")
            return False

        # 3. Reload internal known faces if changes were likely made
        if npy_removed or metadata_updated:  # Reload if either file changed
            logging.debug(f"Reloading known faces after removing {person_id}.")
            self._load_known_faces()

        # 4. Return True if both steps succeeded (or weren't needed)
        return npy_removed and metadata_updated

    def get_face_id(self, face_embedding, threshold=None):
        """根据人脸特征向量获取匹配的ID"""
        if threshold is None:
            threshold = self.config["recognizer"]["threshold"]

        best_match = None
        best_similarity = -1

        for face_id, stored_embedding in self.known_face_embeddings.items():
            similarity = self._calculate_similarity(
                face_embedding, stored_embedding)
            if similarity > threshold and similarity > best_similarity:
                best_similarity = similarity
                best_match = face_id

        return best_match, best_similarity if best_match else None, 0.0

    def _calculate_similarity(self, embedding1, embedding2):
        """计算两个嵌入向量的余弦相似度"""
        return np.dot(embedding1, embedding2)

    def add_face_photo(self, person_id: str, face_img: np.ndarray) -> tuple[bool, np.ndarray | None]:
        """
        为已有的人脸ID添加新的照片和嵌入向量

        Args:
            person_id: 人脸ID
            face_img: 人脸图像数组

        Returns:
            tuple: (成功标志, 新的嵌入向量)
        """
        if not person_id or face_img is None or face_img.size == 0:
            logging.error("添加人脸照片失败：无效的人脸ID或图像")
            return False, None

        if not self.is_ready():
            logging.error("人脸识别模型未准备好，无法提取特征")
            return False, None

        try:
            # 提取新照片的嵌入向量
            new_embedding = self.get_embedding(face_img)
            if new_embedding is None:
                logging.error(f"为ID:{person_id}提取嵌入向量失败")
                return False, None

            # 确保目录存在
            person_dir = os.path.join(self.known_faces_dir, person_id)
            os.makedirs(person_dir, exist_ok=True)

            # 查找现有的嵌入向量文件数量
            existing_files = glob.glob(
                os.path.join(person_dir, "embedding_*.npy"))
            next_index = len(existing_files) + 1

            # 保存新的嵌入向量文件
            embedding_file = os.path.join(
                person_dir, f"embedding_{next_index}.npy")
            np.save(embedding_file, new_embedding)
            logging.info(f"为ID:{person_id}保存了新的嵌入向量: {embedding_file}")

            # 重新计算并保存平均嵌入向量
            if person_id in self.known_face_multi_embeddings:
                # 添加新嵌入向量到内存中的列表
                self.known_face_multi_embeddings[person_id].append(
                    new_embedding)

                # 计算所有嵌入向量的平均值
                embeddings = self.known_face_multi_embeddings[person_id]
                avg_embedding = np.mean(embeddings, axis=0)
                # 归一化
                norm = np.linalg.norm(avg_embedding)
                if norm > 0:
                    avg_embedding = avg_embedding / norm
                    # 保存平均嵌入向量
                    main_embedding_file = os.path.join(
                        person_dir, "embedding.npy")
                    np.save(main_embedding_file, avg_embedding)
                    # 更新内存中的主嵌入向量
                    self.known_face_embeddings[person_id] = avg_embedding
                    logging.info(f"为ID:{person_id}更新了平均嵌入向量")

            # 否则这是第一个嵌入向量，复制为主嵌入向量
            else:
                main_embedding_file = os.path.join(person_dir, "embedding.npy")
                np.save(main_embedding_file, new_embedding)
                self.known_face_embeddings[person_id] = new_embedding
                self.known_face_multi_embeddings[person_id] = [new_embedding]
                logging.info(f"为ID:{person_id}创建了第一个嵌入向量")

            return True, new_embedding

        except Exception as e:
            logging.exception(f"添加新的人脸照片时出错: {e}")
            return False, None


# Example Usage
if __name__ == '__main__':
    import shutil

    # --- Setup Test Environment ---
    TEST_DB_DIR = "./temp_face_db"
    TEST_DB_PATH = os.path.join(TEST_DB_DIR, "test_db.json")
    TEST_IMG_DIR = os.path.join(TEST_DB_DIR, "images")
    os.makedirs(TEST_IMG_DIR, exist_ok=True)

    # Create dummy face images
    face1_path = os.path.join(TEST_IMG_DIR, "person1.png")
    face2_path = os.path.join(TEST_IMG_DIR, "person2.png")
    img1 = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    img2 = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
    cv2.putText(img1, "P1", (10, 70), cv2.FONT_HERSHEY_SIMPLEX,
                1, (255, 255, 255), 2)
    cv2.putText(img2, "P2", (10, 70),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    cv2.imwrite(face1_path, img1)
    cv2.imwrite(face2_path, img2)
    print(f"Created dummy face images in: {TEST_IMG_DIR}")

    recognizer = None
    try:
        print("\n--- Initializing Face Recognizer ---")
        # Initialize with test path
        recognizer = FaceRecognizer(
            model_path=TEST_DB_PATH, known_faces_dir=TEST_IMG_DIR)

        print("\n--- Adding Faces to Database ---")
        # Add faces (will use dummy embeddings)
        success1 = recognizer.add_face_to_database("Person_1", img1)
        success2 = recognizer.add_face_to_database("Person_2", img2)
        print(f"Add Person_1 success: {success1}")
        print(f"Add Person_2 success: {success2}")
        print(
            f"Current database keys: {list(recognizer.face_database.keys())}")

        # Simulate recognizing one of the faces
        print("\n--- Recognizing a Known Face (Simulated) ---")
        # Get a dummy embedding (pretend it's from img1)
        simulated_embedding = recognizer.get_embedding(img1)
        if simulated_embedding is not None:
            # Force recognition by copying known embedding with slight noise
            if "Person_1" in recognizer.known_face_embeddings and recognizer.known_face_embeddings["Person_1"]:
                known_emb_p1 = recognizer.known_face_embeddings["Person_1"]
                noisy_embedding = known_emb_p1 + \
                    np.random.normal(0, 0.05, known_emb_p1.shape)
                # In real scenario, pass the extracted embedding:
                # face_id, distance = recognizer.compare_face(extracted_embedding)
                # --- Using placeholder logic ---
                face_id, distance = recognizer.compare_face(noisy_embedding)
                print(
                    f"Recognition Result: ID='{face_id}', Distance={distance}")
            else:
                print("Cannot simulate recognition: Person_1 embedding not found in DB.")
        else:
            print("Failed to extract simulated embedding.")

        # Simulate recognizing an unknown face
        print("\n--- Recognizing an Unknown Face (Simulated) ---")
        unknown_img = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        unknown_embedding = recognizer.get_embedding(unknown_img)
        if unknown_embedding is not None:
            face_id, distance = recognizer.compare_face(unknown_embedding)
            print(f"Recognition Result: ID='{face_id}', Distance={distance}")

        # Test removal
        print("\n--- Removing a Face ---")
        remove_success = recognizer.remove_face_from_database("Person_2")
        print(f"Remove Person_2 success: {remove_success}")
        print(
            f"Current database keys after removal: {list(recognizer.face_database.keys())}")

    # except ImportError as e:
    #      print(f"ImportError: {e}. Face recognition library needed.")
    except Exception as e:
        import traceback
        print(f"An unexpected error occurred: {e}")
        traceback.print_exc()
    finally:
        print("\n--- Face Recognizer Example Finished ---")
        # Clean up test directory
        if os.path.exists(TEST_DB_DIR):
            try:
                shutil.rmtree(TEST_DB_DIR)
                print(f"Cleaned up test directory: {TEST_DB_DIR}")
            except Exception as e:
                print(f"Error cleaning up test directory: {e}")
