# PowerGuard V2 架构与运行逻辑

## 📐 系统架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                          前端 Frontend                           │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐        │
│  │ 控制台    │  │ 视频监控  │  │ 身份管理  │  │ 区域管理  │        │
│  │Dashboard │  │  Video   │  │   Face   │  │   Zone   │        │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘        │
│       │             │              │              │              │
│       └─────────────┴──────────────┴──────────────┘              │
│                          │                                        │
│                     API Client (api.js)                          │
└─────────────────────────┼────────────────────────────────────────┘
                          │ HTTP/WebSocket
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                      后端 Backend (FastAPI)                      │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │                    API 层 (api/)                           │  │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │  │
│  │  │  Video   │  │   Face   │  │   Zones  │  │  Events  │  │  │
│  │  │  Router  │  │  Router  │  │  Router  │  │  Router  │  │  │
│  │  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘  │  │
│  └───────┼──────────────┼──────────────┼──────────────┼───────┘  │
│          │              │              │              │          │
│  ┌───────┴──────────────┴──────────────┴──────────────┴───────┐  │
│  │                   服务层 (services/)                        │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │  │
│  │  │  Tracking    │  │     Face     │  │     Zone     │     │  │
│  │  │   Service    │  │   Service    │  │   Service    │     │  │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘     │  │
│  │         │                  │                  │             │  │
│  │  ┌──────┴───────┐   ┌──────┴───────┐   ┌──────┴───────┐   │  │
│  │  │  Detection   │   │    Event     │   │              │   │  │
│  │  │   Service    │   │   Service    │   │     ...      │   │  │
│  │  └──────────────┘   └──────────────┘   └──────────────┘   │  │
│  └───────┬──────────────────┬──────────────────┬─────────────┘  │
│          │                  │                  │                │
│  ┌───────┴──────────────────┴──────────────────┴─────────────┐  │
│  │                  核心层 (core/ & models/)                  │  │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │  │
│  │  │  OWLv2   │  │ ByteTrack│  │ DeAOT    │  │   SAM2   │  │  │
│  │  │  Model   │  │ Tracker  │  │ Tracker  │  │ Tracker  │  │  │
│  │  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │  │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  │  │
│  │  │  Face    │  │   Zone   │  │  Event   │  │   ID     │  │  │
│  │  │ Detector │  │ Monitor  │  │Processor │  │Associate │  │  │
│  │  └──────────┘  └──────────┘  └──────────┘  └──────────┘  │  │
│  └─────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

## 🚀 启动流程

### 1. 应用启动 (main.py)

```python
# 1. 创建 FastAPI 应用
app = FastAPI(title="PowerGuard V2 API", version="2.0.0")

# 2. 配置 CORS
app.add_middleware(CORSMiddleware, allow_origins=["*"], ...)

# 3. 启动事件：初始化所有服务
@app.on_event("startup")
async def startup_event():
    # 3.1 加载配置
    config = load_config()  # 从 configs/app_config.yaml

    # 3.2 初始化人脸服务
    face_service = FaceService(config.get("face", {}))

    # 3.3 初始化区域服务
    zone_service = ZoneService(config.get("zone", {}))

    # 3.4 初始化事件服务
    event_service = EventService(config.get("event", {}), zone_service)

    # 3.5 初始化跟踪服务（集成所有功能）
    tracking_service = TrackingService(
        config=config,
        face_service=face_service,
        zone_service=zone_service,
        event_service=event_service
    )

    # 3.6 注入到 API 模块
    video.init_tracking_service(tracking_service)
    face.init_face_service(face_service)
    zones.init_zone_service(zone_service)
    events.init_event_service(event_service)

# 4. 注册路由
app.include_router(video.router, prefix="/api/v1")
app.include_router(face.router, prefix="/api/v1")
# ...

# 5. 启动服务器
uvicorn.run(app, host="0.0.0.0", port=8000)
```

**启动顺序：**

1. 加载配置文件
2. 初始化底层服务（Face, Zone）
3. 初始化高层服务（Event, Tracking）
4. 依赖注入到 API 层
5. 启动 HTTP 服务器

## 🔄 服务初始化详解

### TrackingService 初始化

```python
class TrackingService:
    def __init__(self, config, face_service, zone_service, event_service):
        # 1. 初始化检测服务
        detection_type = config.get("detection", {}).get("type")
        if detection_type == "owlv2":
            self.detection_service = DetectionService(
                model_type="owlv2",
                owlv2_config=config.get("owlv2", {})
            )

        # 2. 初始化跟踪器（根据配置类型）
        tracker_type = config.get("tracker", {}).get("type", "bytetrack")
        if tracker_type == "bytetrack":
            self.tracker = sv.ByteTrack(...)
        elif tracker_type == "deaot":
            self.tracker = DeAOTTracker(...)
        elif tracker_type == "sam2":
            self.tracker = SAM2Tracker(...)

        # 3. 保存依赖的服务
        self.face_service = face_service
        self.zone_service = zone_service
        self.event_service = event_service
```

**依赖关系：**

```
TrackingService
├── DetectionService (OWLv2/GroundingDINO)
├── Tracker (ByteTrack/DeAOT/SAM2)
├── FaceService
├── ZoneService
└── EventService
```

## 📡 请求处理流程

### REST API 请求流程

```
客户端请求
    │
    ▼
┌────────────────┐
│  FastAPI Route │  ← API 层 (api/rest/video.py)
└───────┬────────┘
        │
        ▼
┌────────────────┐
│ Video API      │  1. 验证参数
│ /video/detect  │  2. 读取图像
└───────┬────────┘  3. 调用服务
        │
        ▼
┌────────────────┐
│ TrackingService│  ← 服务层
└───────┬────────┘
        │
        ├─→ DetectionService.detect_from_text()  # 目标检测
        │
        ├─→ Tracker.update_with_detections()     # 目标跟踪
        │
        ├─→ FaceService.associate_ids()          # 人脸识别
        │
        ├─→ ZoneService.check_zones()            # 区域检测
        │
        └─→ EventService.generate_events()       # 事件生成
        │
        ▼
┌────────────────┐
│  返回 JSON     │  转换为 JSON 响应
└────────────────┘
```

### WebSocket 实时流处理

```
客户端连接 ws://localhost:8000/ws/video
    │
    ▼
┌────────────────┐
│ WebSocket 握手 │  建立连接
└───────┬────────┘
        │
    循环接收消息
        │
        ▼
┌────────────────┐
│ 接收帧数据     │  JSON 格式：
│ {             │  - type: "frame"
│   type: frame │  - data: base64图像
│   data: ...   │  - config: 配置参数
│   config: ... │
│ }             │
└───────┬────────┘
        │
        ▼
┌────────────────┐
│ 解码图像       │  base64 → numpy array
└───────┬────────┘
        │
        ▼
┌────────────────┐
│TrackingService │  调用 process_frame()
│.process_frame()│
└───────┬────────┘
        │
        ▼
┌────────────────┐
│ 返回结果       │  JSON 格式：
│ {             │  - type: "result"
│   detections  │  - detections: [...]
│   events      │  - events: [...]
│ }             │
└───────┬────────┘
        │
        ▼
    发送给客户端
```

## 🎯 核心功能处理流程

### 1. 完整的帧处理流程

```python
def process_frame(frame, text_prompt, threshold,
                 enable_face, enable_zone, enable_event):
    """
    TrackingService.process_frame() 的处理流程
    """

    # 步骤 1: 目标检测
    if detection_service and text_prompt:
        detections = detection_service.detect_from_text(
            frame, text_prompt, threshold
        )
        # 输入: frame (H,W,3), text_prompt="person"
        # 输出: Detections(xyxy, confidence, class_names)

    # 步骤 2: 目标跟踪
    if tracker and len(detections) > 0:
        if tracker_type == "bytetrack":
            detections = tracker.update_with_detections(detections)
        elif tracker_type in ["deaot", "sam2"]:
            detections = tracker.track(frame, detections)
        # 输出: Detections + tracker_id

    # 步骤 3: 人脸识别
    if enable_face and face_service:
        detections = face_service.associate_ids(frame, detections)
        # 输出: Detections + face_id

    # 步骤 4: 区域检测
    if enable_zone and zone_service:
        detections = zone_service.check_zones(detections)
        # 输出: Detections + zone_names + zone_authorization

    # 步骤 5: 事件生成
    events = []
    if enable_event and event_service:
        events = event_service.generate_events(detections)
        # 输出: List[Event]

    return {
        "detections": detections,
        "events": events,
        "frame_annotated": frame  # 可选
    }
```

### 2. 检测流程详解 (DetectionService)

```python
# OWLv2 检测流程
DetectionService.detect_from_text(image, "person", 0.3)
    │
    ▼
┌─────────────────────┐
│ 1. 解析文本提示     │  "person, car" → ["person", "car"]
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 2. 图像预处理       │  BGR → RGB
│                     │  numpy → PIL Image
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 3. OWLv2 推理       │  processor + model
│                     │  text + image → outputs
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 4. 后处理           │  outputs → boxes, scores, labels
│                     │  生成 class_names
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 5. 转换格式         │  dict → sv.Detections
│                     │  添加 data["class_names"]
└──────────┬──────────┘
           │
           ▼
    返回 Detections 对象
```

### 3. 跟踪流程详解

```python
# ByteTrack 跟踪流程
ByteTrack.update_with_detections(detections)
    │
    ▼
┌─────────────────────┐
│ 1. 提取检测框和分数 │  xyxy, confidence
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 2. 匹配已有轨迹     │  IoU 匹配
│                     │  卡尔曼滤波预测
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 3. 更新轨迹状态     │  激活/丢失/删除
│                     │  分配 tracker_id
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 4. 创建新轨迹       │  未匹配的检测
└──────────┬──────────┘
           │
           ▼
    返回 Detections + tracker_id
```

### 4. 人脸识别流程

```python
# 人脸识别流程
FaceService.associate_ids(frame, detections)
    │
    ▼
┌─────────────────────┐
│ 1. 检测人脸         │  FaceDetector.detect(frame)
│                     │  → face_detections
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 2. 匹配目标和人脸   │  IoU 匹配
│                     │  detections ↔ face_detections
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 3. 识别人脸         │  FaceRecognizer.recognize()
│                     │  提取特征 → 比对已知人脸
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 4. 关联 ID          │  detections.data["face_id"]
│                     │  添加人脸信息
└──────────┬──────────┘
           │
           ▼
    返回 Detections + face_id
```

### 5. 区域监控流程

```python
# 区域监控流程
ZoneService.check_zones(detections)
    │
    ▼
┌─────────────────────┐
│ 1. 加载区域配置     │  zones.yaml
│                     │  多边形区域 + 授权列表
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 2. 检测目标位置     │  边界框中心点
│                     │  point_in_polygon()
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 3. 验证授权         │  face_id ∈ authorized_persons?
│                     │  记录授权状态
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 4. 添加区域信息     │  detections.data["zone_names"]
│                     │  detections.data["zone_authorization"]
└──────────┬──────────┘
           │
           ▼
    返回 Detections + zone info
```

### 6. 事件生成流程

```python
# 事件生成流程
EventService.generate_events(detections)
    │
    ▼
┌─────────────────────┐
│ 1. 遍历检测结果     │  for each detection
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 2. 判断事件类型     │  根据 zone_authorization
│                     │  - UNAUTHORIZED: 未授权进入
│                     │  - AUTHORIZED: 授权进入
│                     │  - EXIT: 离开区域
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 3. 创建事件对象     │  Event {
│                     │    event_type, track_id,
│                     │    zone_name, face_id,
│                     │    timestamp, message
│                     │  }
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 4. 事件分类         │  CRITICAL / WARN / INFO
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 5. 存储事件         │  写入 events.json
│                     │  缓冲区管理
└──────────┬──────────┘
           │
           ▼
    返回 List[Event]
```

## 🔀 数据流转

### 完整的数据流转示例

```
1. 客户端上传图像
   └─→ POST /api/v1/video/process_frame
       {
         file: image.jpg,
         text_prompt: "person",
         threshold: 0.3,
         enable_face: true,
         enable_zone: true,
         enable_event: true
       }

2. API 层接收并解析
   └─→ frame: np.ndarray (720, 1280, 3)

3. 检测服务
   └─→ Detections {
         xyxy: [[100,200,300,400], [500,300,700,600]],
         confidence: [0.85, 0.92],
         data: {
           "class_names": ["person", "person"]
         }
       }

4. 跟踪服务
   └─→ Detections {
         ...previous data,
         tracker_id: [1, 2]
       }

5. 人脸识别
   └─→ Detections {
         ...previous data,
         data: {
           ...previous,
           "face_id": ["张三", "Unknown"]
         }
       }

6. 区域检测
   └─→ Detections {
         ...previous data,
         data: {
           ...previous,
           "zone_names": [["entrance"], ["restricted_area"]],
           "zone_authorization": [
             {"entrance": true},
             {"restricted_area": false}
           ]
         }
       }

7. 事件生成
   └─→ Events [
         {
           event_type: "ZONE_ENTRY_AUTHORIZED",
           track_id: 1,
           face_id: "张三",
           zone_name: "entrance",
           timestamp: "2025-11-07T14:30:00",
           classified: "INFO"
         },
         {
           event_type: "ZONE_ENTRY_UNAUTHORIZED",
           track_id: 2,
           face_id: "Unknown",
           zone_name: "restricted_area",
           timestamp: "2025-11-07T14:30:01",
           classified: "CRITICAL"
         }
       ]

8. 返回客户端
   └─→ {
         detection_count: 2,
         event_count: 2,
         detections: [...],
         events: [...]
       }
```

## 🎨 前端交互流程

```javascript
// 1. 页面加载
document.addEventListener("DOMContentLoaded", async () => {
  // 初始化
  await checkBackendStatus(); // 检查后端
  await loadStatistics(); // 加载统计
  await loadRecentEvents(); // 加载事件
});

// 2. 用户上传图像
async function startDetection() {
  const file = document.getElementById("videoInput").files[0];
  const config = {
    textPrompt: "person",
    threshold: 0.3,
    enableFace: true,
    enableZone: true,
    enableEvent: true,
  };

  // 3. 调用 API
  const result = await api.processFrame(file, config);

  // 4. 显示结果
  displayResults(result);
  drawDetections(result.detections);
}

// 5. WebSocket 实时流（可选）
const ws = api.connectWebSocket({
  onMessage: (data) => {
    if (data.type === "result") {
      updateDisplay(data);
    }
  },
});
```

## ⚙️ 配置驱动的行为

```yaml
# configs/app_config.yaml

# 检测模型选择
detection:
  type: "owlv2" # 决定使用哪个检测器

# 跟踪器选择
tracker:
  type: "bytetrack" # 决定使用哪个跟踪器

# 功能开关
face:
  enabled: true # 是否启用人脸识别

zone:
  enabled: true # 是否启用区域监控

event:
  enabled: true # 是否启用事件处理
```

**配置影响的行为：**

1. 模型加载：根据 `type` 决定加载哪个模型
2. 功能启用：`enabled` 控制服务是否初始化
3. 参数调整：各模块的阈值、参数等

## 🔄 状态管理

```python
# 应用级状态 (app.state)
app.state.app_config      # 配置
app.state.frontend_dir    # 前端目录

# 服务级状态
tracking_service.tracker  # 跟踪器实例
face_service.known_faces  # 已知人脸库
zone_service.zones        # 区域配置
event_service.events_buffer  # 事件缓冲
```

## 🎯 关键设计模式

### 1. 依赖注入

```python
# 服务在启动时创建并注入
face_service = FaceService(config)
video.init_face_service(face_service)  # 注入到 API
```

### 2. 服务编排

```python
# TrackingService 编排多个服务
class TrackingService:
    def process_frame(self, frame):
        detections = self.detection_service.detect(frame)
        detections = self.tracker.track(detections)
        detections = self.face_service.recognize(detections)
        detections = self.zone_service.check(detections)
        events = self.event_service.process(detections)
        return {detections, events}
```

### 3. 策略模式

```python
# 根据配置选择不同的跟踪器
if tracker_type == "bytetrack":
    tracker = ByteTrack(...)
elif tracker_type == "deaot":
    tracker = DeAOTTracker(...)
elif tracker_type == "sam2":
    tracker = SAM2Tracker(...)
```

## 📊 性能优化点

1. **模型复用**：服务单例，避免重复加载
2. **异步处理**：FastAPI 异步路由
3. **缓冲机制**：事件缓冲，批量写入
4. **条件执行**：根据 enable\_\* 跳过不需要的处理

## 🐛 错误处理

```python
try:
    # 服务调用
    result = tracking_service.process_frame(frame)
except Exception as e:
    logger.error(f"处理失败: {e}")
    # 返回空结果，不中断服务
    return sv.Detections.empty()
```

**容错机制：**

- 服务初始化失败 → 占位模式
- 模型加载失败 → 警告并跳过
- 处理失败 → 记录日志，返回空结果

---

这就是 PowerGuard V2 的完整运行逻辑！从启动到请求处理，从单一功能到完整流程，所有环节都清晰可追溯。
