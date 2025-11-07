# 跟踪器工作流程对比

## 📋 概述

本文档详细对比 **ByteTrack**、**DeAOT**、**SAM2** 三种跟踪器的工作流程、适用场景和集成方式。

**创建日期**: 2025-11-07

---

## 🎯 三种跟踪器概览

| 特性 | ByteTrack | DeAOT | SAM2 |
|------|-----------|-------|------|
| **类型** | 多目标跟踪 | 视频对象分割跟踪 | 视频分割跟踪 |
| **输入** | 检测框 | 掩码 + 检测框 | 点/框提示 |
| **输出** | 跟踪ID + 框 | 跟踪ID + 掩码 | 跟踪ID + 掩码 |
| **速度** | 🚀 最快 | 🐢 中等 | 🐌 较慢 |
| **精度** | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐ |
| **初始化** | 自动 | 需要参考帧 | 需要提示 |
| **依赖** | 检测器 | 检测器 + 分割器 | 内置分割 |

---

## 🔄 工作流程详解

### 1. ByteTrack 工作流程

#### 核心思想
基于**卡尔曼滤波**和**匈牙利算法**的实时多目标跟踪

#### 完整流程图

```
┌──────────────────────────────────────────┐
│           第 t 帧输入                     │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 1: 目标检测                         │
│  - 输入: 当前帧图像                       │
│  - 输出: 检测框 + 置信度                  │
│    [x1, y1, x2, y2, conf, class_id]      │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 2: 检测框分层                       │
│  - 高置信度: conf > 0.5                   │
│  - 低置信度: 0.1 < conf < 0.5            │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 3: 预测当前帧跟踪位置               │
│  - 使用卡尔曼滤波预测                     │
│  - 基于上一帧的速度和位置                 │
│    predicted_boxes = kalman.predict()    │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 4: 第一次匹配（高置信度）            │
│  - 计算 IoU 距离矩阵                      │
│  - 匈牙利算法匹配                         │
│  - 阈值: IoU > 0.8                        │
│                                           │
│  [预测框] ←→ [高置信度检测框]            │
│    Track1  →  Det1  ✓ 匹配              │
│    Track2  →  Det3  ✓ 匹配              │
│    Track3  →   ?    ✗ 未匹配            │
│               Det2  ✗ 未匹配            │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 5: 第二次匹配（低置信度）            │
│  - 未匹配的跟踪 + 低置信度检测            │
│  - 再次计算 IoU 并匹配                    │
│  - 阈值: IoU > 0.5                        │
│                                           │
│  [未匹配Track] ←→ [低置信度检测框]       │
│    Track3  →  Det4  ✓ 匹配              │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 6: 轨迹管理                         │
│  - 匹配成功: 更新跟踪状态                 │
│  - 新检测框: 创建新轨迹                   │
│  - 未匹配轨迹: lost_count++               │
│  - lost_count > 30: 删除轨迹             │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  输出: 跟踪结果                           │
│  [x1, y1, x2, y2, track_id, class_id]   │
└──────────────────────────────────────────┘
```

#### 代码示例

```python
from supervision import ByteTrack

# 初始化 ByteTrack
tracker = ByteTrack(
    track_activation_threshold=0.25,  # 激活新轨迹的阈值
    lost_track_buffer=30,             # 丢失轨迹的缓冲帧数
    minimum_matching_threshold=0.8,   # 匹配阈值
    frame_rate=30                     # 视频帧率
)

# 处理视频流
for frame in video:
    # 步骤 1: 检测
    detections = detector.detect(frame, "person, car")
    # detections.xyxy: [[x1,y1,x2,y2], ...]
    # detections.confidence: [0.9, 0.7, ...]
    # detections.class_id: [0, 1, ...]
    
    # 步骤 2-6: 跟踪（自动完成）
    tracked = tracker.update_with_detections(detections)
    
    # 输出: 每个检测带有 tracker_id
    for i, track_id in enumerate(tracked.tracker_id):
        box = tracked.xyxy[i]
        print(f"Object {track_id} at {box}")
```

#### 优势与限制

**✅ 优势**:
- 🚀 **极快**: 实时处理 (>30 FPS)
- 🎯 **鲁棒**: 处理遮挡、快速移动
- 🔧 **简单**: 无需初始化，即插即用
- 📦 **轻量**: 内存占用小

**❌ 限制**:
- 📏 **仅边界框**: 无像素级掩码
- 🎨 **无语义**: 不理解对象形状
- 🌊 **漂移**: 长时间跟踪可能ID切换

---

### 2. DeAOT 工作流程

#### 核心思想
基于**Transformer**的视频对象分割，维护长期和短期记忆

#### 完整流程图

```
┌──────────────────────────────────────────┐
│          第 0 帧 (参考帧)                 │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 1: 获取初始掩码                     │
│  方式 1: SAM 分割                         │
│    - 检测器 → 边界框                      │
│    - SAM(frame, boxes) → 掩码             │
│  方式 2: 手动标注                         │
│    - 用户点击/框选                        │
│    - SAM(frame, points/box) → 掩码        │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 2: 掩码格式转换                     │
│  SAM 输出 → DeAOT 输入                    │
│  [mask1, mask2] → merged_mask             │
│                                           │
│  mask1:     mask2:     merged:            │
│  [0 1 1]    [1 0 0]    [2 1 1]           │
│  [0 1 1]    [1 0 0]    [2 1 1]           │
│  (二值)     (二值)     (整数)            │
│  对象1      对象2      0=背景            │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 3: 编码参考帧                       │
│  - 特征提取: CNN backbone                 │
│  - 存储到记忆库                           │
│    memory = {                             │
│      'frame_0': {                         │
│        'features': encoder(frame),        │
│        'mask': merged_mask,               │
│        'objects': [1, 2]                  │
│      }                                    │
│    }                                      │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│          第 t 帧 (查询帧)                 │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 4: 编码当前帧                       │
│  query_features = encoder(frame_t)        │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 5: 记忆匹配 (Transformer)           │
│  - Query: 当前帧特征                      │
│  - Key/Value: 记忆库特征                  │
│  - 注意力机制: 找相似区域                 │
│                                           │
│  Attention(Q, K, V) = softmax(QK^T/√d)V  │
│                                           │
│  记忆库:                                  │
│  ┌─────────────────────────────┐         │
│  │ Frame 0 (参考帧)             │         │
│  │ Frame t-10 (长期记忆)        │ ←─┐    │
│  │ Frame t-1  (短期记忆)        │   │    │
│  └─────────────────────────────┘   │    │
│                  ↓                  │    │
│         [匹配当前帧特征]            │    │
│                  ↓                  │    │
│            融合上下文               │    │
└──────────────┬───────────────────┬─┘    │
               │                   │      │
               ▼                   └──────┘
┌──────────────────────────────────────────┐
│  步骤 6: 解码生成掩码                     │
│  - Decoder: 上采样特征                    │
│  - 输出: 每个对象的掩码                   │
│    pred_mask = decoder(matched_features)  │
│                                           │
│  输出格式 (H x W):                        │
│  [0 1 1 2 2]  # 0=背景, 1=对象1, 2=对象2 │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 7: 更新记忆库 (可选)                │
│  - 每 N 帧添加到长期记忆                  │
│  - 保持记忆库大小限制                     │
│  if frame_count % long_term_gap == 0:     │
│      memory.add(frame_t, pred_mask)       │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  输出: 掩码 + 跟踪ID                      │
│  [mask_per_object, track_ids]            │
└──────────────────────────────────────────┘
```

#### 代码示例

```python
from models.tracking.deaot_tracker import DeAOTTracker
from models.tracking.sam_deaot_integrator import SAMDeAOTIntegrator

# ========================================
# 方式 1: 使用检测器初始化
# ========================================

# 初始化 DeAOT
deaot = DeAOTTracker(
    checkpoint_path="data/checkpoints/R50_DeAOTL_PRE_YTB_DAV.pth",
    device="cuda",
    long_term_mem_gap=5,    # 每5帧添加到长期记忆
    max_len_long_term=9999  # 长期记忆最大帧数
)

# 处理第一帧
first_frame = video[0]

# 步骤 1: 检测 + 分割
detections = detector.detect(first_frame, "person")
masks = segmentor.segment_from_boxes(first_frame, detections.xyxy)

# 步骤 2-3: 初始化 DeAOT
# 合并掩码为整数格式
merged_mask = merge_masks(masks)  # (H, W) 整数矩阵
deaot.add_reference_frame(
    frame=first_frame,
    mask=merged_mask,
    obj_num=len(detections),
    frame_step=0
)

# 处理后续帧
for t, frame in enumerate(video[1:], start=1):
    # 步骤 4-6: 跟踪
    pred_mask = deaot.track(frame)
    
    # 步骤 7: 可选更新记忆
    if t % 5 == 0:
        deaot.update_memory(pred_mask)
    
    # 从掩码提取边界框
    for obj_id in np.unique(pred_mask)[1:]:  # 跳过背景0
        obj_mask = (pred_mask == obj_id)
        box = mask_to_box(obj_mask)
        print(f"Object {obj_id} at {box}")

# ========================================
# 方式 2: 使用 SAM 提示初始化
# ========================================

integrator = SAMDeAOTIntegrator(segmentor, deaot)

# 用户点击初始化
prompts = {
    'type': 'point',
    'data': {
        'coords': [[100, 100], [200, 200]],  # 用户点击的点
        'labels': [1, 1]  # 1=前景, 0=背景
    }
}

# 自动完成: SAM分割 → 格式转换 → DeAOT初始化
mask = integrator.initialize_from_prompts(first_frame, prompts)

# 后续帧跟踪
for frame in video[1:]:
    pred_mask = deaot.track(frame)
```

#### 记忆机制详解

```python
# DeAOT 记忆管理
memory = {
    'long_term': [
        {'frame': 0, 'features': ..., 'mask': ...},    # 参考帧
        {'frame': 5, 'features': ..., 'mask': ...},    # 每5帧
        {'frame': 10, 'features': ..., 'mask': ...},
    ],
    'short_term': [
        {'frame': 48, 'features': ..., 'mask': ...},   # 最近3帧
        {'frame': 49, 'features': ..., 'mask': ...},
    ]
}

# 当前帧查询
current_frame = 50
query = encode(frame_50)

# 匹配所有记忆
for mem in memory['long_term'] + memory['short_term']:
    attention_score = similarity(query, mem['features'])
    weighted_features += attention_score * mem['features']

# 生成掩码
pred_mask = decode(weighted_features)
```

#### 优势与限制

**✅ 优势**:
- 🎯 **精确掩码**: 像素级分割
- 🧠 **记忆机制**: 处理长期遮挡
- 🎨 **形状理解**: 捕捉对象形变
- 📊 **多对象**: 同时跟踪多个目标

**❌ 限制**:
- 🐌 **速度慢**: ~5-10 FPS
- 💾 **内存大**: 需要 GPU
- 🔧 **复杂**: 需要初始掩码
- 📉 **新对象**: 需要重新初始化

---

### 3. SAM2 工作流程

#### 核心思想
**端到端**的视频分割跟踪，内置分割和跟踪能力

#### 完整流程图

```
┌──────────────────────────────────────────┐
│          第 0 帧 (初始帧)                 │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 1: 用户提示                         │
│  - 点提示: [[x, y], [x, y]]              │
│  - 框提示: [x1, y1, x2, y2]              │
│  - 文本提示: "person wearing red"        │
│    (需要配合文本编码器)                   │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 2: SAM2 图像编码器                  │
│  - 基于 ViT (Vision Transformer)         │
│  - 提取多尺度特征                         │
│    features = image_encoder(frame)        │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 3: 提示编码                         │
│  - 点提示 → 位置编码                      │
│  - 框提示 → 区域编码                      │
│  - 文本提示 → CLIP 编码                   │
│    prompt_embed = prompt_encoder(prompts) │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 4: 交叉注意力分割                   │
│  - Query: 提示编码                        │
│  - Key/Value: 图像特征                    │
│  - Mask Decoder 生成掩码                  │
│                                           │
│  mask = mask_decoder(                     │
│      image_features=features,             │
│      prompt_embed=prompt_embed            │
│  )                                        │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 5: 初始化跟踪状态                   │
│  - 存储对象特征                           │
│  - 存储掩码历史                           │
│  - 分配对象ID                             │
│    state = {                              │
│      'obj_1': {                           │
│        'mask_history': [mask_0],          │
│        'features': features_0,            │
│        'prompts': prompts                 │
│      }                                    │
│    }                                      │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│          第 t 帧 (后续帧)                 │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 6: 时序编码                         │
│  - SAM2 视频编码器                        │
│  - 考虑时间一致性                         │
│    video_features = video_encoder([       │
│      frame_0, frame_1, ..., frame_t       │
│    ])                                     │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 7: 记忆传播                         │
│  - 从前一帧传播特征                       │
│  - Transformer 时空注意力                 │
│                                           │
│  Memory Module:                           │
│  ┌─────────────────────────┐             │
│  │ Frame t-2: [features]   │             │
│  │ Frame t-1: [features]   │             │
│  │           ↓ propagate   │             │
│  │ Frame t:   [features]   │             │
│  └─────────────────────────┘             │
│                                           │
│  propagated = temporal_attention(         │
│      query=features_t,                    │
│      memory=[features_t-1, features_t-2]  │
│  )                                        │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 8: 掩码预测                         │
│  - 使用传播的特征                         │
│  - Mask Decoder 生成掩码                  │
│  - 自动处理遮挡和重现                     │
│    pred_mask = mask_decoder(              │
│        propagated_features,               │
│        previous_mask=state['obj_1']['mask']│
│    )                                      │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 9: 状态更新                         │
│  - 更新掩码历史                           │
│  - 更新记忆库                             │
│  - 质量评估 (IoU, stability)              │
│    state['obj_1']['mask_history'].append( │
│        pred_mask                          │
│    )                                      │
│    if quality_score < threshold:          │
│        # 触发纠正机制                     │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  步骤 10: (可选) 用户纠正                 │
│  - 检测跟踪质量下降                       │
│  - 请求新的提示                           │
│  - 重新初始化该对象                       │
└──────────────┬───────────────────────────┘
               │
               ▼
┌──────────────────────────────────────────┐
│  输出: 掩码 + 跟踪ID + 质量分数           │
│  {                                        │
│    'mask': (H, W),                        │
│    'track_id': 1,                         │
│    'confidence': 0.95                     │
│  }                                        │
└──────────────────────────────────────────┘
```

#### 代码示例

```python
from models.tracking.sam2_tracker import SAM2Tracker

# 初始化 SAM2
sam2 = SAM2Tracker(
    model_type="sam2.1_hiera_base_plus",
    checkpoint_path="data/checkpoints/sam2.1_hiera_base_plus.pt",
    device="cuda"
)

# ========================================
# 方式 1: 点提示初始化
# ========================================

first_frame = video[0]

# 用户点击
prompts = {
    'points': [[100, 100], [200, 200]],
    'labels': [1, 1],  # 1=前景
    'frame_idx': 0
}

# 步骤 1-5: 初始化
result = sam2.initialize_from_prompts(first_frame, prompts)
obj_id = result['object_id']
mask = result['mask']

# 步骤 6-9: 跟踪后续帧
for t, frame in enumerate(video[1:], start=1):
    results = sam2.track(frame)
    
    for obj_id, result in results.items():
        mask = result['mask']
        confidence = result['confidence']
        
        # 质量检查
        if confidence < 0.5:
            # 请求用户纠正
            new_prompts = request_user_correction(frame, mask)
            sam2.add_correction(frame_idx=t, prompts=new_prompts)

# ========================================
# 方式 2: 框提示初始化
# ========================================

prompts = {
    'boxes': [[50, 50, 150, 150], [200, 200, 300, 300]],
    'frame_idx': 0
}

sam2.initialize_from_prompts(first_frame, prompts)

# 批量处理
all_results = sam2.track_video(video)

# all_results 结构:
# {
#   0: {  # frame 0
#     'obj_1': {'mask': ..., 'confidence': 0.98},
#     'obj_2': {'mask': ..., 'confidence': 0.95}
#   },
#   1: {  # frame 1
#     'obj_1': {'mask': ..., 'confidence': 0.97},
#     'obj_2': {'mask': ..., 'confidence': 0.93}
#   },
#   ...
# }

# ========================================
# 方式 3: 交互式纠正
# ========================================

# 初始跟踪
sam2.initialize_from_prompts(first_frame, initial_prompts)

for t, frame in enumerate(video[1:], start=1):
    results = sam2.track(frame)
    
    # 检测到跟踪失败
    if results['obj_1']['confidence'] < 0.6:
        # 在第 t 帧添加纠正提示
        correction = {
            'points': [[150, 150]],  # 用户点击
            'labels': [1],
            'frame_idx': t
        }
        sam2.add_correction(frame, correction)
        
        # 从纠正帧重新跟踪
        results = sam2.track(frame, reset_from_frame=t)
```

#### SAM2 特色功能

```python
# 1. 多对象同时跟踪
prompts = {
    'points': [
        [[100, 100]],  # 对象1
        [[200, 200]],  # 对象2
        [[300, 300]]   # 对象3
    ],
    'labels': [[1], [1], [1]]
}

sam2.initialize_multi_objects(first_frame, prompts)

# 2. 处理遮挡
# SAM2 自动检测对象被遮挡
results = sam2.track(frame)
if results['obj_1']['occluded']:
    print("Object 1 is occluded, waiting for reappearance")

# 3. 交互式改进
# 在任意帧添加额外提示
sam2.add_positive_point(frame_idx=10, point=[150, 150])
sam2.add_negative_point(frame_idx=10, point=[50, 50])

# 4. 导出完整轨迹
trajectory = sam2.export_trajectory()
# {
#   'obj_1': [
#     {'frame': 0, 'mask': ..., 'box': [x1,y1,x2,y2]},
#     {'frame': 1, 'mask': ..., 'box': [x1,y1,x2,y2]},
#     ...
#   ]
# }
```

#### 优势与限制

**✅ 优势**:
- 🎯 **端到端**: 分割+跟踪一体化
- 🔄 **交互式**: 支持运行中纠正
- 🎨 **高质量**: 精确的掩码
- 🧠 **时空理解**: Transformer架构

**❌ 限制**:
- 🐌 **最慢**: ~2-5 FPS
- 💾 **显存大**: 需要高端GPU
- 🆕 **较新**: 生态不完善
- 🔧 **需提示**: 必须有初始提示

---

## 📊 性能对比

### 速度对比 (1080p 视频)

| 跟踪器 | FPS (GPU) | FPS (CPU) | 内存占用 |
|--------|-----------|-----------|----------|
| **ByteTrack** | 60-100 | 30-50 | ~500MB |
| **DeAOT** | 8-15 | 1-3 | ~4GB |
| **SAM2** | 3-8 | <1 | ~8GB |

### 精度对比 (DAVIS 2017 数据集)

| 跟踪器 | J (IoU) | F (Boundary) | 整体 J&F |
|--------|---------|--------------|----------|
| **ByteTrack** | - | - | - (不适用) |
| **DeAOT** | 84.2% | 86.1% | 85.1% |
| **SAM2** | 82.5% | 85.0% | 83.7% |

---

## 🎯 使用场景选择

### 场景 1: 实时多目标跟踪

**推荐**: **ByteTrack**

```yaml
# 配置
tracker:
  type: "bytetrack"
  track_activation_threshold: 0.25
  lost_track_buffer: 30
```

**适用**:
- 实时监控系统
- 行人计数
- 车辆跟踪
- 体育赛事分析

---

### 场景 2: 精确视频对象分割

**推荐**: **DeAOT**

```yaml
# 配置
segmentation:
  enabled: true
  provider: "sam"

tracker:
  type: "deaot"
  checkpoint_path: "..."
  long_term_mem_gap: 5
  resegment_interval: 10
```

**适用**:
- 视频编辑（抠像）
- 医学影像分析
- 机器人视觉
- 自动驾驶

---

### 场景 3: 交互式视频标注

**推荐**: **SAM2**

```yaml
# 配置
tracker:
  type: "sam2"
  model_type: "sam2.1_hiera_base_plus"
  checkpoint_path: "..."
```

**适用**:
- 数据集标注
- 视频后期制作
- AR/VR 应用
- 科研实验

---

## 🔧 集成建议

### 混合使用策略

#### 策略 1: ByteTrack + 按需 SAM 分割

```python
# 快速跟踪 + 精确分割
tracker = ByteTrack()
segmentor = SegmentationService(config)

for frame in video:
    # 实时跟踪
    detections = detector.detect(frame)
    tracked = tracker.update(detections)
    
    # 对感兴趣对象进行精确分割
    if need_precise_mask(tracked):
        masks = segmentor.segment_from_boxes(
            frame, 
            tracked.xyxy
        )
```

**优势**: 平衡速度和精度

---

#### 策略 2: SAM + DeAOT 级联

```python
# SAM 初始化 + DeAOT 跟踪
integrator = SAMDeAOTIntegrator(segmentor, deaot_tracker)

# 第一帧: SAM 分割
prompts = {'type': 'point', 'data': user_clicks}
mask = integrator.initialize_from_prompts(first_frame, prompts)

# 后续帧: DeAOT 跟踪
for frame in video[1:]:
    mask = deaot_tracker.track(frame)
    
    # 每 N 帧用 SAM 重新分割
    if frame_count % 30 == 0:
        refined_mask = segmentor.segment_from_boxes(
            frame, 
            mask_to_boxes(mask)
        )
        deaot_tracker.update_reference(frame, refined_mask)
```

**优势**: 长时间精确跟踪

---

## ✨ 总结

| 如果你需要... | 选择 | 理由 |
|---------------|------|------|
| **实时性能** | ByteTrack | 最快，适合生产环境 |
| **精确掩码** | DeAOT | 最佳掩码质量 |
| **交互体验** | SAM2 | 端到端，易纠正 |
| **平衡方案** | ByteTrack + SAM | 速度+精度兼顾 |
| **最佳质量** | SAM + DeAOT | 初始化+跟踪结合 |

---

**文档完成日期**: 2025-11-07  
**维护者**: PowerGuardV2 Team  
**版本**: 1.0

