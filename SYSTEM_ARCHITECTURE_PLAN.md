# PowerGuardV2 系统架构实现方案

## 📋 总体思路

**设计原则**: 模块化、可配置、可扩展

```
配置文件 → 服务层 → 模型层 → 核心逻辑
  ↓          ↓         ↓          ↓
灵活切换   统一接口   独立封装   标准流程
```

---

## 🏗️ 系统层次结构

### 第 1 层：配置层 (Configuration Layer)

**职责**: 统一管理所有模型和功能的配置

```
configs/
├── app_config.yaml          # 主配置文件
├── system_configs/
│   ├── zones.yaml          # 区域配置
│   └── alerts.yaml         # 告警配置
```

**设计思路**:

```yaml
# 核心配置结构
detection:
  type: "owlv2" | "groundingdino"  # 检测器选择

segmentation:
  enabled: true/false               # 是否启用分割
  provider: "sam" | "sam2"         # 分割器选择

tracker:
  type: "bytetrack" | "deaot" | "sam2"  # 跟踪器选择
  enable_sam_prompts: true/false        # 是否启用SAM提示
```

**关键点**:

- ✅ 每个模块独立配置
- ✅ 支持启用/禁用
- ✅ 支持多种实现切换

---

### 第 2 层：服务层 (Service Layer)

**职责**: 提供统一的业务接口，屏蔽底层模型差异

```
backend/services/
├── detection_service.py     # 检测服务
├── segmentation_service.py  # 分割服务 (NEW)
├── tracking_service.py      # 跟踪服务
├── face_service.py          # 人脸识别服务
└── integration_service.py   # 集成服务 (NEW)
```

#### 2.1 DetectionService

```python
class DetectionService:
    """统一的检测服务接口"""

    def __init__(self, config):
        self.detector_type = config.get('type', 'owlv2')
        self.detector = self._init_detector(config)

    def _init_detector(self, config):
        """根据配置初始化检测器"""
        if self.detector_type == 'owlv2':
            return OWLv2Model(config.get('owlv2', {}))
        elif self.detector_type == 'groundingdino':
            return GroundingDINOModel(config.get('groundingdino', {}))
        else:
            raise ValueError(f"未知检测器类型: {self.detector_type}")

    def detect(self, frame, prompts):
        """统一的检测接口

        Args:
            frame: 输入帧
            prompts: 检测提示 (文本/类别)

        Returns:
            Detections: supervision.Detections 对象
        """
        return self.detector.detect(frame, prompts)
```

**要点**:

- 统一返回 `supervision.Detections` 格式
- 支持多种检测器切换
- 处理异常和降级

#### 2.2 SegmentationService (新建)

```python
class SegmentationService:
    """统一的分割服务接口"""

    def __init__(self, config):
        self.enabled = config.get('enabled', False)
        self.provider = config.get('provider', 'sam')
        self.segmentor = self._init_segmentor(config)

    def _init_segmentor(self, config):
        """根据配置初始化分割器"""
        if not self.enabled:
            return None

        if self.provider == 'sam':
            from models.segmentation.sam.sam_model import SamModelWrapper
            sam_config = config.get('sam', {})
            return SamModelWrapper(**sam_config)
        elif self.provider == 'sam2':
            from models.segmentation.sam2_model import SAM2ModelWrapper
            sam2_config = config.get('sam2', {})
            return SAM2ModelWrapper(**sam2_config)
        else:
            raise ValueError(f"未知分割器类型: {self.provider}")

    def segment_from_points(self, frame, points, labels):
        """点提示分割"""
        if not self.enabled or not self.segmentor:
            return None

        predictor = self.segmentor.get_predictor()
        predictor.set_image(frame)
        masks, scores, _ = predictor.predict(
            point_coords=points,
            point_labels=labels,
            multimask_output=False
        )
        return masks

    def segment_from_boxes(self, frame, boxes):
        """框提示分割"""
        if not self.enabled or not self.segmentor:
            return None

        predictor = self.segmentor.get_predictor()
        predictor.set_image(frame)

        masks = []
        for box in boxes:
            mask, _, _ = predictor.predict(
                box=box,
                multimask_output=False
            )
            masks.append(mask[0])
        return np.array(masks)

    def segment_everything(self, frame):
        """自动分割所有对象"""
        if not self.enabled or not self.segmentor:
            return None

        generator = self.segmentor.get_automask_generator()
        masks = generator.generate(frame)
        return masks
```

**要点**:

- 支持三种分割模式：点、框、自动
- 可选启用/禁用
- 统一返回掩码格式

#### 2.3 TrackingService (增强)

```python
class TrackingService:
    """统一的跟踪服务接口"""

    def __init__(self, config, segmentation_service=None):
        self.tracker_type = config.get('type', 'bytetrack')
        self.enable_sam_prompts = config.get('enable_sam_prompts', False)
        self.resegment_interval = config.get('resegment_interval', 0)

        self.tracker = self._init_tracker(config)
        self.segmentation_service = segmentation_service

        # 集成器 (如果启用SAM提示)
        self.integrator = None
        if self.enable_sam_prompts and segmentation_service:
            from models.tracking.sam_deaot_integrator import SAMDeAOTIntegrator
            self.integrator = SAMDeAOTIntegrator(
                segmentation_service,
                self.tracker
            )

        self.frame_count = 0

    def _init_tracker(self, config):
        """根据配置初始化跟踪器"""
        if self.tracker_type == 'bytetrack':
            from supervision import ByteTrack
            return ByteTrack(
                track_activation_threshold=config.get('track_activation_threshold', 0.25),
                lost_track_buffer=config.get('lost_track_buffer', 30),
                minimum_matching_threshold=config.get('minimum_matching_threshold', 0.8),
                frame_rate=config.get('frame_rate', 30)
            )
        elif self.tracker_type == 'deaot':
            from models.tracking.deaot_tracker import DeAOTTracker
            return DeAOTTracker(
                checkpoint_path=config.get('checkpoint_path'),
                device=config.get('device', 'cuda'),
                long_term_mem_gap=config.get('long_term_mem_gap', 9999),
                max_len_long_term=config.get('max_len_long_term', 9999)
            )
        else:
            raise ValueError(f"未知跟踪器类型: {self.tracker_type}")

    def track(self, frame, detections):
        """执行跟踪

        Args:
            frame: 当前帧
            detections: 检测结果

        Returns:
            Detections: 带跟踪ID的检测结果
        """
        self.frame_count += 1

        # 基础跟踪
        if self.tracker_type == 'bytetrack':
            tracked = self.tracker.update_with_detections(detections)
        elif self.tracker_type == 'deaot':
            tracked = self.tracker.track(frame, detections)
        else:
            tracked = detections

        # 定期重新分割 (如果启用)
        if self.resegment_interval > 0 and \
           self.frame_count % self.resegment_interval == 0 and \
           self.segmentation_service:
            self._resegment_and_update(frame, tracked)

        return tracked

    def initialize_with_prompts(self, frame, prompts):
        """使用提示初始化跟踪"""
        if not self.integrator:
            raise ValueError("SAM提示功能未启用")

        return self.integrator.initialize_from_prompts(frame, prompts)

    def _resegment_and_update(self, frame, tracked_detections):
        """重新分割并更新跟踪"""
        # 使用当前跟踪的边界框进行精确分割
        if len(tracked_detections) > 0:
            boxes = tracked_detections.xyxy
            masks = self.segmentation_service.segment_from_boxes(frame, boxes)
            if masks is not None:
                # 更新检测结果的掩码
                tracked_detections.mask = masks
```

**要点**:

- 支持多种跟踪器
- 可选集成 SAM
- 支持定期重新分割

#### 2.4 IntegrationService (新建)

```python
class IntegrationService:
    """集成服务：协调检测、分割、跟踪"""

    def __init__(self, config):
        self.detection_service = DetectionService(config.get('detection', {}))
        self.segmentation_service = SegmentationService(config.get('segmentation', {}))
        self.tracking_service = TrackingService(
            config.get('tracker', {}),
            self.segmentation_service
        )

    def process_frame(self, frame, prompts=None):
        """处理单帧

        完整流程:
        1. 检测 (Detection)
        2. (可选) 分割 (Segmentation)
        3. 跟踪 (Tracking)

        Args:
            frame: 输入帧
            prompts: 检测提示

        Returns:
            dict: {
                'detections': Detections对象,
                'masks': 掩码数组 (如果启用分割),
                'tracked': 带跟踪ID的检测结果
            }
        """
        # 步骤 1: 检测
        detections = self.detection_service.detect(frame, prompts)

        # 步骤 2: 分割 (如果启用)
        masks = None
        if self.segmentation_service.enabled and len(detections) > 0:
            # 使用检测框作为分割提示
            masks = self.segmentation_service.segment_from_boxes(
                frame,
                detections.xyxy
            )
            # 将掩码添加到检测结果
            detections.mask = masks

        # 步骤 3: 跟踪
        tracked = self.tracking_service.track(frame, detections)

        return {
            'detections': detections,
            'masks': masks,
            'tracked': tracked
        }
```

**要点**:

- 协调三大核心功能
- 自动传递数据
- 统一返回格式

---

### 第 3 层：模型层 (Model Layer)

**职责**: 封装具体的模型实现，提供标准接口

```
backend/models/
├── detection/
│   ├── owlv2_model.py           # OWLv2 实现
│   └── groundingdino_model.py   # GDINO 实现
├── segmentation/
│   ├── sam/
│   │   ├── sam_model.py         # SAM 实现
│   │   └── sam_predictor.py
│   └── sam2_model.py            # SAM2 实现 (NEW)
└── tracking/
    ├── tracker.py               # 通用跟踪器
    ├── deaot_tracker.py         # DeAOT 实现
    ├── sam2_tracker.py          # SAM2跟踪器
    └── sam_deaot_integrator.py  # SAM-DeAOT 集成器 (NEW)
```

#### 3.1 标准模型接口

每个模型都应实现标准接口：

```python
class BaseDetectionModel:
    """检测模型基类"""
    def __init__(self, config):
        pass

    def detect(self, frame, prompts) -> sv.Detections:
        """检测接口"""
        raise NotImplementedError

class BaseSegmentationModel:
    """分割模型基类"""
    def __init__(self, config):
        pass

    def get_predictor(self):
        """获取预测器"""
        raise NotImplementedError

    def get_automask_generator(self):
        """获取自动掩码生成器"""
        raise NotImplementedError

class BaseTracker:
    """跟踪器基类"""
    def __init__(self, config):
        pass

    def track(self, frame, detections) -> sv.Detections:
        """跟踪接口"""
        raise NotImplementedError
```

#### 3.2 SAM-DeAOT 集成器 (新建)

```python
# backend/models/tracking/sam_deaot_integrator.py

import numpy as np
import logging

class SAMDeAOTIntegrator:
    """SAM 和 DeAOT 的集成协调器

    职责:
    1. 将SAM分割结果转换为DeAOT输入格式
    2. 管理对象ID映射
    3. 处理多种提示模式
    """

    def __init__(self, segmentation_service, deaot_tracker):
        """初始化

        Args:
            segmentation_service: SegmentationService 实例
            deaot_tracker: DeAOTTracker 实例
        """
        self.segmentation = segmentation_service
        self.tracker = deaot_tracker
        self.object_registry = {}  # 对象ID映射表
        self.next_obj_id = 1

    def initialize_from_prompts(self, frame, prompts):
        """从提示初始化跟踪

        Args:
            frame: 输入帧
            prompts: dict {
                'type': 'point' | 'box' | 'text',
                'data': 具体的提示数据
            }

        Returns:
            merged_mask: 合并的掩码矩阵 (H, W)
        """
        # 步骤 1: 根据提示类型获取掩码
        masks = self._get_masks_from_prompts(frame, prompts)

        if masks is None or len(masks) == 0:
            logging.warning("未能从提示生成掩码")
            return None

        # 步骤 2: 合并掩码并分配ID
        merged_mask = self._merge_masks(masks)

        # 步骤 3: 初始化DeAOT
        obj_num = len(np.unique(merged_mask)) - 1  # 减去背景
        self.tracker.add_reference_frame(frame, merged_mask, obj_num)

        logging.info(f"已初始化 {obj_num} 个对象的跟踪")
        return merged_mask

    def _get_masks_from_prompts(self, frame, prompts):
        """从提示生成掩码"""
        prompt_type = prompts.get('type')
        prompt_data = prompts.get('data')

        if prompt_type == 'point':
            # 点提示
            return self.segmentation.segment_from_points(
                frame,
                prompt_data.get('coords'),
                prompt_data.get('labels')
            )

        elif prompt_type == 'box':
            # 框提示
            return self.segmentation.segment_from_boxes(
                frame,
                prompt_data.get('boxes')
            )

        elif prompt_type == 'text':
            # 文本提示 (需要先检测)
            from services.detection_service import DetectionService
            # TODO: 使用GDINO检测，然后分割
            raise NotImplementedError("文本提示尚未实现")

        else:
            raise ValueError(f"未知提示类型: {prompt_type}")

    def _merge_masks(self, masks):
        """合并多个二值掩码为单个整数掩码

        Args:
            masks: list of bool arrays or ndarray [N, H, W]

        Returns:
            merged_mask: uint8 array (H, W)
                - 0: 背景
                - 1, 2, 3...: 各对象ID
        """
        if isinstance(masks, list):
            masks = np.array(masks)

        if masks.ndim == 3:  # [N, H, W]
            h, w = masks.shape[1:3]
        else:
            h, w = masks.shape
            masks = masks[np.newaxis, ...]

        merged = np.zeros((h, w), dtype=np.uint8)

        for idx, mask in enumerate(masks, start=1):
            # 避免覆盖已有对象
            merged[mask & (merged == 0)] = idx

        return merged

    def update_with_new_objects(self, frame, track_mask, new_detections):
        """发现并添加新对象

        Args:
            frame: 当前帧
            track_mask: DeAOT跟踪的掩码
            new_detections: 新检测到的对象
        """
        # 为新检测的对象生成掩码
        new_masks = self.segmentation.segment_from_boxes(
            frame,
            new_detections.xyxy
        )

        if new_masks is None:
            return track_mask

        # 找出未被跟踪的区域
        merged_new = self._merge_masks(new_masks)
        # 只保留不与现有跟踪重叠的部分
        new_obj_mask = merged_new * (track_mask == 0)

        # 重新分配ID
        new_ids = np.unique(new_obj_mask)[1:]  # 跳过背景
        max_existing_id = np.max(track_mask)

        for old_id, new_id in enumerate(new_ids, start=max_existing_id+1):
            new_obj_mask[new_obj_mask == old_id] = new_id

        # 合并到跟踪掩码
        updated_mask = track_mask + new_obj_mask

        # 更新DeAOT记忆
        obj_num = len(np.unique(updated_mask)) - 1
        self.tracker.add_reference_frame(frame, updated_mask, obj_num)

        return updated_mask
```

**要点**:

- 清晰的职责划分
- 标准化的数据转换
- 完善的错误处理

---

### 第 4 层：API 层 (API Layer)

**职责**: 提供 HTTP 接口供前端调用

```
backend/api/
├── rest/
│   ├── video.py              # 基础视频处理
│   ├── video_advanced.py     # 高级功能 (NEW)
│   ├── face.py
│   └── zones.py
└── websocket/
    └── video_stream.py       # 实时流
```

#### 4.1 高级视频 API (新建)

```python
# backend/api/rest/video_advanced.py

from fastapi import APIRouter, UploadFile, Form
from typing import Optional
import json

router = APIRouter(prefix="/api/v1/video/advanced", tags=["video-advanced"])

@router.post("/detect-segment-track")
async def detect_segment_track(
    frame: UploadFile,
    prompts: Optional[str] = Form(None),
    enable_segmentation: bool = Form(True),
    enable_tracking: bool = Form(True)
):
    """检测、分割、跟踪一体化接口

    Args:
        frame: 图像文件
        prompts: JSON字符串，检测提示
        enable_segmentation: 是否启用分割
        enable_tracking: 是否启用跟踪

    Returns:
        {
            'detections': [...],
            'masks': [...],
            'tracks': [...]
        }
    """
    # 读取图像
    image_data = await frame.read()
    # ... 处理逻辑

    # 调用IntegrationService
    result = integration_service.process_frame(frame, prompts)

    return result

@router.post("/initialize-tracking")
async def initialize_tracking_with_prompts(
    frame: UploadFile,
    prompt_type: str = Form(...),  # 'point' | 'box' | 'text'
    prompt_data: str = Form(...)   # JSON string
):
    """使用提示初始化跟踪

    Args:
        frame: 第一帧图像
        prompt_type: 提示类型
        prompt_data: 提示数据JSON

    Returns:
        {
            'mask': 初始掩码,
            'object_count': 对象数量
        }
    """
    prompts = {
        'type': prompt_type,
        'data': json.loads(prompt_data)
    }

    mask = tracking_service.initialize_with_prompts(frame, prompts)

    return {
        'mask': mask.tolist(),
        'object_count': len(np.unique(mask)) - 1
    }
```

---

## 🔄 完整数据流

### 场景 1: 基础检测+跟踪 (无分割)

```
┌─────────┐
│  Frame  │
└────┬────┘
     │
     ▼
┌──────────────┐
│ Detection    │ → OWLv2/GDINO
│ Service      │
└────┬─────────┘
     │ Detections
     ▼
┌──────────────┐
│ Tracking     │ → ByteTrack
│ Service      │
└────┬─────────┘
     │ Tracked Detections
     ▼
┌─────────────┐
│  返回结果   │
└─────────────┘
```

**配置**:

```yaml
segmentation:
  enabled: false

tracker:
  type: "bytetrack"
  enable_sam_prompts: false
```

---

### 场景 2: 检测+分割+跟踪 (完整流程)

```
┌─────────┐
│  Frame  │
└────┬────┘
     │
     ▼
┌──────────────┐
│ Detection    │ → OWLv2/GDINO
│ Service      │
└────┬─────────┘
     │ Detections (boxes)
     ▼
┌──────────────┐
│ Segmentation │ → SAM (框提示)
│ Service      │
└────┬─────────┘
     │ Detections (boxes + masks)
     ▼
┌──────────────┐
│ Tracking     │ → DeAOT (使用masks)
│ Service      │
└────┬─────────┘
     │ Tracked Detections (with masks)
     ▼
┌─────────────┐
│  返回结果   │
└─────────────┘
```

**配置**:

```yaml
segmentation:
  enabled: true
  provider: "sam"

tracker:
  type: "deaot"
  enable_sam_prompts: false
  resegment_interval: 10
```

---

### 场景 3: 交互式跟踪 (SAM 提示)

```
用户点击
    │
    ▼
┌──────────────┐
│ Point Prompt │
└────┬─────────┘
     │
     ▼
┌──────────────┐
│ SAM          │ → 生成掩码
│ Segmentation │
└────┬─────────┘
     │ Masks
     ▼
┌──────────────┐
│ SAM-DeAOT    │ → 初始化跟踪
│ Integrator   │
└────┬─────────┘
     │
     ▼
┌──────────────┐
│ DeAOT        │ → 持续跟踪
│ Tracking     │
└──────────────┘
```

**配置**:

```yaml
segmentation:
  enabled: true
  provider: "sam"

tracker:
  type: "deaot"
  enable_sam_prompts: true
  resegment_interval: 10
```

---

## 📝 实施步骤

### 阶段 1: 完善配置和服务层 (优先级: ⭐⭐⭐⭐⭐)

**任务清单**:

- [x] 更新 `app_config.yaml` 添加分割配置
- [ ] 创建 `SegmentationService`
- [ ] 增强 `TrackingService` 支持 SAM 集成
- [ ] 创建 `IntegrationService`

**预计时间**: 2-3 小时

---

### 阶段 2: 实现 SAM-DeAOT 集成器 (优先级: ⭐⭐⭐⭐)

**任务清单**:

- [ ] 创建 `SAMDeAOTIntegrator` 类
- [ ] 实现点提示分割
- [ ] 实现框提示分割
- [ ] 实现掩码合并逻辑

**预计时间**: 3-4 小时

---

### 阶段 3: API 和测试 (优先级: ⭐⭐⭐)

**任务清单**:

- [ ] 创建高级 API 端点
- [ ] 编写单元测试
- [ ] 编写集成测试
- [ ] 性能测试

**预计时间**: 2-3 小时

---

### 阶段 4: 文档和示例 (优先级: ⭐⭐)

**任务清单**:

- [ ] 更新 README
- [ ] 创建使用示例
- [ ] API 文档
- [ ] 配置说明

**预计时间**: 1-2 小时

---

## ✅ 验证检查清单

### 功能验证

- [ ] 检测器可以切换 (OWLv2 ↔ GDINO)
- [ ] 分割器可以切换 (SAM ↔ SAM2)
- [ ] 跟踪器可以切换 (ByteTrack ↔ DeAOT ↔ SAM2)
- [ ] 分割可以启用/禁用
- [ ] SAM 提示功能可以启用/禁用
- [ ] 定期重新分割正常工作

### 性能验证

- [ ] 单独检测 FPS > 30
- [ ] 检测+跟踪 FPS > 25
- [ ] 检测+分割+跟踪 FPS > 15
- [ ] 内存占用 < 8GB
- [ ] GPU 利用率 < 90%

### 鲁棒性验证

- [ ] 模型文件缺失时优雅降级
- [ ] 检测失败时继续跟踪
- [ ] 分割失败时使用边界框
- [ ] 配置错误时给出明确提示

---

## 🎯 关键设计决策

### 决策 1: 服务层统一接口

**选择**: 每个服务提供统一的接口，返回标准格式

**理由**:

- 便于切换不同实现
- 降低耦合度
- 易于测试

### 决策 2: 可选集成 SAM

**选择**: SAM 提示功能默认禁用，按需启用

**理由**:

- 大多数场景不需要交互
- 节省资源
- 保持灵活性

### 决策 3: 分离配置和逻辑

**选择**: 所有行为由配置文件控制

**理由**:

- 无需修改代码即可调整
- 便于部署不同配置
- 降低维护成本

---

## 📊 模块依赖关系

```
┌─────────────────┐
│ Configuration   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Service Layer   │
│  ┌──────────┐   │
│  │Detection │   │
│  └──────────┘   │
│  ┌──────────┐   │
│  │Segment   │   │
│  └──────────┘   │
│  ┌──────────┐   │
│  │Tracking  │   │
│  └──────────┘   │
│  ┌──────────┐   │
│  │Integrate │   │
│  └──────────┘   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Model Layer    │
│  ┌──────────┐   │
│  │OWLv2     │   │
│  │GDINO     │   │
│  └──────────┘   │
│  ┌──────────┐   │
│  │SAM       │   │
│  │SAM2      │   │
│  └──────────┘   │
│  ┌──────────┐   │
│  │ByteTrack │   │
│  │DeAOT     │   │
│  └──────────┘   │
└─────────────────┘
```

---

**文档完成日期**: 2025-11-07  
**实施状态**: ⚠️ 待实施  
**预计完成时间**: 8-12 小时  
**优先级**: ⭐⭐⭐⭐⭐ 最高
