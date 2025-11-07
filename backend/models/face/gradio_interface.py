import os
import sys
import logging
import json
import numpy as np
import cv2
import time
import gradio as gr
import matplotlib.pyplot as plt
from pathlib import Path
import base64
from PIL import Image
import io
import uuid
from datetime import datetime
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
import matplotlib.colors as mcolors
from matplotlib.font_manager import FontProperties
from mpl_toolkits.mplot3d import Axes3D
from matplotlib.colors import Normalize
import seaborn as sns

# 设置日志
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# 添加项目根目录到路径
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.abspath(os.path.join(current_dir, '../..'))
sys.path.insert(0, root_dir)

# 解决matplotlib中文显示问题
try:
    # 尝试加载微软雅黑字体，适用于Windows
    font_path = 'C:/Windows/Fonts/msyh.ttc'
    if os.path.exists(font_path):
        font_prop = FontProperties(fname=font_path)
        plt.rcParams['font.family'] = font_prop.get_name()
    else:
        # 使用matplotlib自带的简单中文字体
        plt.rcParams['font.sans-serif'] = ['SimHei',
                                           'DejaVu Sans', 'Arial Unicode MS', 'sans-serif']
    plt.rcParams['axes.unicode_minus'] = False  # 解决负号显示问题
except Exception as e:
    logging.warning(f"配置matplotlib字体时出错: {e}")

# 导入Face模块
try:
    from models.face.face_detector import FaceDetector
    from models.face.face_recognizer import FaceRecognizer
    from models.face.setup_face_module import ensure_directories, verify_setup
except ImportError as e:
    logging.error(f"导入Face模块出错: {e}")
    sys.exit(1)

# 定义路径
DATA_DIR = os.path.join(root_dir, "data")
CHECKPOINTS_DIR = os.path.join(DATA_DIR, "checkpoints")
KNOWN_FACES_DIR = os.path.join(DATA_DIR, "known_faces")
FACE_IMAGES_DIR = os.path.join(DATA_DIR, "face_images")
METADATA_PATH = os.path.join(DATA_DIR, "known_faces_metadata.json")
CONFIG_PATH = os.path.join(
    root_dir, "configs", "model_configs", "face_config.yaml")
MODEL_PATH = os.path.join(CHECKPOINTS_DIR, "buffalo_l.onnx")

# 确保必要的目录存在
ensure_directories()

# 全局变量
detector = None
recognizer = None


def init_face_modules():
    """初始化人脸检测和识别模块"""
    global detector, recognizer

    if detector is not None and recognizer is not None:
        return True

    try:
        # 初始化人脸检测器
        detector = FaceDetector(min_detection_confidence=0.3)

        # 尝试初始化人脸识别器
        try:
            recognizer = FaceRecognizer(
                model_path=MODEL_PATH, known_faces_dir=KNOWN_FACES_DIR)

            if not recognizer.is_ready():
                logging.error("人脸识别模型未正确加载")
                # 继续执行，允许Gradio界面加载，但会禁用需要模型的功能
        except Exception as e:
            logging.error(f"初始化FaceRecognizer时出错: {e}")
            logging.warning("将尝试继续运行，但人脸识别功能可能不可用")
            # 创建一个不完整的recognizer，这样Gradio界面仍然可以加载
            recognizer = None

        logging.info(
            "人脸检测和识别模块初始化" + ("成功" if recognizer and recognizer.is_ready() else "部分成功（仅检测可用）"))
        return True
    except Exception as e:
        logging.error(f"初始化模块时出错: {e}")
        return False


def load_metadata():
    """加载人脸元数据"""
    if not os.path.exists(METADATA_PATH):
        logging.warning(f"元数据文件不存在: {METADATA_PATH}")
        return {}

    try:
        with open(METADATA_PATH, 'r', encoding='utf-8') as f:
            metadata = json.load(f)
        return metadata
    except Exception as e:
        logging.error(f"加载元数据文件出错: {e}")
        return {}


def save_metadata(metadata):
    """保存人脸元数据"""
    try:
        with open(METADATA_PATH, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        logging.error(f"保存元数据文件出错: {e}")
        return False


def list_known_faces():
    """获取所有已知人脸信息"""
    metadata = load_metadata()
    faces = []

    for person_id, data in metadata.items():
        name = data.get('name', person_id)
        role = data.get('role', '未指定')
        zones = ', '.join(data.get('authorized_zones', [])) or '无'
        reg_time = data.get('registration_time', '未知')

        # 查找人脸图像(使用第一张图作为预览)
        face_image = None
        all_images = []
        image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
        if os.path.exists(image_dir):
            image_files = [f for f in os.listdir(
                image_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

            # 按文件名排序，确保最新的图片在后面
            image_files.sort()

            if image_files:
                # 使用第一张图作为主预览图
                face_image = os.path.join(image_dir, image_files[0])

                # 保存所有图像路径
                all_images = [os.path.join(image_dir, f) for f in image_files]

        faces.append({
            'id': person_id,
            'name': name,
            'role': role,
            'zones': zones,
            'registration_time': reg_time,
            'image': face_image,
            'all_images': all_images,
            'images_count': len(all_images)
        })

    return faces


def get_face_embedding(person_id):
    """获取人脸嵌入向量"""
    # 检查新目录结构
    embedding_file = os.path.join(KNOWN_FACES_DIR, person_id, "embedding.npy")
    if os.path.exists(embedding_file):
        try:
            embedding = np.load(embedding_file)
            return embedding
        except Exception as e:
            logging.error(f"加载嵌入向量时出错: {e}")
            return None

    # 向后兼容检查旧目录结构
    old_embedding_file = os.path.join(KNOWN_FACES_DIR, f"{person_id}.npy")
    if os.path.exists(old_embedding_file):
        try:
            embedding = np.load(old_embedding_file)
            return embedding
        except Exception as e:
            logging.error(f"加载旧格式嵌入向量时出错: {e}")
            return None

    return None


def detect_faces(image):
    """检测图像中的人脸"""
    if detector is None:
        if not init_face_modules():
            return image, "人脸检测模块初始化失败"

    try:
        # 如果输入是PIL图像，转换为numpy数组
        if isinstance(image, Image.Image):
            image = np.array(image)

        # 检测人脸
        face_results = detector.detect(image)

        # 处理检测结果
        has_faces = False
        if hasattr(face_results, 'xyxy') and len(face_results.xyxy) > 0:
            has_faces = True
            boxes = face_results.xyxy
        elif face_results is not None and len(face_results) > 0:
            has_faces = True
            boxes = face_results

        # 在图像上标记人脸
        result_image = image.copy()
        faces_count = 0

        if has_faces:
            for box in boxes:
                x1, y1, x2, y2 = map(int, box[:4])
                confidence = box[4] if len(box) > 4 else 1.0

                # 绘制边界框
                cv2.rectangle(result_image, (x1, y1), (x2, y2), (0, 255, 0), 2)

                # 显示置信度
                label = f"Face: {confidence:.2f}"
                cv2.putText(result_image, label, (x1, y1-10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

                faces_count += 1

        message = f"检测到 {faces_count} 个人脸" if faces_count > 0 else "未检测到人脸"
        return result_image, message

    except Exception as e:
        logging.error(f"检测人脸时出错: {e}")
        return image, f"检测出错: {str(e)}"


def recognize_face(image):
    """识别图像中的人脸"""
    if detector is None:
        if not init_face_modules():
            return image, "人脸检测模块初始化失败"

    if recognizer is None or not hasattr(recognizer, 'is_ready') or not recognizer.is_ready():
        # 如果人脸识别器不可用，则仅进行检测
        result_img, msg = detect_faces(image)
        return result_img, "人脸识别模型未加载，仅显示检测结果。" + msg

    try:
        # 如果输入是PIL图像，转换为numpy数组
        if isinstance(image, Image.Image):
            image = np.array(image)

        # 复制图像用于显示
        result_image = image.copy()

        # 检测人脸
        face_results = detector.detect(image)

        if hasattr(face_results, 'xyxy') and len(face_results.xyxy) > 0:
            boxes = face_results.xyxy
        elif face_results is not None and len(face_results) > 0:
            boxes = face_results
        else:
            return result_image, "未检测到人脸"

        # 处理每个检测到的人脸
        recognition_results = []

        for box in boxes:
            x1, y1, x2, y2 = map(int, box[:4])
            confidence_detection = box[4] if len(box) > 4 else 1.0

            # 裁剪人脸区域
            face_img = image[y1:y2, x1:x2]

            # 提取embedding
            embedding = recognizer.get_embedding(face_img)

            if embedding is not None:
                # 识别人脸
                person_id, similarity = recognizer.compare_face(embedding)

                # 添加到结果列表
                recognition_results.append({
                    'bbox': (x1, y1, x2, y2),
                    'person_id': person_id,
                    'confidence': similarity
                })

        if not recognition_results:
            return result_image, "未识别到有效人脸"

        # 加载元数据
        metadata = load_metadata()

        # 在图像上标记已识别的人脸
        for face in recognition_results:
            x1, y1, x2, y2 = face['bbox']
            person_id = face['person_id']
            confidence = face['confidence']

            # 获取人物信息
            if person_id and person_id in metadata:
                name = metadata[person_id].get('name', person_id)
                role = metadata[person_id].get('role', '未知')
            else:
                name = '未知人物'
                role = '未知'

            # 绘制边界框
            color = (0, 255, 0) if person_id else (0, 0, 255)
            cv2.rectangle(result_image, (x1, y1), (x2, y2), color, 2)

            # 显示信息
            if person_id:
                label = f"{name} ({role}): {confidence:.2f}"
            else:
                label = "未知人物"

            cv2.putText(result_image, label, (x1, y1-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

        message = f"识别完成，共处理 {len(recognition_results)} 个人脸"
        return result_image, message

    except Exception as e:
        logging.error(f"识别人脸时出错: {e}")
        return image, f"识别出错: {str(e)}"


def plot_embedding(embedding):
    """可视化嵌入向量"""
    if embedding is None:
        return None

    try:
        # 设置图形大小
        plt.figure(figsize=(10, 6))

        # 创建向量的2D可视化
        x = np.arange(len(embedding))
        plt.bar(x, embedding)

        # 设置标题和标签
        plt.title("人脸特征向量可视化")
        plt.xlabel("维度")
        plt.ylabel("值")

        # 限制轴范围以便于查看
        plt.ylim(-0.5, 0.5)

        # 保存到内存缓冲区
        buf = io.BytesIO()
        plt.savefig(buf, format='png')
        plt.close()
        buf.seek(0)

        # 返回PIL图像
        return Image.open(buf)
    except Exception as e:
        logging.error(f"绘制嵌入向量时出错: {e}")
        return None


def plot_embedding_comparison(embedding, person_id=None):
    """对比可视化多个嵌入向量，增强多维显示"""
    if embedding is None:
        return None

    try:
        # 加载所有已知人脸嵌入向量
        all_embeddings = []
        all_labels = []
        all_names = []
        all_ids = []

        # 加载元数据获取姓名
        metadata = load_metadata()

        # 加载当前人脸的嵌入向量
        if person_id:
            all_embeddings.append(embedding)
            all_labels.append(0)  # 给当前人脸标记为0
            name = metadata.get(person_id, {}).get('name', person_id)
            # 使用ASCII字符代替可能的中文名，避免字体问题
            safe_name = f"当前人脸 ({person_id[:8]})"
            all_names.append(safe_name)
            all_ids.append(person_id)

        # 加载数据库中的其他人脸嵌入向量
        for i, (face_id, face_embedding) in enumerate(recognizer.known_face_embeddings.items(), start=1):
            # 跳过当前人脸（如果在数据库中）
            if person_id and face_id == person_id:
                continue
            all_embeddings.append(face_embedding)
            all_labels.append(i)
            # 使用ASCII字符代替可能的中文名，避免字体问题
            safe_name = f"人脸 {i} ({face_id[:8]})"
            all_names.append(safe_name)
            all_ids.append(face_id)

        # 如果嵌入向量数量太少，无法进行有意义的比较
        if len(all_embeddings) <= 1:
            return plot_embedding(embedding)

        # 创建多面板展示不同的降维结果
        fig = plt.figure(figsize=(20, 15))

        # 转换为numpy数组
        embeddings_array = np.array(all_embeddings)

        # 设置颜色映射
        colors = [plt.cm.tab10(i % 10) for i in range(len(all_labels))]

        # 1. PCA降维到2D - 左上角
        ax1 = fig.add_subplot(2, 2, 1)
        if len(all_embeddings) >= 2:  # PCA需要至少2个样本
            pca = PCA(n_components=min(3, len(all_embeddings)))
            pca_result = pca.fit_transform(embeddings_array)

            # 绘制PCA结果
            for i, (x, y) in enumerate(pca_result[:, :2]):
                ax1.scatter(x, y, color=colors[i], s=100, label=all_names[i])
                ax1.text(x, y, all_names[i], fontsize=9)

            ax1.set_title("PCA 2D可视化")
            ax1.set_xlabel(
                f"主成分1 (方差解释率: {pca.explained_variance_ratio_[0]:.2f})")
            ax1.set_ylabel(
                f"主成分2 (方差解释率: {pca.explained_variance_ratio_[1]:.2f})")
            ax1.grid(True, linestyle='--', alpha=0.7)

        # 2. PCA降维到3D - 右上角
        if len(all_embeddings) >= 3:  # 需要至少3个样本
            ax2 = fig.add_subplot(2, 2, 2, projection='3d')

            # 如果PCA已经计算了3个主成分，直接使用
            if pca_result.shape[1] >= 3:
                for i, (x, y, z) in enumerate(pca_result):
                    ax2.scatter(x, y, z, color=colors[i], s=100)
                    ax2.text(x, y, z, all_names[i], fontsize=9)

                ax2.set_title("PCA 3D可视化")
                ax2.set_xlabel(
                    f"主成分1 ({pca.explained_variance_ratio_[0]:.2f})")
                ax2.set_ylabel(
                    f"主成分2 ({pca.explained_variance_ratio_[1]:.2f})")
                ax2.set_zlabel(
                    f"主成分3 ({pca.explained_variance_ratio_[2]:.2f})")
            else:
                ax2.text(0.5, 0.5, 0.5, "需要更多样本进行3D可视化",
                         horizontalalignment='center', verticalalignment='center')

        # 3. t-SNE降维 - 左下角
        ax3 = fig.add_subplot(2, 2, 3)
        if len(all_embeddings) >= 2:  # t-SNE也需要至少2个样本
            try:
                tsne = TSNE(n_components=2, random_state=42,
                            perplexity=min(30, len(all_embeddings)-1))
                tsne_result = tsne.fit_transform(embeddings_array)

                # 绘制t-SNE结果
                for i, (x, y) in enumerate(tsne_result):
                    ax3.scatter(x, y, color=colors[i], s=100)
                    ax3.text(x, y, all_names[i], fontsize=9)

                ax3.set_title("t-SNE 2D降维可视化")
                ax3.set_xlabel("t-SNE维度1")
                ax3.set_ylabel("t-SNE维度2")
                ax3.grid(True, linestyle='--', alpha=0.7)
            except Exception as e:
                logging.error(f"t-SNE降维失败: {e}")
                ax3.text(0.5, 0.5, f"t-SNE降维失败: {str(e)}",
                         horizontalalignment='center', verticalalignment='center')

        # 4. 相似度热力图 - 右下角
        ax4 = fig.add_subplot(2, 2, 4)
        try:
            # 计算人脸之间的相似度矩阵
            similarity_matrix = np.zeros(
                (len(all_embeddings), len(all_embeddings)))
            for i in range(len(all_embeddings)):
                for j in range(len(all_embeddings)):
                    similarity_matrix[i, j] = np.dot(
                        all_embeddings[i], all_embeddings[j])

            # 使用seaborn绘制热力图
            sns.heatmap(similarity_matrix, ax=ax4, cmap="coolwarm",
                        xticklabels=[name[:10] for name in all_names],
                        yticklabels=[name[:10] for name in all_names],
                        annot=True, fmt=".2f", linewidths=.5)

            ax4.set_title("人脸相似度矩阵")
        except Exception as e:
            logging.error(f"绘制相似度热力图失败: {e}")
            ax4.text(0.5, 0.5, f"热力图生成失败: {str(e)}",
                     horizontalalignment='center', verticalalignment='center')

        plt.tight_layout()
        # 保存到内存缓冲区
        buf = io.BytesIO()
        plt.savefig(buf, format='png', dpi=100)
        plt.close(fig)
        buf.seek(0)

        # 返回PIL图像
        return Image.open(buf)
    except Exception as e:
        logging.error(f"绘制嵌入向量对比图时出错: {e}")
        return plot_embedding(embedding)  # 如果对比失败，退回到原始可视化


def ui_list_faces():
    """获取人脸列表并格式化为HTML"""
    faces = list_known_faces()

    if not faces:
        return "没有已注册的人脸", None

    html = "<h3>已注册的人脸</h3>"
    # Add horizontal scroll for small screens
    html += "<div style='overflow-x: auto;'>"
    html += "<table style='width:100%; border-collapse: collapse; table-layout: fixed;'>"
    html += "<thead>"
    html += "<tr style='background-color: #f2f2f2;'>"
    html += "<th style='width: 60px; text-align: center;'>图像</th>"
    html += "<th style='width: 80px; text-align: left;'>ID</th>"
    html += "<th style='width: 100px; text-align: left;'>姓名</th>"
    html += "<th style='width: 100px; text-align: left;'>角色</th>"
    html += "<th style='width: 120px; text-align: left;'>授权区域</th>"
    html += "<th style='width: 120px; text-align: left;'>注册时间</th>"
    html += "</tr>"
    html += "</thead>"
    html += "<tbody>"

    for face in faces:
        # 添加图像预览列
        html += f"<tr style='border-bottom: 1px solid #ddd;'>"

        # 图像预览
        image_html = ""
        if face.get('image') and os.path.exists(face['image']):
            try:
                # 检查文件是否有效
                if os.path.getsize(face['image']) > 0:
                    # 添加文件大小信息以方便调试
                    size_kb = os.path.getsize(face['image']) / 1024
                    logging.info(
                        f"加载列表图像: {face['image']}, 大小: {size_kb:.2f}KB")

                    # 添加随机参数确保不会被缓存
                    random_param = int(time.time() * 1000)
                    image_html = f"<img src='file={face['image']}?nocache={random_param}' width='50' height='auto' style='border-radius:3px; display:block; margin:0 auto;' />"

                    # 输出图像HTML标签以便调试
                    logging.debug(f"图像HTML: {image_html}")
                else:
                    logging.warning(f"图像文件为空: {face['image']}")
                    image_html = "<div style='width:50px; height:50px; background-color:#eee; border-radius:3px; display:block; margin:0 auto; text-align:center; line-height:50px;'>空</div>"
            except Exception as e:
                logging.error(f"准备图像HTML时出错: {e}")
                image_html = "<div style='width:50px; height:50px; background-color:#fdd; border-radius:3px; display:block; margin:0 auto; text-align:center; line-height:50px;'>错误</div>"
        else:
            image_html = "<div style='width:50px; height:50px; background-color:#eee; border-radius:3px; display:block; margin:0 auto;'></div>"

        html += f"<td style='text-align:center; padding:5px; vertical-align:middle;'>{image_html}</td>"

        # 其他单元格增加样式以确保内容可见
        # 只显示ID的前8位以节省空间
        html += f"<td style='padding:5px; vertical-align:middle;'>{face['id'][:8]}...</td>"
        html += f"<td style='padding:5px; vertical-align:middle;'>{face['name']}</td>"
        html += f"<td style='padding:5px; vertical-align:middle;'>{face['role']}</td>"
        html += f"<td style='padding:5px; vertical-align:middle;'>{face['zones']}</td>"
        html += f"<td style='padding:5px; vertical-align:middle;'>{face['registration_time']}</td>"
        html += "</tr>"

    html += "</tbody>"
    html += "</table>"
    html += "</div>"

    return html, gr.update(choices=[face['id'] for face in faces])


def ui_select_face(person_id):
    """当选择人脸ID时更新UI"""
    if not person_id:
        return None, None, "请选择人脸ID"

    # 查找人脸图像
    face_image = None
    image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
    all_images = []
    if os.path.exists(image_dir):
        image_files = [f for f in os.listdir(
            image_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

        # 按文件名排序，确保最新的图片在后面
        image_files.sort()

        if image_files:
            face_path = os.path.join(image_dir, image_files[0])
            # 收集所有图像路径
            all_images = [os.path.join(image_dir, f) for f in image_files]

            try:
                # 输出详细日志
                logging.info(
                    f"尝试加载图像: {face_path}, 文件是否存在: {os.path.exists(face_path)}, 大小: {os.path.getsize(face_path) if os.path.exists(face_path) else 'N/A'}")

                # 尝试使用PIL直接读取图像
                if os.path.exists(face_path) and os.path.getsize(face_path) > 0:
                    face_image = Image.open(face_path)
                    # 确保图像被加载
                    face_image.load()
                    logging.info(
                        f"成功用PIL读取人脸图像: {face_path}, 尺寸: {face_image.size}")
                else:
                    logging.error(f"图像文件不存在或为空: {face_path}")
            except Exception as e:
                logging.error(f"使用PIL读取人脸图像时出错: {e}, 文件: {face_path}")

                # 尝试使用OpenCV读取图像作为备选方案
                try:
                    logging.info(f"尝试使用OpenCV读取图像: {face_path}")
                    cv_img = cv2.imread(face_path)
                    if cv_img is not None and cv_img.size > 0:
                        # 转换BGR到RGB
                        cv_img = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
                        face_image = Image.fromarray(cv_img)
                        logging.info(
                            f"使用OpenCV成功读取图像, 尺寸: {face_image.size if face_image else 'N/A'}")
                    else:
                        logging.error(f"OpenCV无法读取图像或图像为空: {face_path}")
                        # 尝试使用文件路径方式
                        face_image = face_path
                        logging.info(f"将直接使用图像路径: {face_path}")
                except Exception as cv_error:
                    logging.error(f"使用OpenCV读取图像时出错: {cv_error}")
                    # 尝试使用文件路径方式
                    face_image = face_path
                    logging.info(f"将直接使用图像路径: {face_path}")

    # 获取嵌入向量
    embedding = get_face_embedding(person_id)

    # 使用新的对比可视化函数
    embedding_viz = plot_embedding_comparison(
        embedding, person_id) if embedding is not None else None

    # 获取人物信息
    metadata = load_metadata()
    info = ""

    if person_id in metadata:
        data = metadata[person_id]
        name = data.get('name', person_id)
        role = data.get('role', '未指定')
        zones = ', '.join(data.get('authorized_zones', [])) or '无'
        reg_time = data.get('registration_time', '未知')

        info = f"### 人物信息\n"
        info += f"- **ID**: {person_id}\n"
        info += f"- **姓名**: {name}\n"
        info += f"- **角色**: {role}\n"
        info += f"- **授权区域**: {zones}\n"
        info += f"- **注册时间**: {reg_time}\n"
        info += f"- **照片数量**: {len(all_images)}张\n"

        # 添加所有照片的预览（使用HTML格式）
        if all_images:
            info += "\n### 所有照片\n"
            info += "<div style='display:flex; flex-wrap:wrap; gap:10px; margin-top:10px;'>\n"
            for img_path in all_images:
                # 检查文件是否真实存在
                if os.path.exists(img_path) and os.path.getsize(img_path) > 0:
                    info += f"<img src='file={img_path}' width='100' height='auto' style='border-radius:4px; object-fit:cover;' />\n"
            info += "</div>\n"

        if embedding is not None:
            info += f"\n### 嵌入向量信息\n"
            info += f"- **维度**: {len(embedding)}\n"
            info += f"- **范围**: [{embedding.min():.4f}, {embedding.max():.4f}]\n"
            info += f"- **均值**: {embedding.mean():.4f}\n"

            # 计算与其他人脸的相似度
            if person_id in recognizer.known_face_embeddings:
                info += f"\n### 与其他人脸的相似度\n"
                similarities = []
                for other_id, other_embedding in recognizer.known_face_embeddings.items():
                    if other_id == person_id:
                        continue
                    similarity = np.dot(embedding, other_embedding)
                    other_name = metadata.get(
                        other_id, {}).get('name', other_id)
                    similarities.append((other_id, other_name, similarity))

                # 按相似度降序排序
                similarities.sort(key=lambda x: x[2], reverse=True)

                # 显示前5个最相似的人脸
                for i, (other_id, other_name, sim) in enumerate(similarities[:5], 1):
                    info += f"- **{other_name}**: {sim:.4f}\n"
        else:
            info += "\n**警告**: 未找到嵌入向量文件"
    else:
        info = f"未找到ID为 {person_id} 的信息"

    return face_image, embedding_viz, info


def ui_webcam_detect(image):
    """通过网络摄像头检测人脸"""
    return detect_faces(image)


def ui_webcam_recognize(image):
    """通过网络摄像头识别人脸"""
    return recognize_face(image)


def ui_upload_recognize(image):
    """上传图片识别人脸"""
    return recognize_face(image)


def ui_delete_face(person_id):
    """删除人脸"""
    if not person_id:
        return "请选择要删除的人脸ID", gr.update()

    try:
        # 删除嵌入向量文件夹
        embedding_dir = os.path.join(KNOWN_FACES_DIR, person_id)
        if os.path.exists(embedding_dir):
            import shutil
            shutil.rmtree(embedding_dir)

        # 向后兼容检查旧目录结构的向量文件
        old_embedding_file = os.path.join(KNOWN_FACES_DIR, f"{person_id}.npy")
        if os.path.exists(old_embedding_file):
            os.remove(old_embedding_file)

        # 更新元数据
        metadata = load_metadata()
        if person_id in metadata:
            del metadata[person_id]
            save_metadata(metadata)

        # 删除图像目录
        image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
        if os.path.exists(image_dir):
            import shutil
            shutil.rmtree(image_dir)

        message = f"成功删除人脸: {person_id}"
        logging.info(message)

        # 重新加载人脸数据到识别器
        if recognizer and hasattr(recognizer, '_load_known_faces'):
            recognizer._load_known_faces()

        # 刷新人脸列表
        html, dropdown = ui_list_faces()
        return message, dropdown
    except Exception as e:
        error_msg = f"删除人脸时出错: {e}"
        logging.error(error_msg)
        return error_msg, gr.update()


def extract_face_embedding(image, face_index=0):
    """从图像中提取人脸embedding"""
    global detector, recognizer

    if recognizer is None or not hasattr(recognizer, 'is_ready') or not recognizer.is_ready():
        return None, "人脸识别模型未加载，无法提取embedding"

    try:
        # 如果输入是PIL图像，转换为numpy数组
        if isinstance(image, Image.Image):
            image = np.array(image)

        # 检测人脸
        face_results = detector.detect(image)

        # 处理检测结果
        has_faces = False
        faces = []

        if hasattr(face_results, 'xyxy') and len(face_results.xyxy) > 0:
            has_faces = True
            boxes = face_results.xyxy
            for box in boxes:
                x1, y1, x2, y2 = map(int, box[:4])
                faces.append((x1, y1, x2, y2))
        elif face_results is not None and len(face_results) > 0:
            has_faces = True
            for box in face_results:
                x1, y1, x2, y2 = map(int, box[:4])
                faces.append((x1, y1, x2, y2))

        if not has_faces or face_index >= len(faces):
            return None, f"未检测到人脸或索引{face_index}超出范围"

        # 选择指定索引的人脸
        x1, y1, x2, y2 = faces[face_index]
        face_img = image[y1:y2, x1:x2]

        # 提取embedding - 使用正确的get_embedding方法
        try:
            embedding = recognizer.get_embedding(face_img)
            if embedding is None:
                return None, "无法提取人脸特征，请上传更清晰的照片"
            return embedding, f"成功提取人脸embedding (维度: {embedding.shape[0]})"
        except Exception as e:
            logging.error(f"提取embedding时出错: {e}")
            return None, f"提取embedding出错: {str(e)}"

    except Exception as e:
        logging.error(f"处理图像时出错: {e}")
        return None, f"处理出错: {str(e)}"


def compare_embeddings(embedding1, embedding2):
    """比较两个embedding的相似度"""
    if embedding1 is None or embedding2 is None:
        return 0.0

    try:
        if hasattr(recognizer, '_calculate_similarity'):
            # 使用recognizer的方法计算相似度
            similarity = recognizer._calculate_similarity(
                embedding1, embedding2)
        else:
            # 如果没有自定义方法，使用余弦相似度
            similarity = np.dot(embedding1, embedding2) / \
                (np.linalg.norm(embedding1) * np.linalg.norm(embedding2))

        return float(similarity)
    except Exception as e:
        logging.error(f"计算相似度时出错: {e}")
        return 0.0


def find_closest_faces(embedding, top_k=5):
    """找到数据库中与给定embedding最相似的k个人脸"""
    if embedding is None or recognizer is None or not hasattr(recognizer, 'known_face_embeddings'):
        return []

    try:
        # 加载元数据
        metadata = load_metadata()

        # 计算所有已知人脸的相似度
        results = []

        for face_id, stored_embedding in recognizer.known_face_embeddings.items():
            similarity = compare_embeddings(embedding, stored_embedding)

            # 获取人物信息
            name = face_id
            role = "未知"

            if face_id in metadata:
                name = metadata[face_id].get('name', face_id)
                role = metadata[face_id].get('role', '未知')

            results.append({
                'id': face_id,
                'name': name,
                'role': role,
                'similarity': similarity
            })

        # 按相似度排序
        results.sort(key=lambda x: x['similarity'], reverse=True)

        # 返回top_k结果
        return results[:top_k]

    except Exception as e:
        logging.error(f"查找相似人脸时出错: {e}")
        return []


def detect_and_crop_faces(image):
    """检测并裁剪出图像中的所有人脸"""
    if detector is None:
        if not init_face_modules():
            return [], "人脸检测模块初始化失败"

    try:
        # 如果输入是PIL图像，转换为numpy数组
        if isinstance(image, Image.Image):
            image = np.array(image)

        # 检测人脸
        face_results = detector.detect(image)

        # 处理检测结果
        faces = []

        if hasattr(face_results, 'xyxy') and len(face_results.xyxy) > 0:
            boxes = face_results.xyxy
            for i, box in enumerate(boxes):
                x1, y1, x2, y2 = map(int, box[:4])
                confidence = box[4] if len(box) > 4 else 1.0

                # 裁剪人脸
                face_img = image[y1:y2, x1:x2]

                # 转换为PIL
                face_pil = Image.fromarray(face_img)

                faces.append({
                    "image": face_pil,
                    "bbox": (x1, y1, x2, y2),
                    "confidence": confidence,
                    "index": i
                })
        elif face_results is not None and len(face_results) > 0:
            for i, box in enumerate(face_results):
                x1, y1, x2, y2 = map(int, box[:4])
                confidence = box[4] if len(box) > 4 else 1.0

                # 裁剪人脸
                face_img = image[y1:y2, x1:x2]

                # 转换为PIL
                face_pil = Image.fromarray(face_img)

                faces.append({
                    "image": face_pil,
                    "bbox": (x1, y1, x2, y2),
                    "confidence": confidence,
                    "index": i
                })

        if faces:
            return faces, f"检测到 {len(faces)} 个人脸"
        else:
            return [], "未检测到人脸"

    except Exception as e:
        logging.error(f"检测人脸时出错: {e}")
        return [], f"检测出错: {str(e)}"


def ui_embedding_analysis(image):
    """分析上传图片中的人脸embedding"""
    if image is None:
        return (
            None,                # 检测结果图像
            None,                # 人脸缩略图
            "请先上传图片",        # 检测信息
            None,                # Embedding可视化
            "无分析数据",          # Embedding分析
            None,                # 相似人脸信息
        )

    # 检测人脸
    result_img, msg = detect_faces(image)

    # 检测并裁剪人脸
    faces, crop_msg = detect_and_crop_faces(image)

    if not faces:
        return (
            result_img,
            None,
            crop_msg,
            None,
            "未检测到人脸，无法提取embedding",
            None,
        )

    # 使用第一个人脸
    face = faces[0]

    # 提取embedding
    embedding, extract_msg = extract_face_embedding(image, face["index"])

    # 可视化embedding - 使用增强的多维可视化
    embedding_viz = plot_embedding_comparison(
        embedding) if embedding is not None else None

    # Embedding分析
    if embedding is not None:
        analysis = f"### Embedding分析\n"
        analysis += f"- **维度**: {embedding.shape[0]}\n"
        analysis += f"- **范围**: [{embedding.min():.4f}, {embedding.max():.4f}]\n"
        analysis += f"- **均值**: {embedding.mean():.4f}\n"
        analysis += f"- **标准差**: {embedding.std():.4f}\n"
        analysis += f"- **L2范数**: {np.linalg.norm(embedding):.4f}\n"

        # 添加数据维度分析
        if len(embedding) > 10:
            # 找出嵌入向量中最显著的几个维度
            sorted_indices = np.argsort(np.abs(embedding))[::-1]
            top_indices = sorted_indices[:5]

            analysis += f"\n### 最显著的维度\n"
            for i, idx in enumerate(top_indices):
                analysis += f"- **维度 {idx}**: {embedding[idx]:.4f}\n"
    else:
        analysis = "无法提取embedding进行分析"

    # 寻找相似人脸
    similar_faces = find_closest_faces(
        embedding, top_k=5) if embedding is not None else []

    # 格式化相似人脸信息
    if similar_faces:
        similar_info = "<h4>最相似的人脸</h4>"
        similar_info += "<table style='width:100%; border-collapse: collapse;'>"
        similar_info += "<tr style='background-color: #f2f2f2;'><th>ID</th><th>姓名</th><th>角色</th><th>相似度</th></tr>"

        for face in similar_faces:
            similar_info += f"<tr style='border-bottom: 1px solid #ddd;'>"
            similar_info += f"<td>{face['id'][:8]}...</td>"
            similar_info += f"<td>{face['name']}</td>"
            similar_info += f"<td>{face['role']}</td>"
            similar_info += f"<td>{face['similarity']:.4f}</td>"
            similar_info += "</tr>"

        similar_info += "</table>"
    else:
        similar_info = "未找到相似的已知人脸" if embedding is not None else "无法比较相似度"

    # 检查face词典中是否有image键
    face_image = face.get("image", None)

    return (
        result_img,          # 检测结果图像
        face_image,          # 人脸缩略图
        crop_msg,            # 检测信息
        embedding_viz,       # Embedding可视化
        analysis,            # Embedding分析
        similar_info,        # 相似人脸信息
    )


def ui_webcam_embedding(image):
    """从摄像头图像中提取人脸embedding"""
    return ui_embedding_analysis(image)


def register_new_face(image, name, role, authorized_zones):
    """注册新人脸到数据库"""
    if detector is None or recognizer is None:
        if not init_face_modules():
            return "人脸检测或识别模块初始化失败", None

    try:
        # 如果输入是PIL图像，转换为numpy数组
        if isinstance(image, Image.Image):
            image = np.array(image)

        # 检测人脸
        face_results = detector.detect(image)

        # 处理检测结果
        if hasattr(face_results, 'xyxy') and len(face_results.xyxy) > 0:
            boxes = face_results.xyxy
        elif face_results is not None and len(face_results) > 0:
            boxes = face_results
        else:
            return "未检测到人脸，请上传清晰的正面人脸照片", None

        # 使用第一个检测到的人脸
        x1, y1, x2, y2 = map(int, boxes[0][:4])
        face_img = image[y1:y2, x1:x2]

        # 提取embedding - 使用正确的get_embedding方法
        try:
            embedding = recognizer.get_embedding(face_img)
            if embedding is None:
                return "无法提取人脸特征，请上传更清晰的照片", None
        except Exception as e:
            logging.error(f"提取embedding时出错: {e}")
            return f"提取人脸特征出错: {str(e)}", None

        # 生成唯一ID
        person_id = str(uuid.uuid4())

        # 创建用于存储图像的目录
        face_image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
        os.makedirs(face_image_dir, exist_ok=True)
        face_image_path = os.path.join(face_image_dir, "face.jpg")
        cv2.imwrite(face_image_path, cv2.cvtColor(face_img, cv2.COLOR_RGB2BGR))

        # 创建用于存储向量的目录
        embedding_dir = os.path.join(KNOWN_FACES_DIR, person_id)
        os.makedirs(embedding_dir, exist_ok=True)
        embedding_file = os.path.join(embedding_dir, "embedding.npy")
        np.save(embedding_file, embedding)

        # 更新元数据
        metadata = load_metadata()

        # 处理授权区域
        zones = []
        if authorized_zones:
            zones = [zone.strip()
                     for zone in authorized_zones.split(",") if zone.strip()]

        metadata[person_id] = {
            "name": name,
            "role": role,
            "authorized_zones": zones,
            "registration_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

        save_metadata(metadata)

        # 重新加载人脸数据到识别器
        recognizer._load_known_faces()

        return f"成功注册人脸: {name}", person_id

    except Exception as e:
        logging.error(f"注册人脸时出错: {e}")
        return f"注册出错: {str(e)}", None


def ui_register_face(image, name, role, authorized_zones):
    """UI函数：注册新人脸"""
    if image is None:
        return "请先上传人脸图片", gr.update(), gr.update()

    if not name:
        return "请输入姓名", gr.update(), gr.update()

    result, person_id = register_new_face(image, name, role, authorized_zones)

    # 如果注册失败，提前返回
    if not person_id:
        return result, gr.update(), gr.update()

    # 刷新人脸列表
    html, dropdown = ui_list_faces()

    # 自动展示刚注册的人脸图像
    logging.info(f"人脸注册成功，ID: {person_id}, 正在加载图像...")

    # 直接加载注册的面部图像
    face_image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
    face_img_path = os.path.join(face_image_dir, "face.jpg")

    # 添加图像显示信息到结果中
    if os.path.exists(face_img_path):
        result += f"</br><img src='file={face_img_path}' width='150' height='auto' />"
        logging.info(f"已添加图像到结果: {face_img_path}")
    else:
        logging.error(f"找不到注册后的图像文件: {face_img_path}")
        result += "</br>图像保存成功，但无法显示预览"

    return result, html, dropdown


def ui_upload_detect(image):
    """通过上传图片检测人脸"""
    return detect_faces(image)


def add_face_photo(person_id, image):
    """为已有的人脸ID添加新的照片"""
    if not person_id:
        return "请先选择人脸ID", None

    if image is None:
        return "请上传照片", None

    try:
        # 如果输入是PIL图像，转换为numpy数组
        if isinstance(image, Image.Image):
            image = np.array(image)

        # 检测人脸
        face_results = detector.detect(image)

        # 处理检测结果
        if hasattr(face_results, 'xyxy') and len(face_results.xyxy) > 0:
            boxes = face_results.xyxy
        elif face_results is not None and len(face_results) > 0:
            boxes = face_results
        else:
            return "未检测到人脸，请上传清晰的正面人脸照片", None

        # 使用第一个检测到的人脸
        x1, y1, x2, y2 = map(int, boxes[0][:4])
        face_img = image[y1:y2, x1:x2]

        # 创建用于存储图像的目录
        face_image_dir = os.path.join(FACE_IMAGES_DIR, person_id)
        os.makedirs(face_image_dir, exist_ok=True)

        # 生成新的照片文件名，基于时间戳
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        face_image_path = os.path.join(face_image_dir, f"face_{timestamp}.jpg")
        cv2.imwrite(face_image_path, cv2.cvtColor(face_img, cv2.COLOR_RGB2BGR))

        # 使用FaceRecognizer添加新的嵌入向量
        if recognizer and hasattr(recognizer, 'add_face_photo'):
            success, new_embedding = recognizer.add_face_photo(
                person_id, face_img)
            if success:
                return f"成功为ID:{person_id}添加新照片和嵌入向量", face_image_path
            else:
                return "保存了照片，但未能更新嵌入向量", face_image_path
        else:
            # 提取新照片的embedding
            try:
                new_embedding = recognizer.get_embedding(face_img)
                if new_embedding is None:
                    return "保存了照片，但无法提取人脸特征，可能会影响识别效果", face_image_path

                # 保存新的embedding（可选：可以计算平均embedding或保留多个embedding）
                # 这里选择计算与现有embedding的平均值
                existing_embedding = get_face_embedding(person_id)
                if existing_embedding is not None:
                    # 计算平均embedding
                    avg_embedding = (existing_embedding + new_embedding) / 2
                    # 归一化
                    avg_embedding = avg_embedding / \
                        np.linalg.norm(avg_embedding)

                    # 保存新的平均embedding
                    embedding_dir = os.path.join(KNOWN_FACES_DIR, person_id)
                    embedding_file = os.path.join(
                        embedding_dir, "embedding.npy")
                    np.save(embedding_file, avg_embedding)

                    # 加载最新的人脸数据
                    if recognizer and hasattr(recognizer, '_load_known_faces'):
                        recognizer._load_known_faces()

            except Exception as e:
                logging.error(f"提取或更新embedding时出错: {e}")
                return f"照片已保存，但更新特征向量时出错: {str(e)}", face_image_path

        # 成功添加
        return f"成功为ID:{person_id}添加新照片", face_image_path

    except Exception as e:
        logging.error(f"添加照片时出错: {e}")
        return f"添加照片出错: {str(e)}", None


def ui_add_face_photo(person_id, image):
    """UI函数：为已有人脸添加照片"""
    if not person_id:
        return "请先选择人脸ID", None, gr.update()

    if image is None:
        return "请上传照片", None, gr.update()

    result, image_path = add_face_photo(person_id, image)

    # 获取新照片预览
    preview_image = None
    if image_path and os.path.exists(image_path):
        try:
            preview_image = Image.open(image_path)
        except Exception as e:
            logging.error(f"读取新添加的照片出错: {e}")

    # 刷新人脸列表
    html, _ = ui_list_faces()

    return result, preview_image, html


def create_interface():
    """创建Gradio界面"""
    with gr.Blocks(title="人脸管理系统", theme=gr.themes.Soft()) as interface:
        gr.Markdown("# 人脸管理与识别系统")

        # 检查模型和配置
        init_result = init_face_modules()
        model_status = "✅ 模型加载成功" if recognizer and hasattr(
            recognizer, 'is_ready') and recognizer.is_ready() else "⚠️ 模型加载失败，某些功能可能不可用"

        gr.Markdown(f"基于深度学习的人脸管理、检测与识别系统 | 模型状态: {model_status}")

        if not init_result or not (recognizer and hasattr(recognizer, 'is_ready') and recognizer.is_ready()):
            with gr.Box():
                gr.Markdown("""### ⚠️ 模型初始化失败
                
模型加载出现问题，可能原因：
1. ONNX模型文件可能损坏或格式不兼容
2. ONNX运行时配置不正确

**解决方案**：
1. 尝试重新运行 `python models/face/setup_face_module.py` 完成设置
2. 检查 `data/checkpoints/buffalo_l.onnx` 文件是否完整（约275MB）
3. 重新运行 `python models/face/download_face_model.py` 下载模型

**当前状态**：人脸检测功能可用，但识别功能受限
                """)

        with gr.Tabs():
            # 人脸库管理标签页
            with gr.TabItem("人脸库管理"):
                with gr.Tabs():
                    # 人脸列表和详情Tab
                    with gr.TabItem("人脸列表和详情"):
                        with gr.Row():
                            with gr.Column(scale=2):
                                face_list_html = gr.HTML("加载中...")
                                refresh_btn = gr.Button("刷新列表")

                            with gr.Column(scale=1):
                                face_id_dropdown = gr.Dropdown(
                                    choices=[], label="选择人脸ID")
                                delete_btn = gr.Button(
                                    "删除所选人脸", variant="stop")
                                delete_msg = gr.Textbox(label="操作结果")

                        with gr.Row():
                            with gr.Column():
                                face_image = gr.Image(
                                    label="人脸图像", type="pil", show_download_button=True, show_label=True)

                            with gr.Column():
                                face_info = gr.Markdown("请选择人脸ID查看详情")

                        with gr.Row():
                            embedding_viz = gr.Image(label="嵌入向量可视化")

                    # 添加照片Tab
                    with gr.TabItem("添加照片"):
                        gr.Markdown("为已注册的人脸添加更多照片，增强识别能力")
                        with gr.Row():
                            with gr.Column():
                                add_photo_dropdown = gr.Dropdown(
                                    choices=[], label="选择人脸ID")
                                add_photo_image = gr.Image(
                                    type="pil", label="上传新照片")
                                add_photo_btn = gr.Button(
                                    "添加照片", variant="primary")

                            with gr.Column():
                                add_photo_result = gr.Textbox(label="添加结果")
                                add_photo_preview = gr.Image(label="新照片预览")
                                add_photo_list_html = gr.HTML("请添加照片")

                    # 注册新人脸Tab
                    with gr.TabItem("注册新人脸"):
                        with gr.Row():
                            with gr.Column():
                                register_image = gr.Image(
                                    type="pil", label="上传人脸图片")
                                register_name = gr.Textbox(label="姓名")
                                register_role = gr.Textbox(
                                    label="角色", placeholder="例如：员工、访客、管理员")
                                register_zones = gr.Textbox(
                                    label="授权区域", placeholder="多个区域用逗号分隔，例如：前厅,办公室,会议室")
                                register_btn = gr.Button(
                                    "注册人脸", variant="primary")

                            with gr.Column():
                                register_result = gr.Textbox(label="注册结果")
                                register_list_html = gr.HTML("请注册人脸")

                # 事件处理
                refresh_btn.click(fn=ui_list_faces, inputs=[], outputs=[
                                  face_list_html, face_id_dropdown])
                face_id_dropdown.change(fn=ui_select_face, inputs=[face_id_dropdown], outputs=[
                                        face_image, embedding_viz, face_info])
                delete_btn.click(fn=ui_delete_face, inputs=[face_id_dropdown], outputs=[
                                 delete_msg, face_id_dropdown])
                register_btn.click(fn=ui_register_face,
                                   inputs=[register_image, register_name,
                                           register_role, register_zones],
                                   outputs=[register_result, register_list_html, face_id_dropdown])

                # 添加照片事件处理
                add_photo_dropdown.update = face_id_dropdown.update  # 共享人脸ID列表
                add_photo_btn.click(fn=ui_add_face_photo,
                                    inputs=[add_photo_dropdown,
                                            add_photo_image],
                                    outputs=[add_photo_result, add_photo_preview, add_photo_list_html])

            # 人脸检测标签页
            with gr.TabItem("人脸检测"):
                gr.Markdown("上传图片进行人脸检测")

                with gr.Row():
                    with gr.Column():
                        detect_upload_input = gr.Image(
                            type="pil", label="上传图片")

                    with gr.Column():
                        detect_upload_output = gr.Image(label="检测结果")
                        detect_upload_msg = gr.Textbox(label="检测结果")

                detect_upload_btn = gr.Button("检测人脸")
                detect_upload_btn.click(fn=ui_upload_detect, inputs=[
                    detect_upload_input], outputs=[detect_upload_output, detect_upload_msg])

            # 图片识别标签页
            with gr.TabItem("人脸识别"):
                gr.Markdown("上传图片进行人脸识别")

                if not (recognizer and hasattr(recognizer, 'is_ready') and recognizer.is_ready()):
                    gr.Markdown("⚠️ **注意**: 人脸识别模型未加载，此功能将仅显示检测结果")

                with gr.Row():
                    with gr.Column():
                        upload_input = gr.Image(type="pil", label="上传图片")

                    with gr.Column():
                        upload_output = gr.Image(label="识别结果")
                        upload_msg = gr.Textbox(label="识别结果")

                upload_btn = gr.Button("识别人脸")
                upload_btn.click(fn=ui_upload_recognize, inputs=[
                                 upload_input], outputs=[upload_output, upload_msg])

            # Embedding分析标签页
            with gr.TabItem("Embedding分析"):
                gr.Markdown("分析人脸的Embedding特征向量")

                if not (recognizer and hasattr(recognizer, 'is_ready') and recognizer.is_ready()):
                    gr.Markdown("⚠️ **注意**: 人脸识别模型未加载，此功能无法使用")

                with gr.Row():
                    with gr.Column(scale=1):
                        embedding_upload = gr.Image(
                            type="pil", label="上传图片")
                        analyze_btn = gr.Button("分析人脸Embedding")

                    with gr.Column(scale=1):
                        embedding_result = gr.Image(label="检测结果")
                        face_thumbnail = gr.Image(label="人脸缩略图")
                        embedding_msg = gr.Textbox(label="检测信息")

                with gr.Row():
                    with gr.Column():
                        embedding_viz_upload = gr.Image(
                            label="Embedding可视化")

                    with gr.Column():
                        embedding_analysis = gr.Markdown("无分析数据")

                with gr.Row():
                    similar_faces_html = gr.HTML("无相似人脸数据")

                # 事件处理
                analyze_btn.click(
                    fn=ui_embedding_analysis,
                    inputs=[embedding_upload],
                    outputs=[
                        embedding_result,
                        face_thumbnail,
                        embedding_msg,
                        embedding_viz_upload,
                        embedding_analysis,
                        similar_faces_html
                    ]
                )

        # 加载初始数据，同时更新添加照片下拉菜单
        interface.load(fn=ui_list_faces, inputs=[], outputs=[
                       face_list_html, face_id_dropdown])

    return interface


if __name__ == "__main__":
    # 确保目录结构正确
    ensure_directories()

    # 验证设置
    setup_ok = verify_setup()
    if not setup_ok:
        logging.warning("人脸模块设置不完整，某些功能可能无法正常工作")
        logging.info("请先运行 python models/face/setup_face_module.py 完成设置")

    # 创建并启动界面
    interface = create_interface()

    # 尝试不同的端口，避免端口冲突
    try:
        logging.info("尝试在端口8080启动服务...")
        interface.launch(share=False, server_name="0.0.0.0", server_port=8080)
    except OSError as e:
        logging.warning(f"端口8080被占用: {e}")
        try:
            # 尝试另一个端口
            logging.info("尝试在端口7000启动服务...")
            interface.launch(
                share=False, server_name="0.0.0.0", server_port=7000)
        except OSError:
            # 使用自动分配的端口
            logging.info("使用自动分配的端口启动服务...")
            interface.launch(share=False, server_name="0.0.0.0")
