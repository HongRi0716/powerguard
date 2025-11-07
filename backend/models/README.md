# PowerGuard V2 - Models 模块

## 📁 目录结构

```
models/
├── __init__.py                      # 统一导出接口
│
├── detection/                       # 🎯 检测模型
│   ├── __init__.py
│   ├── owlv2_model.py              # OWLv2 零样本目标检测
│   └── groundingdino_model.py      # GroundingDINO 文本引导检测
│
├── segmentation/                    # ✂️ 分割模型
│   ├── __init__.py
│   └── sam/                        # Segment Anything Model
│       ├── __init__.py
│       ├── sam_model.py
│       └── sam_predictor.py
│
├── tracking/                        # 🎬 跟踪模型
│   ├── __init__.py
│   ├── tracker.py                  # 主跟踪器 (基于 DeAOT)
│   ├── deaot_tracker.py           # DeAOT 视频跟踪器
│   ├── sam2_tracker.py            # SAM2 视频跟踪器
│   ├── prompt_generator.py        # 提示生成器
│   └── test_tracker.py            # 跟踪器测试
│
├── face/                            # 👤 人脸识别模块
│   ├── __init__.py
│   ├── face_detector.py           # 人脸检测
│   ├── face_recognizer.py         # 人脸识别
│   ├── download_face_model.py     # 模型下载工具
│   ├── register_face.py           # 人脸注册工具
│   ├── manage_known_faces.py      # 人脸管理工具
│   └── README.md                  # 人脸模块文档
│
└── tracking__/                      # 🗄️ DeAOT 完整实现 (归档)
    └── aot/                        # AOT/DeAOT 核心代码
```

## 🎯 模块说明

### 1. 检测模块 (detection/)

提供多种目标检测能力：

- **OWLv2**: 零样本检测，支持任意文本描述的目标
- **GroundingDINO**: 文本引导的开放词汇检测

**使用示例**:

```python
from models.detection.owlv2_model import OWLv2Model

model = OWLv2Model(device="cuda")
results = model.detect(image, text_queries=["person", "car"])
```

### 2. 分割模块 (segmentation/)

基于 SAM (Segment Anything Model) 的实例分割：

- **SAMModel**: SAM 模型封装
- **SAMPredictor**: SAM 预测器，支持点击、框选等交互

**使用示例**:

```python
from models.segmentation.sam.sam_model import SAMModel

sam = SAMModel(checkpoint_path="path/to/sam.pth")
masks = sam.segment(image, boxes=detection_boxes)
```

### 3. 跟踪模块 (tracking/)

多种视频目标跟踪方案：

- **Tracker**: 主跟踪器，基于 DeAOT 的强大跟踪能力
- **DeAOTTracker**: DeAOT 跟踪器封装
- **SAM2Tracker**: SAM2 视频跟踪器（占位实现）

**使用示例**:

```python
from models.tracking.tracker import Tracker

tracker = Tracker(aot_args=config)
detections = tracker.update_tracks(frame, detections)
```

### 4. 人脸识别模块 (face/)

完整的人脸检测和识别流程：

- **FaceDetector**: 基于 MediaPipe 的人脸检测
- **FaceRecognizer**: 基于 InsightFace 的人脸识别

详细文档见: [face/README.md](face/README.md)

## 📝 导入规范

### 推荐导入方式

```python
# 方式1: 从顶层模块导入 (推荐)
from models import OWLv2Model, SAMModel, Tracker, FaceDetector

# 方式2: 从子模块导入
from models.detection import OWLv2Model, GroundingDINOModel
from models.segmentation import SAMModel, SAMPredictor
from models.tracking import Tracker, DeAOTTracker
from models.face import FaceDetector, FaceRecognizer

# 方式3: 直接导入具体模型
from models.detection.owlv2_model import OWLv2Model
from models.segmentation.sam.sam_model import SAMModel
```

### 延迟导入 (可选依赖)

所有模型都支持延迟导入，避免缺少依赖时启动失败：

```python
from models.detection import get_owlv2_model, get_groundingdino_model

# 仅在需要时加载
OWLv2Model = get_owlv2_model()
if OWLv2Model:
    model = OWLv2Model()
```

## 🔧 依赖管理

### 核心依赖

```
torch
numpy
opencv-python
supervision
```

### 可选依赖

- **检测模型**:

  - `transformers` (OWLv2)
  - `groundingdino` (GroundingDINO)

- **分割模型**:

  - `segment-anything` (SAM)

- **跟踪模型**:

  - `deot` (DeAOT) - 位于 `tracking__/` 目录

- **人脸识别**:
  - `mediapipe` (人脸检测)
  - `insightface` (人脸识别)

## 🔄 迁移指南

### 从旧结构迁移

如果你的代码使用了旧的导入路径：

```python
# 旧路径 ❌
from models.owlv2_model import OWLv2Model
from models.grounding.gdino_model import GroundingDINOModel
from models.sam.sam_model import SamModelWrapper
from models.deaot_tracker import DeAOTTracker
from models.sam2_tracker import SAM2Tracker

# 新路径 ✅
from models.detection.owlv2_model import OWLv2Model
from models.detection.groundingdino_model import GroundingDINOModel
from models.segmentation.sam.sam_model import SamModelWrapper
from models.tracking.deaot_tracker import DeAOTTracker
from models.tracking.sam2_tracker import SAM2Tracker
```

### 自动更新脚本

可以使用以下命令批量更新导入：

```bash
# Linux/Mac
find . -name "*.py" -exec sed -i 's/from models\.owlv2_model/from models.detection.owlv2_model/g' {} +
find . -name "*.py" -exec sed -i 's/from models\.grounding\.gdino_model/from models.detection.groundingdino_model/g' {} +

# Windows (PowerShell)
Get-ChildItem -Recurse -Filter *.py | ForEach-Object {
    (Get-Content $_.FullName) -replace 'from models\.owlv2_model', 'from models.detection.owlv2_model' | Set-Content $_.FullName
}
```

## 📊 模块依赖关系

```
services/
├── detection_service.py  → models.detection.*
├── tracking_service.py   → models.tracking.*
└── face_service.py       → models.face.*

core/
├── segmentation.py       → models.segmentation.*, models.detection.*
├── tracking.py           → models.tracking.*
└── id_association.py     → models.face.*
```

## 🎯 开发规范

### 添加新模型

1. 选择正确的子目录 (detection/segmentation/tracking/face)
2. 创建独立的模型文件
3. 在子模块的 `__init__.py` 中添加导出
4. 在顶层 `__init__.py` 中添加导出
5. 更新本 README

### 错误处理

所有模型都应该：

- 支持依赖缺失时的优雅降级
- 使用 try-except 包装导入
- 提供清晰的错误日志

示例：

```python
try:
    from transformers import Owlv2Processor
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    logger.warning("transformers 不可用")

class OWLv2Model:
    def __init__(self):
        if not TRANSFORMERS_AVAILABLE:
            raise ImportError("需要安装 transformers")
```

## 📝 更新日志

### 2025-11-07 - 目录结构重组

- ✨ 创建了 `detection/`, `segmentation/`, `tracking/` 子目录
- 🔄 迁移所有模型文件到对应子目录
- 📝 统一了导入接口
- 🔧 更新了所有导入路径
- 📚 添加了完整文档

### 历史结构

```
models/
├── owlv2_model.py
├── grounding/
│   └── gdino_model.py
├── sam/
├── deaot_tracker.py
├── sam2_tracker.py
└── tracking/
    └── tracker.py
```

## 🤝 贡献

添加新模型时，请确保：

1. ✅ 遵循目录结构规范
2. ✅ 提供完整的文档字符串
3. ✅ 支持依赖的优雅降级
4. ✅ 添加使用示例
5. ✅ 更新本 README

---

**维护者**: PowerGuard 开发团队  
**最后更新**: 2025-11-07
