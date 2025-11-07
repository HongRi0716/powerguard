# Face Recognition Module

本模块提供了人脸检测和识别功能，使用 MediaPipe 进行人脸检测，使用 InsightFace 进行人脸识别。

## 模块组件

- `face_detector.py`: 人脸检测器，使用 MediaPipe 实现
- `face_recognizer.py`: 人脸识别器，使用 InsightFace's Buffalo-L 模型实现
- `download_face_model.py`: 下载必要的人脸识别模型
- `fix_face_module.py`: 修复 Face 模块的常见问题
- `test_face_recognition.py`: 测试 Face 模块功能

## 快速开始

### 1. 下载人脸识别模型

首先，运行下载脚本获取必要的模型文件：

```bash
python models/face/download_face_model.py
```

这将下载 Buffalo-L 模型并放置到正确的位置（`data/checkpoints/buffalo_l.onnx`和`models/face/buffalo_l.onnx`）。

### 2. 验证模块设置

运行修复脚本以验证和修复任何配置问题：

```bash
python models/face/fix_face_module.py
```

该脚本会：

- 检查模型文件是否存在并可访问
- 验证配置文件中的路径是否正确
- 修复常见的配置问题

### 3. 测试人脸识别功能

运行测试脚本验证人脸识别功能是否正常：

```bash
python models/face/test_face_recognition.py
```

这会测试：

- 人脸检测
- 人脸识别模型加载
- 完整的识别流程

测试成功后，会在`data`目录生成两张结果图像：

- `face_detection_result.jpg`：显示检测到的人脸
- `face_recognition_result.jpg`：显示识别结果

## 配置说明

人脸识别模块的配置文件位于`configs/model_configs/face_config.yaml`，主要配置项包括：

### 检测器配置

```yaml
detector:
  score_threshold: 0.5 # 人脸检测阈值
  nms_threshold: 0.3 # 非极大值抑制阈值
```

### 识别器配置

```yaml
recognizer:
  model_path: "data/checkpoints/buffalo_l.onnx" # 模型路径
  known_faces_dir: "data/known_faces" # 已知人脸目录
  threshold: 0.6 # 识别阈值
```

## 常见问题

### 1. 模型文件找不到

错误信息：

```
Could not open model: buffalo_l.onnx
```

解决方法：

- 运行`download_face_model.py`下载模型
- 检查`configs/model_configs/face_config.yaml`中的`model_path`路径是否正确
- 使用绝对路径或正确的相对路径

### 2. 识别性能不佳

解决方法：

- 调整`face_config.yaml`中的`threshold`值（降低以增加匹配率，提高以增加准确性）
- 确保`known_faces_dir`中的参考人脸质量高且数量足够
- 检查照明条件和相机角度

### 3. 未能检测到人脸

解决方法：

- 调整`detector.score_threshold`参数（降低可检测更多人脸，但可能增加误检）
- 确保图像质量良好，光线充足
- 检查人脸角度和大小是否适合检测

## 项目集成

在项目中使用该模块的基本步骤：

1. 初始化检测器和识别器

```python
from models.face.face_detector import FaceDetector
from models.face.face_recognizer import FaceRecognizer

detector = FaceDetector()
recognizer = FaceRecognizer()
```

2. 检测人脸

```python
face_boxes = detector.detect(image)
```

3. 识别每个人脸

```python
for box in face_boxes:
    x1, y1, x2, y2 = box
    face_image = image[int(y1):int(y2), int(x1):int(x2)]
    face_id, confidence = recognizer.get_face_id(face_image)

    # 获取人名
    name = "Unknown"
    if face_id != "Unknown" and face_id in recognizer.person_metadata:
        name = recognizer.person_metadata[face_id].get('name', face_id)
```

## 模块依赖

- OpenCV: 图像处理
- MediaPipe: 人脸检测
- ONNX Runtime: 运行 InsightFace 模型
- NumPy: 数据处理

确保这些库已正确安装：

```bash
pip install opencv-python mediapipe onnxruntime numpy
```

## 注意事项

- 人脸识别模型（buffalo_l.onnx）大约占用 100MB 存储空间
- 识别准确性取决于参考人脸的质量和数量
- 为获得最佳效果，请在良好的光照条件下使用
