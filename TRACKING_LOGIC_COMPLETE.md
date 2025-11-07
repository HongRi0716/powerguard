# PowerGuardV2 完整跟踪逻辑

## 📋 概述

本文档详细说明 PowerGuardV2 的**检测 → 分割 → 跟踪**完整工作流程。

**更新日期**: 2025-11-07

---

## 🎯 核心架构

```
┌─────────────────────────────────────────────────────────────┐
│                     PowerGuardV2 跟踪系统                     │
└─────────────────────────────────────────────────────────────┘

                       ┌──────────────┐
                       │   输入源     │
                       │ 视频/图像/流 │
                       └──────┬───────┘
                              │
                ┌─────────────▼────────────────┐
                │      步骤 1: 检测             │
                │  DetectionService            │
                │  • OWLv2 (文本提示)          │
                │  • GroundingDINO (文本提示)  │
                └─────────────┬────────────────┘
                              │ 输出: Boxes + Scores
                              ▼
                ┌─────────────────────────────┐
                │      步骤 2: 分割 (可选)     │
                │  SegmentationService        │
                │  • 点提示 → SAM             │
                │  • 框提示 → SAM             │
                │  • 文本 → 检测器 → SAM      │
                │  • 自动分割                  │
                └─────────────┬───────────────┘
                              │ 输出: Masks + Boxes
                              ▼
                ┌─────────────────────────────┐
                │      步骤 3: 跟踪            │
                │  TrackingService            │
                │  • ByteTrack (快速)         │
                │  • DeAOT (精确掩码)         │
                │  • SAM2 (端到端)            │
                └─────────────┬───────────────┘
                              │ 输出: Tracked Objects
                              ▼
                ┌─────────────────────────────┐
                │      结果输出                │
                │  • ID + Boxes + Masks       │
                │  • 可视化                   │
                │  • 事件告警                 │
                └─────────────────────────────┘
```

---

## 🔄 完整工作流程

### 流程 1: 基础流程 (检测 + 跟踪)

**适用场景**: 实时监控、快速跟踪

```python
# ============================================================================
# 初始化服务
# ============================================================================
from services.detection_service import DetectionService
from services.tracking_service import TrackingService

detector = DetectionService(config['detection'])
tracker = TrackingService(config['tracker'])

# ============================================================================
# 处理视频流
# ============================================================================
for frame in video:
    # 步骤 1: 检测
    detections = detector.detect(frame, text_prompt="person, car")
    # 返回: supervision.Detections
    #   - xyxy: [[x1,y1,x2,y2], ...] - 边界框
    #   - confidence: [0.9, 0.8, ...] - 置信度
    #   - class_id: [0, 1, ...] - 类别ID

    # 步骤 2: 跟踪
    tracked = tracker.track(frame, detections)
    # 返回: supervision.Detections (带 tracker_id)
    #   - tracker_id: [1, 2, 3, ...] - 跟踪ID

    # 使用结果
    for i, track_id in enumerate(tracked.tracker_id):
        box = tracked.xyxy[i]
        confidence = tracked.confidence[i]
        print(f"对象 {track_id}: box={box}, conf={confidence}")
```

**数据流图**:

```
Frame
  ↓
[Detector] → Boxes + Scores
  ↓
[ByteTrack] → Boxes + IDs
  ↓
Result
```

---

### 流程 2: 完整流程 (检测 + 分割 + 跟踪)

**适用场景**: 精确分割、视频编辑

```python
# ============================================================================
# 初始化服务
# ============================================================================
from services.detection_service import DetectionService
from services.segmentation_service import SegmentationService
from services.tracking_service import TrackingService

detector = DetectionService(config['detection'])
segmentor = SegmentationService(config['segmentation'])
tracker = TrackingService(config['tracker'], segmentor)

# ============================================================================
# 处理视频流
# ============================================================================
for frame in video:
    # 步骤 1: 检测
    detections = detector.detect(frame, text_prompt="person")
    # 返回: Detections with boxes

    # 步骤 2: 分割 (使用检测框作为提示)
    if segmentor.is_available() and len(detections) > 0:
        masks = segmentor.segment_from_boxes(frame, detections.xyxy)
        # 返回: np.ndarray (N, H, W) - 每个对象一个掩码

        # 将掩码添加到检测结果
        detections.mask = masks

    # 步骤 3: 跟踪 (使用掩码)
    tracked = tracker.track(frame, detections)
    # 返回: Detections with boxes, masks, tracker_id

    # 使用结果
    for i, track_id in enumerate(tracked.tracker_id):
        box = tracked.xyxy[i]
        mask = tracked.mask[i] if tracked.mask is not None else None

        if mask is not None:
            # 使用精确掩码
            contours = extract_contours(mask)
            print(f"对象 {track_id}: 轮廓点数={len(contours)}")
        else:
            # 仅使用边界框
            print(f"对象 {track_id}: box={box}")
```

**数据流图**:

```
Frame
  ↓
[Detector] → Boxes
  ↓
[SAM Segmentor] → Boxes + Masks
  ↓
[DeAOT Tracker] → Boxes + Masks + IDs
  ↓
Result
```

---

### 流程 3: 交互式初始化 (点/框/文本提示)

**适用场景**: 用户交互标注、精确跟踪

#### 3.1 点提示模式

```python
# ============================================================================
# 初始化 (第一帧)
# ============================================================================
from services.segmentation_service import SegmentationService
from models.tracking.deaot_tracker import DeAOTTracker
from models.tracking.sam_deaot_integrator import SAMDeAOTIntegrator

# 创建服务
segmentor = SegmentationService(config['segmentation'])
deaot = DeAOTTracker(config['tracker'])
integrator = SAMDeAOTIntegrator(segmentor, deaot)

# 用户点击点
first_frame = video[0]
prompts = {
    'type': 'point',
    'data': {
        'coords': np.array([
            [100, 100],  # 点1: 对象1的中心
            [200, 200],  # 点2: 对象2的中心
            [150, 150]   # 点3: 对象1的边缘 (精细化)
        ]),
        'labels': np.array([1, 1, 1])  # 1=前景, 0=背景
    }
}

# 初始化跟踪
initial_mask = integrator.initialize_from_prompts(first_frame, prompts)
# 返回: (H, W) 整数掩码
#   0 = 背景
#   1 = 对象1
#   2 = 对象2

print(f"初始化完成，跟踪 {len(np.unique(initial_mask))-1} 个对象")

# ============================================================================
# 持续跟踪 (后续帧)
# ============================================================================
for frame in video[1:]:
    # DeAOT 自动跟踪
    pred_mask = deaot.track(frame)
    # 返回: (H, W) 整数掩码，保持对象ID

    # 可视化
    visualize_mask(frame, pred_mask)
```

**工作流程**:

```
用户点击 (点坐标)
  ↓
SAM.predict(image, points, labels)
  ↓
二值掩码 [True/False]
  ↓
合并为整数掩码 [0, 1, 2, ...]
  ↓
DeAOT.add_reference_frame(frame, mask)
  ↓
初始化完成
  ↓
DeAOT.track(next_frame) → 预测掩码
```

#### 3.2 框提示模式

```python
# 用户拖拽框选
prompts = {
    'type': 'box',
    'data': {
        'boxes': np.array([
            [50, 50, 150, 150],    # 框1: 对象1
            [200, 200, 300, 300]   # 框2: 对象2
        ])
    }
}

# 初始化跟踪
initial_mask = integrator.initialize_from_prompts(first_frame, prompts)

# 内部流程:
# 1. SAM.predict(image, box) 对每个框
# 2. 获取多个二值掩码
# 3. 合并为整数掩码
# 4. 初始化DeAOT
```

**工作流程**:

```
用户拖拽框选 (边界框)
  ↓
for each box:
    SAM.predict(image, box)
  ↓
多个二值掩码
  ↓
合并为整数掩码 [0, 1, 2, ...]
  ↓
DeAOT.add_reference_frame(frame, mask)
  ↓
初始化完成
```

#### 3.3 文本提示模式

```python
# 用户输入文本
prompts = {
    'type': 'text',
    'data': {
        'text': 'person wearing red shirt',
        'detection_service': detector  # 需要检测器
    }
}

# 初始化跟踪
initial_mask = integrator.initialize_from_prompts(first_frame, prompts)

# 内部流程:
# 1. Detector.detect(image, text) → 边界框
# 2. SAM.predict(image, boxes) → 掩码
# 3. 合并掩码 → 整数掩码
# 4. 初始化DeAOT
```

**工作流程**:

```
用户输入文本 ("person with red shirt")
  ↓
Detector.detect(image, text)
  ↓
检测框 [[x1,y1,x2,y2], ...]
  ↓
for each box:
    SAM.predict(image, box)
  ↓
多个二值掩码
  ↓
合并为整数掩码
  ↓
DeAOT.add_reference_frame(frame, mask)
  ↓
初始化完成
```

---

### 流程 4: SAM2 端到端跟踪

**适用场景**: 交互式标注、快速原型

```python
# ============================================================================
# 初始化
# ============================================================================
from models.tracking.sam2_tracker import SAM2Tracker

sam2 = SAM2Tracker(
    model_type="sam2.1_hiera_base_plus",
    checkpoint_path=config['tracker']['sam2_checkpoint_path']
)

# ============================================================================
# 使用点提示初始化
# ============================================================================
first_frame = video[0]
prompts = {
    'points': [[100, 100], [200, 200]],
    'labels': [1, 1],
    'frame_idx': 0
}

result = sam2.initialize_from_prompts(first_frame, prompts)
# 返回: {
#   'mask': (H, W),
#   'object_id': 1,
#   'confidence': 0.95
# }

# ============================================================================
# 持续跟踪
# ============================================================================
for t, frame in enumerate(video[1:], start=1):
    results = sam2.track(frame)
    # 返回: {
    #   'obj_1': {'mask': ..., 'confidence': 0.95},
    #   'obj_2': {'mask': ..., 'confidence': 0.90}
    # }

    # 检查跟踪质量
    for obj_id, result in results.items():
        if result['confidence'] < 0.5:
            # 跟踪质量下降，添加纠正
            correction = {
                'points': [[150, 150]],
                'labels': [1],
                'frame_idx': t
            }
            sam2.add_correction(frame, correction)
```

**工作流程**:

```
用户提示 (点/框)
  ↓
SAM2.initialize(frame, prompts)
  ↓
SAM2 内置编码器 → 特征
  ↓
SAM2 内置解码器 → 初始掩码
  ↓
保存到记忆
  ↓
for next_frame:
    SAM2.track(frame)
      ↓
    时序传播 + 掩码预测
      ↓
    输出掩码 + 置信度
```

---

## 📊 详细数据流

### 数据结构

#### 1. Detections (检测结果)

```python
# supervision.Detections 对象
detections = sv.Detections(
    xyxy=np.array([
        [10, 20, 100, 150],  # 对象1: [x1, y1, x2, y2]
        [200, 300, 280, 450]  # 对象2
    ]),
    confidence=np.array([0.95, 0.87]),
    class_id=np.array([0, 1]),  # 0=person, 1=car
    tracker_id=np.array([1, 2])  # 跟踪ID (跟踪后添加)
)

# 可选: 掩码 (分割后添加)
detections.mask = np.array([
    [[0, 1, 1], [0, 1, 1]],  # 对象1的二值掩码
    [[1, 0, 0], [1, 0, 0]]   # 对象2的二值掩码
])  # shape: (N, H, W)
```

#### 2. SAM 输出格式

```python
# SAM 预测输出
masks, scores, logits = sam_predictor.predict(
    point_coords=points,
    point_labels=labels,
    multimask_output=False
)

# masks: (1, H, W) 或 (3, H, W) if multimask_output=True
# scores: (1,) 或 (3,) - 每个掩码的质量分数
# logits: (1, 256, 256) - 原始logits
```

#### 3. DeAOT 掩码格式

```python
# DeAOT 输入: 整数掩码
deaot_mask = np.array([
    [0, 1, 1, 2, 2],  # 行1
    [0, 1, 1, 2, 2],  # 行2
])
# 0 = 背景
# 1 = 对象1
# 2 = 对象2

# DeAOT 输出: 相同格式的整数掩码
pred_mask = deaot.track(frame)
# shape: (H, W), dtype: uint8
```

#### 4. SAM2 输出格式

```python
# SAM2 跟踪输出
results = {
    'obj_1': {
        'mask': np.array([[0, 1, 1], [0, 1, 1]]),  # (H, W)
        'confidence': 0.95,
        'bbox': [x1, y1, x2, y2]
    },
    'obj_2': {
        'mask': np.array([[1, 0, 0], [1, 0, 0]]),  # (H, W)
        'confidence': 0.90,
        'bbox': [x1, y1, x2, y2]
    }
}
```

---

## 🔀 格式转换

### SAM 掩码 → DeAOT 掩码

```python
def merge_masks(sam_masks: np.ndarray) -> np.ndarray:
    """
    将SAM的多个二值掩码合并为DeAOT的整数掩码

    Args:
        sam_masks: (N, H, W) bool array

    Returns:
        deaot_mask: (H, W) uint8 array
    """
    n, h, w = sam_masks.shape
    merged = np.zeros((h, w), dtype=np.uint8)

    for idx, mask in enumerate(sam_masks, start=1):
        # 避免覆盖已有对象
        merged[mask & (merged == 0)] = idx

    return merged

# 使用示例
sam_masks = segmentor.segment_from_boxes(frame, boxes)
# sam_masks shape: (2, 720, 1280) - 2个对象
deaot_mask = merge_masks(sam_masks)
# deaot_mask shape: (720, 1280) - 值为 0, 1, 2
```

### DeAOT 掩码 → Detections

```python
def mask_to_detections(mask: np.ndarray) -> sv.Detections:
    """
    将DeAOT掩码转换为Detections对象

    Args:
        mask: (H, W) uint8 array

    Returns:
        Detections对象
    """
    object_ids = np.unique(mask)[1:]  # 跳过背景0
    boxes = []
    masks = []
    tracker_ids = []

    for obj_id in object_ids:
        obj_mask = (mask == obj_id).astype(np.uint8)

        # 提取边界框
        y_indices, x_indices = np.where(obj_mask > 0)
        if len(y_indices) > 0:
            x1, y1 = x_indices.min(), y_indices.min()
            x2, y2 = x_indices.max(), y_indices.max()
            boxes.append([x1, y1, x2, y2])
            masks.append(obj_mask)
            tracker_ids.append(int(obj_id))

    return sv.Detections(
        xyxy=np.array(boxes),
        mask=np.array(masks),
        tracker_id=np.array(tracker_ids)
    )
```

---

## 🎨 完整示例代码

### 示例 1: 端到端视频处理

```python
"""
完整的视频处理流程
检测 → 分割 → 跟踪 → 可视化
"""

import cv2
import numpy as np
from services.detection_service import DetectionService
from services.segmentation_service import SegmentationService
from services.tracking_service import TrackingService
from visualization import draw_detections, draw_masks

# ============================================================================
# 1. 初始化服务
# ============================================================================
detector = DetectionService({
    'type': 'owlv2',
    'owlv2': {
        'model_name': 'google/owlv2-base-patch16',
        'device': 'cuda',
        'threshold': 0.1
    }
})

segmentor = SegmentationService({
    'enabled': True,
    'provider': 'sam',
    'sam': {
        'model_type': 'vit_h',
        'checkpoint_path': 'data/checkpoints/sam_vit_h.pth',
        'device': 'cuda'
    }
})

tracker = TrackingService({
    'type': 'deaot',
    'checkpoint_path': 'data/checkpoints/R50_DeAOTL.pth',
    'device': 'cuda',
    'long_term_mem_gap': 5,
    'max_len_long_term': 9999
}, segmentor)

# ============================================================================
# 2. 打开视频
# ============================================================================
video_path = 'input_video.mp4'
cap = cv2.VideoCapture(video_path)

# 输出视频
fourcc = cv2.VideoWriter_fourcc(*'mp4v')
out = cv2.VideoWriter(
    'output_video.mp4',
    fourcc,
    30.0,
    (1920, 1080)
)

# ============================================================================
# 3. 处理每一帧
# ============================================================================
frame_count = 0
text_prompt = "person"

while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    frame_count += 1
    print(f"处理帧 {frame_count}")

    # 步骤 1: 检测
    detections = detector.detect(frame, text_prompt)
    print(f"  检测到 {len(detections)} 个对象")

    if len(detections) > 0:
        # 步骤 2: 分割
        if segmentor.is_available():
            masks = segmentor.segment_from_boxes(frame, detections.xyxy)
            detections.mask = masks
            print(f"  分割完成")

        # 步骤 3: 跟踪
        tracked = tracker.track(frame, detections)
        print(f"  跟踪 {len(tracked)} 个对象")

        # 可视化
        frame_viz = draw_detections(frame, tracked)
        if tracked.mask is not None:
            frame_viz = draw_masks(frame_viz, tracked.mask, tracked.tracker_id)

        # 写入输出
        out.write(frame_viz)

        # 显示
        cv2.imshow('Tracking', frame_viz)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

# ============================================================================
# 4. 清理
# ============================================================================
cap.release()
out.release()
cv2.destroyAllWindows()
```

### 示例 2: 交互式初始化

```python
"""
交互式跟踪初始化
用户点击 → SAM分割 → DeAOT跟踪
"""

import cv2
import numpy as np
from services.segmentation_service import SegmentationService
from models.tracking.deaot_tracker import DeAOTTracker
from models.tracking.sam_deaot_integrator import SAMDeAOTIntegrator

# ============================================================================
# 1. 初始化
# ============================================================================
segmentor = SegmentationService(config['segmentation'])
deaot = DeAOTTracker(config['tracker'])
integrator = SAMDeAOTIntegrator(segmentor, deaot)

# ============================================================================
# 2. 加载第一帧
# ============================================================================
cap = cv2.VideoCapture('video.mp4')
ret, first_frame = cap.read()

# ============================================================================
# 3. 收集用户点击
# ============================================================================
points = []
labels = []

def mouse_callback(event, x, y, flags, param):
    if event == cv2.EVENT_LBUTTONDOWN:
        # 左键: 前景点
        points.append([x, y])
        labels.append(1)
        cv2.circle(first_frame, (x, y), 5, (0, 255, 0), -1)
        cv2.imshow('First Frame', first_frame)
    elif event == cv2.EVENT_RBUTTONDOWN:
        # 右键: 背景点
        points.append([x, y])
        labels.append(0)
        cv2.circle(first_frame, (x, y), 5, (0, 0, 255), -1)
        cv2.imshow('First Frame', first_frame)

cv2.namedWindow('First Frame')
cv2.setMouseCallback('First Frame', mouse_callback)
cv2.imshow('First Frame', first_frame)

print("请点击对象标记...")
print("左键: 前景 (绿色)")
print("右键: 背景 (红色)")
print("按 'Enter' 完成标记")
cv2.waitKey(0)

# ============================================================================
# 4. 初始化跟踪
# ============================================================================
prompts = {
    'type': 'point',
    'data': {
        'coords': np.array(points),
        'labels': np.array(labels)
    }
}

initial_mask = integrator.initialize_from_prompts(first_frame, prompts)
print(f"初始化完成，跟踪 {len(np.unique(initial_mask))-1} 个对象")

# 显示初始掩码
mask_viz = visualize_mask(first_frame, initial_mask)
cv2.imshow('Initial Mask', mask_viz)
cv2.waitKey(1000)

# ============================================================================
# 5. 持续跟踪
# ============================================================================
while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    # DeAOT跟踪
    pred_mask = deaot.track(frame)

    # 可视化
    mask_viz = visualize_mask(frame, pred_mask)
    cv2.imshow('Tracking', mask_viz)

    if cv2.waitKey(30) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
```

---

## 📝 总结

### 核心流程

1. **检测** (DetectionService)

   - 输入: Frame + Text Prompt
   - 输出: Boxes + Scores
   - 模型: OWLv2 / GroundingDINO

2. **分割** (SegmentationService)

   - 输入: Frame + Prompts (点/框/文本)
   - 输出: Masks
   - 模型: SAM / SAM2

3. **跟踪** (TrackingService)
   - 输入: Frame + Detections (可含 Masks)
   - 输出: Tracked Objects (ID + Boxes + Masks)
   - 模型: ByteTrack / DeAOT / SAM2

### 三种跟踪模式

| 模式         | 检测 | 分割    | 跟踪      | 适用场景 |
| ------------ | ---- | ------- | --------- | -------- |
| **快速模式** | ✅   | ❌      | ByteTrack | 实时监控 |
| **精确模式** | ✅   | ✅ SAM  | DeAOT     | 视频编辑 |
| **交互模式** | ❌   | ✅ SAM2 | SAM2      | 数据标注 |

### 支持的提示方式

| 提示类型     | SAM | DeAOT | SAM2 | 说明           |
| ------------ | --- | ----- | ---- | -------------- |
| **点提示**   | ✅  | ✅    | ✅   | 用户点击       |
| **框提示**   | ✅  | ✅    | ✅   | 用户拖拽       |
| **文本提示** | ✅  | ✅    | ✅   | 需要检测器     |
| **自动**     | ✅  | ✅    | ❌   | SAM Everything |

---

**文档完成日期**: 2025-11-07  
**版本**: 1.0.0  
**状态**: ✅ 完整实现
