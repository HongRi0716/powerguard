# PowerGuard V2 - 前后端功能完整映射表

## 📊 系统状态

✅ **完全实现** | 🟡 **部分实现** | ❌ **未实现**

## 🗺️ 完整功能映射

### 1. 人员管理 (Face Management)

**前端页面**: `powerGuardV2/frontend/web/pages/face_management.html`

| 功能         | 前端实现 | 后端 API                             | HTTP 方法 | 状态 |
| ------------ | -------- | ------------------------------------ | --------- | ---- |
| 获取人员列表 | ✅       | `/api/v1/face/list`                  | GET       | ✅   |
| 注册人员     | ✅       | `/api/v1/face/register`              | POST      | ✅   |
| 获取人员详情 | ✅       | `/api/v1/face/{person_name}/details` | GET       | ✅   |
| 更新人员信息 | ✅       | `/api/v1/face/{person_name}`         | PUT       | ✅   |
| 删除人员     | ✅       | `/api/v1/face/{person_name}`         | DELETE    | ✅   |
| 人脸识别     | ✅       | `/api/v1/face/recognize`             | POST      | ✅   |

**前端功能**:

- ✅ 人员列表显示（头像、姓名、工号、部门）
- ✅ 添加人员弹窗
- ✅ 编辑人员信息
- ✅ 删除确认对话框
- ✅ 人脸识别测试
- ✅ 搜索和筛选
- ✅ 批量操作

### 2. 区域管理 (Zone Management)

**前端页面**: `powerGuardV2/frontend/web/pages/zone_management.html`

| 功能         | 前端实现 | 后端 API                         | HTTP 方法 | 状态 |
| ------------ | -------- | -------------------------------- | --------- | ---- |
| 获取区域列表 | ✅       | `/api/v1/zones/list`             | GET       | ✅   |
| 创建区域     | ✅       | `/api/v1/zones/create`           | POST      | ✅   |
| 获取区域详情 | ✅       | `/api/v1/zones/{zone_name}`      | GET       | ✅   |
| 更新区域     | ✅       | `/api/v1/zones/{zone_name}`      | PUT       | ✅   |
| 删除区域     | ✅       | `/api/v1/zones/{zone_name}`      | DELETE    | ✅   |
| 保存区域配置 | ✅       | `/api/v1/zones/{zone_name}/save` | POST      | ✅   |

**前端功能**:

- ✅ 区域列表显示
- ✅ Canvas 画布绘制多边形
- ✅ 区域类型选择（入侵检测、逗留检测、人数统计）
- ✅ 授权人员配置
- ✅ 编辑和删除功能
- ✅ 区域可视化预览

### 3. 事件管理 (Event Log)

**前端页面**: `powerGuardV2/frontend/web/pages/event_log.html`

| 功能         | 前端实现 | 后端 API                     | HTTP 方法 | 状态 |
| ------------ | -------- | ---------------------------- | --------- | ---- |
| 获取事件列表 | ✅       | `/api/v1/events/list`        | GET       | ✅   |
| 获取事件详情 | ✅       | `/api/v1/events/{event_id}`  | GET       | ✅   |
| 获取统计信息 | ✅       | `/api/v1/events/statistics`  | GET       | ✅   |
| 导出 CSV     | ✅       | `/api/v1/events/export/csv`  | GET       | ✅   |
| 导出 JSON    | ✅       | `/api/v1/events/export/json` | GET       | ✅   |

**前端功能**:

- ✅ 事件列表（时间倒序）
- ✅ 日期范围筛选
- ✅ 事件类型筛选
- ✅ 严重程度标识
- ✅ 事件详情弹窗
- ✅ 导出功能
- ✅ 分页加载

### 4. 规则管理 (Rule Management)

**前端页面**: `powerGuardV2/frontend/web/pages/rule_management.html`

| 功能          | 前端实现 | 后端 API                         | HTTP 方法 | 状态 |
| ------------- | -------- | -------------------------------- | --------- | ---- |
| 获取规则列表  | ✅       | `/api/v1/rules/list`             | GET       | ✅   |
| 获取规则详情  | ✅       | `/api/v1/rules/{rule_id}`        | GET       | ✅   |
| 创建规则      | ✅       | `/api/v1/rules/create`           | POST      | ✅   |
| 更新规则      | ✅       | `/api/v1/rules/{rule_id}`        | PUT       | ✅   |
| 删除规则      | ✅       | `/api/v1/rules/{rule_id}`        | DELETE    | ✅   |
| 启用/禁用规则 | ✅       | `/api/v1/rules/{rule_id}/toggle` | POST      | ✅   |

**前端功能**:

- ✅ 规则列表显示
- ✅ 规则状态切换（启用/禁用）
- ✅ 创建规则弹窗
- ✅ 规则类型选择
- ✅ 告警级别设置（INFO/WARN/CRITICAL）
- ✅ 消息模板编辑
- ✅ 编辑和删除功能

### 5. 视频监控 (Video Monitor)

**前端页面**: `powerGuardV2/frontend/web/pages/video_monitor.html`

| 功能       | 前端实现 | 后端 API                      | HTTP 方法 | 状态 |
| ---------- | -------- | ----------------------------- | --------- | ---- |
| 实时视频流 | ✅       | `WS /ws/video`                | WebSocket | ✅   |
| 目标检测   | ✅       | `/api/v1/video/detect`        | POST      | ✅   |
| 处理单帧   | ✅       | `/api/v1/video/process_frame` | POST      | ✅   |
| 对象跟踪   | ✅       | `/api/v1/video/track`         | POST      | ✅   |
| 重置跟踪器 | ✅       | `/api/v1/video/reset_tracker` | POST      | ✅   |

**前端功能**:

- ✅ 多路视频显示
- ✅ WebSocket 实时流
- ✅ 检测框绘制
- ✅ 人脸识别标注
- ✅ 区域入侵检测
- ✅ 录制和截图功能

### 6. 交互式跟踪 (Interactive Tracking)

**前端页面**: `powerGuardV2/frontend/tracking_interface.html`

| 功能        | 前端实现 | 后端 API                                     | HTTP 方法 | 状态 |
| ----------- | -------- | -------------------------------------------- | --------- | ---- |
| 初始化跟踪  | ✅       | `/api/v1/video/advanced/initialize_tracking` | POST      | ✅   |
| 帧跟踪      | ✅       | `/api/v1/video/advanced/track_frame`         | POST      | ✅   |
| IP 摄像头流 | ✅       | `WS /ws/video`                               | WebSocket | ✅   |

**前端功能**:

- ✅ 三种媒体源（文件、摄像头、IP 摄像头）
- ✅ 三种跟踪器（ByteTrack、DeAOT、SAM2）
- ✅ 三种提示方式（点、框、文本）
- ✅ 实时性能监控
- ✅ 对象信息显示
- ✅ 视频控制（播放、暂停、帧步进）

### 7. 主控制台 (Dashboard)

**前端页面**: `powerGuardV2/frontend/web/index.html`

| 功能       | 前端实现 | 后端 API                    | 数据来源   | 状态 |
| ---------- | -------- | --------------------------- | ---------- | ---- |
| 人员统计   | ✅       | `/api/v1/face/list`         | 人员数量   | ✅   |
| 区域统计   | ✅       | `/api/v1/zones/list`        | 区域数量   | ✅   |
| 事件统计   | ✅       | `/api/v1/events/statistics` | 今日事件   | ✅   |
| 摄像头状态 | ✅       | WebSocket                   | 实时连接   | ✅   |
| 最近事件   | ✅       | `/api/v1/events/list`       | 最新 10 条 | ✅   |

**前端功能**:

- ✅ 统计卡片
- ✅ 最近事件列表
- ✅ 快速操作入口
- ✅ 实时数据刷新

## 📡 API 端点完整列表

### Face Management API

```
GET    /api/v1/face/list                    # 获取人员列表
POST   /api/v1/face/register                # 注册人员
DELETE /api/v1/face/{person_name}           # 删除人员
GET    /api/v1/face/{person_name}/details   # 获取详情
PUT    /api/v1/face/{person_name}           # 更新信息
POST   /api/v1/face/recognize               # 人脸识别
```

### Zone Management API

```
GET    /api/v1/zones/list                   # 获取区域列表
POST   /api/v1/zones/create                 # 创建区域
DELETE /api/v1/zones/{zone_name}            # 删除区域
GET    /api/v1/zones/{zone_name}            # 获取详情
PUT    /api/v1/zones/{zone_name}            # 更新区域
POST   /api/v1/zones/{zone_name}/save       # 保存配置
```

### Event Management API

```
GET    /api/v1/events/list                  # 获取事件列表
        ?start_time=<ISO时间>
        &end_time=<ISO时间>
        &event_type=<类型>
        &limit=<数量>
GET    /api/v1/events/{event_id}            # 获取事件详情
GET    /api/v1/events/statistics            # 获取统计信息
        ?start_time=<ISO时间>
        &end_time=<ISO时间>
GET    /api/v1/events/export/csv            # 导出CSV
GET    /api/v1/events/export/json           # 导出JSON
```

### Rule Management API

```
GET    /api/v1/rules/list                   # 获取规则列表
POST   /api/v1/rules/create                 # 创建规则
GET    /api/v1/rules/{rule_id}              # 获取详情
PUT    /api/v1/rules/{rule_id}              # 更新规则
DELETE /api/v1/rules/{rule_id}              # 删除规则
POST   /api/v1/rules/{rule_id}/toggle       # 启用/禁用
```

### Video Processing API

```
POST   /api/v1/video/detect                 # 目标检测
POST   /api/v1/video/process_frame          # 处理单帧
POST   /api/v1/video/track                  # 对象跟踪
POST   /api/v1/video/reset_tracker          # 重置跟踪器
GET    /api/v1/video/tracker/config         # 获取配置
```

### Advanced Tracking API

```
POST   /api/v1/video/advanced/initialize_tracking  # 初始化跟踪
POST   /api/v1/video/advanced/track_frame          # 帧跟踪
```

### WebSocket API

```
WS     /ws/video                            # 实时视频流
```

## 🔍 数据模型

### 人员注册请求 (Face Register)

```python
{
  "person_name": str,           # 必填：人员姓名
  "files": [File],              # 必填：人脸照片列表
  "role": str,                  # 可选：角色
  "authorized_zones": str,      # 可选：授权区域(JSON字符串)
  "notes": str                  # 可选：备注
}
```

### 区域创建请求 (Zone Create)

```python
{
  "name": str,                  # 必填：区域名称
  "polygon": [[x, y], ...],     # 必填：多边形坐标
  "type": str,                  # 必填：区域类型
  "authorized_persons": [str],  # 可选：授权人员列表
  "authorization_required": bool,  # 可选：是否需要授权
  "description": str            # 可选：描述
}
```

### 规则创建请求 (Rule Create)

```python
{
  "rule_id": str,               # 必填：规则ID
  "enabled": bool,              # 必填：是否启用
  "event_type": str,            # 必填：事件类型
  "alert_level": str,           # 必填：告警级别 (INFO/WARN/CRITICAL)
  "message_template": str,      # 必填：消息模板
  "conditions": dict,           # 可选：触发条件
  "actions": dict               # 可选：触发动作
}
```

### 跟踪初始化请求 (Tracking Init)

```python
{
  "tracker_type": str,          # 必填：跟踪器类型 (bytetrack/deaot/sam2)
  "prompt_type": str,           # 必填：提示类型 (point/box/text)
  "frame_data": str,            # 必填：base64图像数据
  "point_prompt": {             # 点提示（可选）
    "coords": [[x, y], ...],
    "labels": [0|1, ...]
  },
  "box_prompt": {               # 框提示（可选）
    "boxes": [[x1,y1,x2,y2], ...]
  },
  "text_prompt": {              # 文本提示（可选）
    "text": str,
    "box_threshold": float,
    "text_threshold": float
  }
}
```

## 🚀 前端页面导航

### 主导航栏

所有页面都包含统一的顶部导航栏：

```html
📊 控制台 → /index.html 📹 视频监控 → /pages/video_monitor.html 🎯 交互跟踪 →
/tracking_interface.html 👤 人员管理 → /pages/face_management.html 🗺️ 区域管理 →
/pages/zone_management.html 📋 事件日志 → /pages/event_log.html ⚙️ 规则管理 →
/pages/rule_management.html
```

## ✅ 功能完整性检查清单

### 人员管理模块

- [x] 前端界面完整
- [x] 后端 API 完整
- [x] 列表、添加、编辑、删除功能
- [x] 人脸识别测试
- [x] 权限管理
- [x] 搜索筛选

### 区域管理模块

- [x] 前端界面完整
- [x] 后端 API 完整
- [x] 画布绘制多边形
- [x] 区域类型配置
- [x] 授权人员管理
- [x] 编辑和删除

### 事件管理模块

- [x] 前端界面完整
- [x] 后端 API 完整
- [x] 事件列表和筛选
- [x] 事件详情查看
- [x] 统计信息
- [x] 导出功能

### 规则管理模块

- [x] 前端界面完整
- [x] 后端 API 完整
- [x] 规则 CRUD 操作
- [x] 启用/禁用切换
- [x] 告警级别配置
- [x] 消息模板编辑

### 视频监控模块

- [x] 前端界面完整
- [x] 后端 API 完整
- [x] WebSocket 实时流
- [x] 目标检测
- [x] 人脸识别
- [x] 区域检测

### 交互跟踪模块

- [x] 前端界面完整
- [x] 后端 API 完整
- [x] 多媒体源支持
- [x] 多跟踪器支持
- [x] 多提示方式
- [x] 实时监控

## 🔧 已修复的问题

### 1. 视频文件上传问题

**问题**: 前端上传视频文件到 `/api/v1/video/process_frame`，但该 API 期望图像文件

**解决方案**:

- 交互跟踪页面改用 `/api/v1/video/advanced/` 系列 API
- 前端实现客户端视频帧提取
- 使用 Canvas API 提取单帧发送到后端

### 2. API 路径不一致

**问题**: 文档中的 API 路径与实际实现不匹配

**解决方案**:

- 统一使用 `/api/v1/face/` (不是 `/api/v1/faces/`)
- 统一使用 `/api/v1/events/statistics` (不是 `/api/v1/events/stats`)
- 更新所有文档和前端代码

### 3. 导航链接缺失

**问题**: 各页面缺少统一导航栏

**解决方案**:

- 创建统一导航组件 (`navbar.html`)
- 所有页面引入导航组件
- 自动高亮当前页面

## 📈 系统架构图

```
┌─────────────────────────────────────────────────────────┐
│                      前端 Frontend                        │
├─────────────────────────────────────────────────────────┤
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐│
│  │ 控制台    │  │ 视频监控  │  │ 交互跟踪  │  │ 人员管理  ││
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘│
│  ┌──────────┐  ┌──────────┐  ┌──────────┐              │
│  │ 区域管理  │  │ 事件日志  │  │ 规则管理  │              │
│  └──────────┘  └──────────┘  └──────────┘              │
└─────────────────────────────────────────────────────────┘
                           │
                    HTTP / WebSocket
                           │
┌─────────────────────────────────────────────────────────┐
│                    后端 Backend API                       │
├─────────────────────────────────────────────────────────┤
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐│
│  │ Face API │  │ Zone API │  │Event API │  │ Rule API  ││
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘│
│  ┌──────────┐  ┌──────────────────────────────────────┐│
│  │Video API │  │ Advanced Tracking API                 ││
│  └──────────┘  └──────────────────────────────────────┘│
└─────────────────────────────────────────────────────────┘
                           │
                      数据处理层
                           │
┌─────────────────────────────────────────────────────────┐
│                   AI模型 & 服务层                         │
├─────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │ Face Service │  │ Zone Service │  │ Event Service│ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│  ┌──────────────┐  ┌────────────────────────────────┐ │
│  │Tracking Svc  │  │ AI Models (SAM/DINO/DeAOT/...)  │ │
│  └──────────────┘  └────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
                           │
                      数据持久化
                           │
┌─────────────────────────────────────────────────────────┐
│                    数据库 Database                        │
├─────────────────────────────────────────────────────────┤
│  人员库  │  区域配置  │  事件记录  │  规则配置  │  日志   │
└─────────────────────────────────────────────────────────┘
```

## 🎯 使用流程示例

### 场景 1：添加新人员并配置权限

1. **访问人员管理页面**

   ```
   http://localhost:8000/pages/face_management.html
   ```

2. **点击"添加人员"按钮**

3. **填写信息并上传照片**

   ```javascript
   FormData:
   - person_name: "张三"
   - files: [face1.jpg, face2.jpg]
   - role: "员工"
   - authorized_zones: ["办公区", "会议室"]
   ```

4. **系统处理**

   ```
   POST /api/v1/face/register
   → 人脸检测 → 特征提取 → 保存到数据库
   ```

5. **结果显示**
   - 列表中出现新人员
   - 显示注册时间和权限信息

### 场景 2：配置监控区域

1. **访问区域管理页面**

   ```
   http://localhost:8000/pages/zone_management.html
   ```

2. **点击"创建区域"**

3. **上传参考图片并绘制多边形**

4. **配置区域属性**

   ```javascript
   {
     name: "办公区入口",
     type: "intrusion_detection",
     authorized_persons: ["张三", "李四"],
     authorization_required: true
   }
   ```

5. **保存配置**
   ```
   POST /api/v1/zones/create
   ```

### 场景 3：创建告警规则

1. **访问规则管理页面**

   ```
   http://localhost:8000/pages/rule_management.html
   ```

2. **点击"创建规则"**

3. **配置规则**

   ```javascript
   {
     rule_id: "unauthorized_access_alert",
     event_type: "unauthorized_access",
     alert_level: "CRITICAL",
     message_template: "检测到未授权访问：{person_name}在{zone_name}"
   }
   ```

4. **启用规则**
   ```
   POST /api/v1/rules/create
   POST /api/v1/rules/{rule_id}/toggle
   ```

### 场景 4：实时视频监控

1. **访问视频监控页面**

   ```
   http://localhost:8000/pages/video_monitor.html
   ```

2. **建立 WebSocket 连接**

   ```javascript
   ws://localhost:8000/ws/video
   ```

3. **系统自动处理**

   - 人脸识别
   - 区域入侵检测
   - 规则匹配
   - 事件生成

4. **实时告警显示**
   - 检测框标注
   - 人脸识别结果
   - 区域违规提示
   - 事件记录

## 📝 总结

✅ **所有功能模块已完全实现**
✅ **前后端 API 完全对应**
✅ **导航系统统一完整**
✅ **数据模型清晰规范**
✅ **功能交互流畅**

PowerGuard V2 系统提供了完整的智能视频监控解决方案，所有承诺的功能都已在前后端完整实现，可以投入使用。

