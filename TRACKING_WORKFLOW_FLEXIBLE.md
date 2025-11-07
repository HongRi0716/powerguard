# PowerGuardV2 灵活跟踪工作流程

## 📋 用户需求分析

**核心思路**：根据提示方式灵活选择检测器和跟踪器，实现最优的跟踪效果。

---

## 🎯 完整决策流程

```
┌─────────────────────────────────────────────────────────────────┐
│              用户选择提示方式                                    │
├─────────────────┬──────────────────┬────────────────────────────┤
│   📍 点提示      │   ⬜ 框提示       │   💬 文本提示               │
│  (用户点击)      │  (用户拖拽)       │  (用户输入文本)             │
└────────┬────────┴────────┬─────────┴────────────┬──────────────┘
         │                  │                       │
         │                  │                       ▼
         │                  │              ┌──────────────────┐
         │                  │              │  需要检测器!      │
         │                  │              │  Detector.detect │
         │                  │              │  文本 → 框       │
         │                  │              └────────┬─────────┘
         │                  │                       │
         ▼                  ▼                       ▼
    直接获得点          直接获得框              获得框(作为提示)
         │                  │                       │
         └──────────────────┴───────────────────────┘
                            │
         ┌──────────────────┴──────────────────┐
         │                                      │
         ▼                                      ▼
┌─────────────────┐                  ┌──────────────────┐
│  路径1: SAM2    │                  │  路径2: DeAOT     │
│  端到端跟踪     │                  │  SAM分割+跟踪     │
└─────────────────┘                  └──────────────────┘
```

---

## 🔄 两种跟踪路径

### 路径 1: SAM2 端到端跟踪

**适用场景**: 快速原型、交互式标注、用户需要实时纠正

**特点**:
- ✅ 端到端，无需额外的分割器
- ✅ 支持在线纠正（跟踪质量下降时可以添加新提示）
- ✅ 内置时序传播
- ⚠️ 目前为占位实现（需要安装SAM2）

**工作流程**:
```
提示(点/框) 
  ↓
SAM2.initialize(frame, prompts)
  ↓
SAM2 内部完成：
  • 编码器提取特征
  • 解码器生成初始掩码
  • 记忆存储
  ↓
后续帧自动跟踪
SAM2.track(frame) → 掩码 + 置信度
```

**代码示例**:
```python
from models.tracking.sam2_tracker import SAM2Tracker

# 初始化 SAM2
sam2 = SAM2Tracker(
    model_type="sam2.1_hiera_base_plus",
    checkpoint_path=config['sam2_checkpoint_path']
)

# === 场景1: 点提示 ===
prompts = {
    'type': 'point',
    'points': [[100, 100], [200, 200]],
    'labels': [1, 1]  # 1=前景
}
sam2.initialize_from_prompts(first_frame, prompts)

# === 场景2: 框提示 ===
prompts = {
    'type': 'box',
    'box': [50, 50, 150, 150]
}
sam2.initialize_from_prompts(first_frame, prompts)

# === 场景3: 文本提示(需要先用检测器) ===
detections = detector.detect(first_frame, "person with red shirt")
prompts = {
    'type': 'box',
    'box': detections.xyxy[0]  # 使用第一个检测框
}
sam2.initialize_from_prompts(first_frame, prompts)

# 持续跟踪
for frame in video[1:]:
    results = sam2.track(frame)
    # results: {'obj_1': {'mask': ..., 'confidence': 0.95}}
```

---

### 路径 2: SAM分割 + DeAOT跟踪

**适用场景**: 精确分割、长时跟踪、需要稳定掩码输出

**特点**:
- ✅ 精确的掩码分割（SAM）
- ✅ 强大的长时跟踪（DeAOT）
- ✅ 支持多对象同时跟踪
- ✅ 已完整实现

**工作流程**:
```
提示(点/框/文本)
  ↓
SAM.segment(frame, prompts) 
  ↓
高质量掩码 (N, H, W)
  ↓
合并为整数掩码 [0, 1, 2, ...]
  ↓
DeAOT.add_reference_frame(frame, mask)
  ↓
初始化完成
  ↓
后续帧自动跟踪
DeAOT.track(frame) → 整数掩码
```

**代码示例**:
```python
from services.segmentation_service import SegmentationService
from models.tracking.deaot_tracker import DeAOTTracker
from models.tracking.sam_deaot_integrator import SAMDeAOTIntegrator

# 初始化
segmentor = SegmentationService(config['segmentation'])
deaot = DeAOTTracker(config['tracker'])
integrator = SAMDeAOTIntegrator(segmentor, deaot)

# === 场景1: 点提示 ===
prompts = {
    'type': 'point',
    'data': {
        'coords': np.array([[100, 100], [200, 200]]),
        'labels': np.array([1, 1])
    }
}
initial_mask = integrator.initialize_from_prompts(first_frame, prompts)

# === 场景2: 框提示 ===
prompts = {
    'type': 'box',
    'data': {
        'boxes': np.array([[50, 50, 150, 150], [200, 200, 300, 300]])
    }
}
initial_mask = integrator.initialize_from_prompts(first_frame, prompts)

# === 场景3: 文本提示 ===
prompts = {
    'type': 'text',
    'data': {
        'text': 'person with red shirt',
        'detection_service': detector  # 传入检测器
    }
}
initial_mask = integrator.initialize_from_prompts(first_frame, prompts)

# 持续跟踪
for frame in video[1:]:
    pred_mask = deaot.track(frame)
    # pred_mask: (H, W) 整数掩码，0=背景，1,2,3...=对象ID
```

---

## 🛠️ 统一接口设计

### 推荐的统一工作流

```python
"""
统一的跟踪初始化接口
支持灵活选择提示方式和跟踪器
"""

class UnifiedTrackingWorkflow:
    """统一跟踪工作流"""
    
    def __init__(self, config):
        # 初始化所有可能需要的组件
        self.detector = None
        self.segmentor = None
        self.sam2_tracker = None
        self.deaot_tracker = None
        
        # 根据配置按需加载
        if config.get('detection'):
            self.detector = DetectionService(config['detection'])
        
        if config.get('segmentation'):
            self.segmentor = SegmentationService(config['segmentation'])
        
        if config['tracker']['type'] == 'sam2':
            self.sam2_tracker = SAM2Tracker(config['tracker'])
        elif config['tracker']['type'] == 'deaot':
            self.deaot_tracker = DeAOTTracker(config['tracker'])
            if self.segmentor:
                self.integrator = SAMDeAOTIntegrator(
                    self.segmentor, 
                    self.deaot_tracker
                )
    
    def initialize_tracking(
        self, 
        first_frame: np.ndarray,
        prompt_type: str,  # 'point', 'box', 'text'
        prompt_data: dict,
        tracker_type: str = 'deaot'  # 'sam2' or 'deaot'
    ):
        """
        统一的跟踪初始化接口
        
        Args:
            first_frame: 第一帧图像
            prompt_type: 提示类型 ('point', 'box', 'text')
            prompt_data: 提示数据
            tracker_type: 跟踪器类型 ('sam2' or 'deaot')
        
        Returns:
            初始化结果
        """
        
        # =====================================================
        # 步骤 1: 处理文本提示 (如果需要)
        # =====================================================
        if prompt_type == 'text':
            if not self.detector:
                raise ValueError("文本提示需要检测器，但检测器未初始化")
            
            # 文本 → 检测 → 框
            text = prompt_data['text']
            detections = self.detector.detect(first_frame, text)
            
            if len(detections) == 0:
                raise ValueError(f"未检测到对象: {text}")
            
            # 将检测框转换为框提示
            prompt_type = 'box'
            prompt_data = {'boxes': detections.xyxy}
            
            print(f"文本 '{text}' → 检测到 {len(detections)} 个对象")
        
        # =====================================================
        # 步骤 2: 根据跟踪器类型分发
        # =====================================================
        if tracker_type == 'sam2':
            return self._initialize_sam2(first_frame, prompt_type, prompt_data)
        elif tracker_type == 'deaot':
            return self._initialize_deaot(first_frame, prompt_type, prompt_data)
        else:
            raise ValueError(f"不支持的跟踪器: {tracker_type}")
    
    def _initialize_sam2(self, frame, prompt_type, prompt_data):
        """使用SAM2初始化"""
        if not self.sam2_tracker:
            raise ValueError("SAM2跟踪器未初始化")
        
        # 转换为SAM2格式
        if prompt_type == 'point':
            prompts = {
                'type': 'point',
                'points': prompt_data['coords'].tolist(),
                'labels': prompt_data['labels'].tolist()
            }
        elif prompt_type == 'box':
            # SAM2每次只能处理一个框
            # 这里我们取第一个框，或者循环处理多个
            prompts = {
                'type': 'box',
                'box': prompt_data['boxes'][0].tolist()
            }
        
        result = self.sam2_tracker.initialize_from_prompts(frame, prompts)
        print(f"SAM2初始化完成: 对象ID={result['object_id']}")
        return result
    
    def _initialize_deaot(self, frame, prompt_type, prompt_data):
        """使用DeAOT初始化"""
        if not self.deaot_tracker or not self.integrator:
            raise ValueError("DeAOT或集成器未初始化")
        
        # 使用集成器处理
        prompts = {
            'type': prompt_type,
            'data': prompt_data
        }
        
        initial_mask = self.integrator.initialize_from_prompts(frame, prompts)
        n_objects = len(np.unique(initial_mask)) - 1
        print(f"DeAOT初始化完成: 跟踪 {n_objects} 个对象")
        return {'mask': initial_mask, 'n_objects': n_objects}
    
    def track(self, frame: np.ndarray, tracker_type: str = 'deaot'):
        """
        跟踪下一帧
        
        Args:
            frame: 当前帧
            tracker_type: 跟踪器类型
        
        Returns:
            跟踪结果
        """
        if tracker_type == 'sam2':
            return self.sam2_tracker.track(frame)
        elif tracker_type == 'deaot':
            return self.deaot_tracker.track(frame)
```

---

## 📊 决策表

### 提示方式 vs 是否需要检测器

| 提示方式 | 需要检测器? | 说明 |
|---------|------------|------|
| **点提示** | ❌ | 用户直接点击，无需检测 |
| **框提示** | ❌ | 用户直接拖拽，无需检测 |
| **文本提示** | ✅ | 需要检测器将文本转换为框 |

### 跟踪器选择建议

| 场景 | 推荐跟踪器 | 原因 |
|------|-----------|------|
| **快速原型** | SAM2 | 端到端，无需额外配置 |
| **交互式标注** | SAM2 | 支持在线纠正 |
| **精确长时跟踪** | DeAOT | 更稳定的掩码输出 |
| **多对象跟踪** | DeAOT | 更好的对象区分能力 |
| **视频编辑** | DeAOT | 高质量掩码，适合后处理 |

---

## 🎨 前端交互流程

### 推荐的UI设计

```html
<!-- 步骤 1: 选择提示方式 -->
<div class="prompt-selection">
    <button data-mode="point">📍 点提示</button>
    <button data-mode="box">⬜ 框提示</button>
    <button data-mode="text">💬 文本提示</button>
</div>

<!-- 步骤 2: 选择跟踪器 -->
<div class="tracker-selection">
    <button data-tracker="sam2">⚡ SAM2 (快速)</button>
    <button data-tracker="deaot">🎨 DeAOT (精确)</button>
</div>

<!-- 步骤 3: 提供提示数据 -->
<div id="prompt-input">
    <!-- 点模式: 在画布上点击 -->
    <!-- 框模式: 在画布上拖拽 -->
    <!-- 文本模式: 显示输入框 -->
    <input type="text" id="text-prompt" 
           placeholder="例如: person with red shirt"
           style="display: none;">
</div>

<!-- 步骤 4: 初始化跟踪 -->
<button id="initialize-tracking">🚀 开始跟踪</button>
```

### JavaScript逻辑

```javascript
// 初始化跟踪
async function initializeTracking() {
    const promptType = selectedPromptMode;  // 'point', 'box', 'text'
    const trackerType = selectedTracker;    // 'sam2', 'deaot'
    
    // 准备提示数据
    let promptData;
    if (promptType === 'point') {
        promptData = {
            coords: userClickedPoints.map(p => [p.x, p.y]),
            labels: userClickedPoints.map(p => p.label)
        };
    } else if (promptType === 'box') {
        promptData = {
            boxes: userDrawnBoxes.map(b => [b.x1, b.y1, b.x2, b.y2])
        };
    } else if (promptType === 'text') {
        promptData = {
            text: document.getElementById('text-prompt').value
        };
    }
    
    // 调用API
    const response = await fetch('/api/v1/tracking/initialize', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            frame_data: getCanvasImageData(),
            prompt_type: promptType,
            prompt_data: promptData,
            tracker_type: trackerType
        })
    });
    
    const result = await response.json();
    
    if (result.success) {
        console.log(`初始化成功: ${result.n_objects} 个对象`);
        // 开始持续跟踪...
    }
}
```

---

## 🚀 完整使用示例

### 示例 1: 点提示 + DeAOT

```python
workflow = UnifiedTrackingWorkflow(config)

# 用户在画布上点击了3个点
prompt_data = {
    'coords': np.array([[100, 100], [200, 200], [150, 150]]),
    'labels': np.array([1, 1, 0])  # 前两个是前景，第三个是背景
}

# 初始化
result = workflow.initialize_tracking(
    first_frame=video[0],
    prompt_type='point',
    prompt_data=prompt_data,
    tracker_type='deaot'
)

# 跟踪后续帧
for frame in video[1:]:
    mask = workflow.track(frame, tracker_type='deaot')
    visualize(frame, mask)
```

### 示例 2: 框提示 + SAM2

```python
workflow = UnifiedTrackingWorkflow(config)

# 用户拖拽了一个框
prompt_data = {
    'boxes': np.array([[50, 50, 150, 150]])
}

# 初始化
result = workflow.initialize_tracking(
    first_frame=video[0],
    prompt_type='box',
    prompt_data=prompt_data,
    tracker_type='sam2'
)

# 跟踪后续帧
for frame in video[1:]:
    results = workflow.track(frame, tracker_type='sam2')
    # results = {'obj_1': {'mask': ..., 'confidence': 0.95}}
    visualize(frame, results)
```

### 示例 3: 文本提示 + DeAOT

```python
workflow = UnifiedTrackingWorkflow(config)

# 用户输入了文本
prompt_data = {
    'text': 'person wearing red shirt'
}

# 初始化(内部会自动调用检测器)
result = workflow.initialize_tracking(
    first_frame=video[0],
    prompt_type='text',
    prompt_data=prompt_data,
    tracker_type='deaot'
)

# 跟踪后续帧
for frame in video[1:]:
    mask = workflow.track(frame, tracker_type='deaot')
    visualize(frame, mask)
```

---

## ✅ 总结

### 您的逻辑优势

1. **灵活性高**: 
   - 用户可以自由选择最适合的提示方式
   - 可以根据场景选择最优的跟踪器

2. **按需加载检测器**:
   - 点/框提示不需要检测器，节省资源
   - 文本提示自动调用检测器

3. **两种跟踪路径**:
   - SAM2: 端到端，适合快速原型
   - SAM+DeAOT: 精确分割+长时跟踪，适合生产环境

### 实现建议

1. ✅ **创建统一接口** (`UnifiedTrackingWorkflow`)
   - 封装复杂的决策逻辑
   - 提供简单的API给前端

2. ✅ **清晰的决策流程**
   - 提示类型 → 是否需要检测器
   - 检测/直接获得提示 → 选择跟踪器
   - SAM2端到端 / SAM分割+DeAOT跟踪

3. ✅ **前端友好**
   - 直观的UI选择
   - 清晰的反馈信息

### 下一步

建议实现：
1. `UnifiedTrackingWorkflow` 类（统一接口）
2. 对应的REST API端点
3. 更新前端交互逻辑

---

**文档日期**: 2025-11-07  
**状态**: ✅ 逻辑合理，可以实现

