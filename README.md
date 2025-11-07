# PowerGuard V2 - 智能视频监控系统

基于前后端分离架构的全时空巡检天眼系统，集成目标检测、跟踪、人脸识别、区域监控和事件告警功能。

## 🎯 主要特性

- **前后端完全分离**：Backend 基于 FastAPI，Frontend 基于原生 HTML/CSS/JavaScript
- **模块化架构**：清晰的服务层、API 层、核心功能层分离
- **多模型支持**：
  - 目标检测：OWLv2、GroundingDINO
  - 目标跟踪：ByteTrack、DeAOT、SAM2
  - 人脸识别：InsightFace
- **实时监控**：WebSocket 实时视频流处理
- **区域管理**：支持多边形区域定义和授权管理
- **事件告警**：智能事件检测和分类告警

## 📁 项目结构

```
powerGuardV2/
├── backend/                 # 后端代码
│   ├── api/                # API 接口层
│   │   ├── rest/          # REST API
│   │   └── websocket/     # WebSocket 接口
│   ├── core/              # 核心功能模块
│   ├── models/            # AI 模型封装 (新整理 ⭐)
│   │   ├── detection/     # 🎯 检测模型 (OWLv2, GroundingDINO)
│   │   ├── segmentation/  # ✂️ 分割模型 (SAM)
│   │   ├── tracking/      # 🎬 跟踪模型 (Tracker, DeAOT, SAM2)
│   │   └── face/          # 👤 人脸识别
│   ├── services/          # 业务服务层
│   └── main.py            # 主入口
├── frontend/              # 前端代码
│   └── web/
│       ├── css/           # 样式文件
│       ├── js/            # JavaScript 文件
│       ├── pages/         # 功能页面
│       └── index.html     # 主页
├── configs/               # 配置文件
│   ├── app_config.yaml   # 主配置
│   └── system_configs/   # 系统配置
├── data/                 # 数据目录
│   ├── checkpoints/     # 模型权重
│   ├── events/          # 事件数据
│   └── faces/           # 人脸数据
└── deot/                # DeAOT 完整实现
```

## 🚀 快速开始

### 1. 环境准备

**Python 环境：**

```bash
# 推荐使用 Python 3.9+
conda create -n powerguard python=3.10
conda activate powerguard
```

**安装依赖：**

```bash
cd powerGuardV2/backend
pip install -r requirements.txt
```

### 2. 配置文件

编辑 `configs/app_config.yaml` 设置：

- 模型路径
- 设备选择（CPU/GPU）
- 检测阈值
- 其他参数

### 3. 启动后端服务

```bash
cd backend
python main.py
```

服务将在 http://localhost:8000 启动

### 4. 访问前端

打开浏览器访问：http://localhost:8000

或直接访问各功能页面：

- 控制台：`/`
- 视频监控：`/pages/video_monitor.html`
- 身份管理：`/pages/face_management.html`
- 区域管理：`/pages/zone_management.html`
- 事件日志：`/pages/event_log.html`

## 📚 API 文档

启动服务后访问：http://localhost:8000/docs

FastAPI 自动生成的交互式 API 文档。

## 🔧 配置说明

### 模型配置

1. **OWLv2**（文本引导检测）：

   - 自动从 HuggingFace 下载
   - 需要 `transformers` 库

2. **GroundingDINO**（可选）：

   - 需要手动下载权重文件
   - 配置路径在 `app_config.yaml`

3. **人脸识别**：
   - InsightFace 模型：`buffalo_l.onnx`
   - 放置在 `data/checkpoints/` 目录

### 区域配置

编辑 `configs/system_configs/zones.yaml`：

```yaml
zones:
  my_zone:
    type: "restricted"
    polygon: [[x1, y1], [x2, y2], ...]
    authorization_required: true
    authorized_persons: ["person1", "person2"]
```

### 告警配置

编辑 `configs/system_configs/alerts.yaml` 自定义告警规则。

## 🎨 前端功能

### 控制台

- 系统状态监控
- 统计数据展示
- 最近事件列表
- 快速操作入口

### 视频监控

- 上传图像/视频
- 实时目标检测
- 多功能开关（人脸识别、区域监控、事件检测）
- 可视化结果展示

### 身份管理

- 添加/删除人员
- 批量上传人脸照片
- 角色和权限管理

### 区域管理

- 查看所有监控区域
- 区域信息配置
- 授权人员管理

### 事件日志

- 事件列表查看
- 筛选和搜索
- 事件分类统计

## 🔌 API 接口

### REST API

- `POST /api/v1/video/detect` - 目标检测
- `POST /api/v1/video/process_frame` - 完整处理流程
- `GET /api/v1/face/list` - 获取人脸列表
- `POST /api/v1/face/register` - 注册人脸
- `GET /api/v1/zones/list` - 获取区域列表
- `POST /api/v1/zones/create` - 创建区域
- `GET /api/v1/events/list` - 获取事件列表

### WebSocket

- `ws://localhost:8000/ws/video` - 实时视频流处理

消息格式：

```json
{
  "type": "frame",
  "data": "base64_encoded_image",
  "config": {
    "text_prompt": "person",
    "threshold": 0.3,
    "enable_face": true,
    "enable_zone": true,
    "enable_event": true
  }
}
```

## 🛠️ 开发说明

### 添加新的 REST API

1. 在 `backend/api/rest/` 创建新文件
2. 使用 FastAPI 的 `APIRouter`
3. 在 `main.py` 中注册路由

### 添加新的服务

1. 在 `backend/services/` 创建服务类
2. 在 `main.py` 的 `startup_event` 中初始化
3. 注入到需要的 API 模块

### 前端开发

- 使用 `js/api.js` 中的 API 客户端
- 遵循现有的 HTML/CSS 风格
- 响应式设计，支持移动端

## 📝 注意事项

1. **权重文件**：本项目不包含模型权重文件，需要单独下载
2. **GPU 支持**：推荐使用 CUDA GPU 以获得最佳性能
3. **内存需求**：多模型同时运行需要较大内存（建议 16GB+）
4. **浏览器兼容**：推荐使用 Chrome/Edge/Firefox 最新版本

## 📚 文档

### 📖 [完整文档索引](DOCUMENTATION_INDEX.md) ⭐ **推荐查看**

> 20+ 篇文档的完整导航，按功能和用户类型分类

### 核心文档

- **[运行逻辑说明](RUNTIME_LOGIC.md)** - 🌟 简明易懂的系统运行逻辑（推荐阅读）
- **[架构设计](ARCHITECTURE.md)** - 详细的架构和数据流转
- **[功能评估](FEATURE_ASSESSMENT.md)** - ⭐ 各功能模块完善度评估（重要参考）
- **[可视化指南](VISUALIZATION_GUIDE.md)** - 前端可视化功能说明
- **[安装指南](INSTALL.md)** - 详细的安装和配置说明
- **[快速开始](QUICKSTART.md)** - 快速上手指南
- **[跟踪器配置](TRACKER_GUIDE.md)** - ByteTrack/DeAOT/SAM2 配置指南
- **[功能对比](FEATURES_COMPARISON.md)** - PowerGuard V2 vs 原版功能对比
- **[项目总结](PROJECT_SUMMARY.md)** - 项目架构和设计说明

### 模块文档

- **[Models 模块文档](backend/models/README.md)** - 🆕 AI 模型完整说明（新整理）
- **[Face 模块文档](backend/models/face/README.md)** - 人脸识别功能详解
- **[模型权重说明](WEIGHTS_README.md)** - 权重下载和配置
- **[DeAOT 设置指南](DEOT_SETUP_GUIDE.md)** - 🆕 DeAOT 模块配置和故障排除

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📄 许可

本项目遵循 MIT 许可证。

## 🔗 相关链接

- OWLv2: https://huggingface.co/google/owlv2-base-patch16
- GroundingDINO: https://github.com/IDEA-Research/GroundingDINO
- InsightFace: https://github.com/deepinsight/insightface
- SAM2: https://github.com/facebookresearch/segment-anything-2
- ByteTrack: https://github.com/ifzhang/ByteTrack

---

**PowerGuard V2** - 让视频监控更智能 🚀
