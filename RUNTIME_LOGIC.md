# PowerGuard V2 运行逻辑说明

## 🚀 一句话总结

**PowerGuard V2** 是一个三层架构的视频监控系统：**前端发送请求 → API 层路由 → 服务层处理 → 核心模型计算 → 返回结果**

---

## 📝 启动流程 (5 步)

```bash
# 用户执行
cd powerGuardV2/backend
python main.py
```

```
第1步: 加载配置
  ├─ 读取 configs/app_config.yaml
  └─ 解析检测器、跟踪器、人脸、区域、事件配置

第2步: 初始化底层服务
  ├─ FaceService      (人脸识别服务)
  ├─ ZoneService      (区域监控服务)
  └─ EventService     (事件处理服务)

第3步: 初始化高层服务
  └─ TrackingService  (集成检测、跟踪、人脸、区域、事件)
       ├─ DetectionService  (加载 OWLv2/GroundingDINO)
       └─ Tracker          (初始化 ByteTrack/DeAOT/SAM2)

第4步: 注册路由
  ├─ /api/v1/video/*       (视频处理)
  ├─ /api/v1/face/*        (人脸管理)
  ├─ /api/v1/zones/*       (区域管理)
  ├─ /api/v1/events/*      (事件查询)
  └─ /ws/video             (WebSocket 实时流)

第5步: 启动服务器
  └─ uvicorn 监听 http://0.0.0.0:8000
```

---

## 🎯 核心处理流程

### 方式 1: REST API 处理 (单帧)

```
用户上传图像
    ↓
POST /api/v1/video/process_frame
    ↓
┌─────────────────────────────────────┐
│   TrackingService.process_frame()   │
│                                     │
│  1️⃣ 目标检测 (DetectionService)    │
│     输入: frame, "person", 0.3      │
│     输出: 检测框 + 类别 + 置信度     │
│                                     │
│  2️⃣ 目标跟踪 (Tracker)              │
│     输入: 检测结果                   │
│     输出: 检测结果 + 跟踪ID          │
│                                     │
│  3️⃣ 人脸识别 (FaceService)          │
│     输入: frame + 检测结果           │
│     输出: 检测结果 + 人脸ID          │
│                                     │
│  4️⃣ 区域检测 (ZoneService)          │
│     输入: 检测结果                   │
│     输出: 检测结果 + 区域信息 + 授权  │
│                                     │
│  5️⃣ 事件生成 (EventService)         │
│     输入: 检测结果 + 区域授权信息     │
│     输出: 事件列表                   │
└─────────────────────────────────────┘
    ↓
返回 JSON
{
  detection_count: 2,
  event_count: 1,
  detections: [...],
  events: [...]
}
```

### 方式 2: WebSocket 处理 (实时流)

```
客户端连接 ws://localhost:8000/ws/video
    ↓
建立 WebSocket 连接
    ↓
    ┌─────────────────────────────┐
    │      循环处理视频流          │
    │                             │
    │  客户端发送帧数据            │
    │      ↓                      │
    │  解码 base64 → numpy         │
    │      ↓                      │
    │  TrackingService.process()  │ ← 同上面的5步流程
    │      ↓                      │
    │  返回结果给客户端            │
    │      ↓                      │
    │  (循环继续)                  │
    └─────────────────────────────┘
```

---

## 🔍 详细步骤解析

### 步骤 1: 目标检测

```python
# DetectionService.detect_from_text()
输入: frame (图像), text_prompt ("person, car"), threshold (0.3)

处理:
1. 解析文本 → ["person", "car"]
2. 图像转 RGB
3. OWLv2 模型推理
4. 后处理得到边界框

输出: Detections 对象
{
  xyxy: [[100,200,300,400], [500,600,700,800]],  # 边界框
  confidence: [0.85, 0.92],                       # 置信度
  class_names: ["person", "car"]                  # 类别
}
```

### 步骤 2: 目标跟踪

```python
# Tracker.update_with_detections() / track()
输入: 上一步的 Detections

处理:
1. 匹配当前检测与历史轨迹（IoU 匹配）
2. 更新已有轨迹
3. 创建新轨迹
4. 删除丢失轨迹

输出: Detections + tracker_id
{
  ...previous data,
  tracker_id: [1, 2]  # 每个目标的唯一跟踪ID
}
```

### 步骤 3: 人脸识别

```python
# FaceService.associate_ids()
输入: frame + Detections (带 tracker_id)

处理:
1. 检测图像中的人脸
2. 匹配人脸与目标检测框（IoU）
3. 识别人脸（与已知人脸库比对）
4. 关联 face_id

输出: Detections + face_id
{
  ...previous data,
  face_id: ["张三", "Unknown"]  # 识别出的人员
}
```

### 步骤 4: 区域检测

```python
# ZoneService.check_zones()
输入: Detections (带 tracker_id, face_id)

处理:
1. 加载区域配置（多边形区域）
2. 计算目标中心点
3. 判断是否在区域内（点在多边形内算法）
4. 验证授权（face_id 是否在授权列表）

输出: Detections + zone_names + zone_authorization
{
  ...previous data,
  zone_names: [["entrance"], ["restricted_area"]],
  zone_authorization: [
    {"entrance": true},      # 张三有权限
    {"restricted_area": false}  # Unknown 无权限
  ]
}
```

### 步骤 5: 事件生成

```python
# EventService.generate_events()
输入: Detections (带所有信息)

处理:
1. 遍历每个检测
2. 根据区域授权状态判断事件类型:
   - 未授权进入 → ZONE_ENTRY_UNAUTHORIZED (严重)
   - 授权进入 → ZONE_ENTRY_AUTHORIZED (信息)
   - 离开区域 → ZONE_EXIT (信息)
3. 创建事件对象
4. 事件分类（CRITICAL/WARN/INFO）
5. 存储到 events.json

输出: List[Event]
[
  {
    event_type: "ZONE_ENTRY_UNAUTHORIZED",
    track_id: 2,
    face_id: "Unknown",
    zone_name: "restricted_area",
    timestamp: "2025-11-07T14:30:00",
    classified: "CRITICAL",
    message: "未授权人员进入restricted_area区域"
  }
]
```

---

## 📊 数据结构演变

```python
# 原始输入
frame: np.ndarray (720, 1280, 3)
text_prompt: "person"

# 步骤1后: 检测
Detections {
  xyxy: [[100,200,300,400]],
  confidence: [0.85],
  data: {"class_names": ["person"]}
}

# 步骤2后: 跟踪
Detections {
  xyxy: [[100,200,300,400]],
  confidence: [0.85],
  tracker_id: [1],
  data: {"class_names": ["person"]}
}

# 步骤3后: 人脸
Detections {
  xyxy: [[100,200,300,400]],
  confidence: [0.85],
  tracker_id: [1],
  data: {
    "class_names": ["person"],
    "face_id": ["张三"]
  }
}

# 步骤4后: 区域
Detections {
  xyxy: [[100,200,300,400]],
  confidence: [0.85],
  tracker_id: [1],
  data: {
    "class_names": ["person"],
    "face_id": ["张三"],
    "zone_names": [["entrance"]],
    "zone_authorization": [{"entrance": true}]
  }
}

# 步骤5后: 事件
Events: [
  {
    event_type: "ZONE_ENTRY_AUTHORIZED",
    track_id: 1,
    face_id: "张三",
    zone_name: "entrance"
  }
]
```

---

## 🎛️ 配置影响

```yaml
# configs/app_config.yaml

# 决定使用哪个检测模型
detection:
  type: "owlv2" # 或 "groundingdino"

# 决定使用哪个跟踪器
tracker:
  type: "bytetrack" # 或 "deaot", "sam2"

# 开关功能模块
face:
  enabled: true # false 则跳过步骤3

zone:
  enabled: true # false 则跳过步骤4

event:
  enabled: true # false 则跳过步骤5
```

**配置改变 → 行为改变**

- 改 `tracker.type: "sam2"` → 使用 SAM2 进行跟踪
- 改 `face.enabled: false` → 不进行人脸识别
- 改 `detection.type: "groundingdino"` → 使用 GroundingDINO 检测

---

## 🔄 前端交互

### 控制台页面 (index.html)

```javascript
// 页面加载时
加载统计数据 (GET /api/v1/events/statistics)
加载最近事件 (GET /api/v1/events/list?limit=10)
显示系统状态
```

### 视频监控页面 (video.html)

```javascript
// 用户上传视频帧
1. 读取文件
2. 调用 POST /api/v1/video/process_frame
3. 显示检测结果
4. 绘制边界框和标签

// 或使用 WebSocket 实时流
1. 连接 ws://localhost:8000/ws/video
2. 发送帧数据
3. 接收结果并实时显示
```

### 身份管理页面 (face.html)

```javascript
// 注册人脸
POST /api/v1/face/register
{ name: "张三", role: "员工", ... }

// 查看人员列表
GET /api/v1/face/list

// 删除人员
DELETE /api/v1/face/张三
```

### 区域管理页面 (zones.html)

```javascript
// 创建区域
POST /api/v1/zones/create
{ name: "entrance", polygon: [...], authorized: ["张三"] }

// 查看区域
GET /api/v1/zones/list

// 删除区域
DELETE /api/v1/zones/entrance
```

### 事件日志页面 (events.html)

```javascript
// 查询事件
GET /api/v1/events/list?start=...&end=...&type=...

// 查看统计
GET /api/v1/events/statistics
```

---

## 🎯 关键概念

### 1. 依赖注入

```python
# 启动时创建服务实例
face_service = FaceService(config)
tracking_service = TrackingService(..., face_service=face_service)

# 服务之间互相依赖
TrackingService → DetectionService
                → Tracker
                → FaceService
                → ZoneService
                → EventService
```

### 2. 服务编排

```python
# TrackingService 统一协调所有步骤
def process_frame(frame):
    # 步骤1-5 的串行执行
    detections = self.detection_service.detect(frame)
    detections = self.tracker.track(detections)
    detections = self.face_service.recognize(detections)
    detections = self.zone_service.check(detections)
    events = self.event_service.process(detections)
    return {detections, events}
```

### 3. 灵活配置

```python
# 根据配置动态选择实现
if config.detection.type == "owlv2":
    detector = OWLv2Model(...)
elif config.detection.type == "groundingdino":
    detector = GroundingDINOModel(...)
```

---

## 🐞 错误处理

```python
# 服务初始化失败 → 占位模式
try:
    face_service = FaceService(config)
except Exception:
    face_service = None  # 跳过人脸识别

# 处理失败 → 返回空结果
try:
    detections = detection_service.detect(frame)
except Exception:
    detections = sv.Detections.empty()  # 返回空检测
```

**容错设计**：任何模块失败都不影响其他模块运行

---

## ⚡ 性能优化

1. **模型单例**：启动时加载一次，全局复用
2. **异步 API**：FastAPI 异步路由，高并发
3. **条件执行**：enable_face=false 时跳过人脸识别
4. **批量存储**：事件缓冲，定期批量写入

---

## 📁 目录与职责

```
powerGuardV2/
├── backend/
│   ├── main.py                 # 🚀 启动入口
│   ├── api/                    # 📡 API 层
│   │   ├── rest/               # REST 接口
│   │   └── websocket/          # WebSocket 接口
│   ├── services/               # 🎯 服务层（业务逻辑）
│   │   ├── tracking_service.py # 统一编排
│   │   ├── detection_service.py# 检测
│   │   ├── face_service.py     # 人脸
│   │   ├── zone_service.py     # 区域
│   │   └── event_service.py    # 事件
│   └── models/                 # 🧠 核心模型
│       ├── owlv2_model.py      # OWLv2
│       ├── deaot_tracker.py    # DeAOT
│       ├── sam2_tracker.py     # SAM2
│       └── grounding/          # GroundingDINO
├── frontend/
│   └── web/                    # 🎨 前端界面
│       ├── index.html          # 控制台
│       ├── video.html          # 视频监控
│       ├── face.html           # 身份管理
│       ├── zones.html          # 区域管理
│       └── events.html         # 事件日志
├── configs/                    # ⚙️ 配置文件
│   └── app_config.yaml         # 主配置
└── data/                       # 💾 数据存储
    ├── faces/                  # 人脸数据
    ├── events/                 # 事件记录
    └── zones/                  # 区域配置
```

---

## 🎬 完整示例

```python
# 1. 用户请求
POST /api/v1/video/process_frame
Body: {
  file: image.jpg,
  text_prompt: "person",
  threshold: 0.3
}

# 2. API 层
async def process_frame(file, text_prompt, threshold):
    frame = decode_image(file)
    result = tracking_service.process_frame(
        frame, text_prompt, threshold,
        enable_face=True, enable_zone=True, enable_event=True
    )
    return result

# 3. 服务层（5步处理）
TrackingService.process_frame():
    detections = detection_service.detect(frame, "person", 0.3)
    detections = tracker.track(detections)
    detections = face_service.associate_ids(frame, detections)
    detections = zone_service.check_zones(detections)
    events = event_service.generate_events(detections)
    return {detections, events}

# 4. 返回结果
{
  "detection_count": 2,
  "event_count": 1,
  "detections": {...},
  "events": [...]
}
```

---

**总结**：PowerGuard V2 是一个**模块化、可配置、易扩展**的视频监控系统，通过**清晰的三层架构**和**服务编排**实现复杂的监控功能！🎉
