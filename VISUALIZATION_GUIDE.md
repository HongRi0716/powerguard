# PowerGuard V2 可视化功能指南

本文档说明 PowerGuard V2 前端的可视化功能，包括如何显示分割掩码、区域标注和身份识别等信息。

## 🎨 可视化功能概览

PowerGuard V2 前端支持以下可视化功能：

### 1. ✅ 检测框绘制
- **绿色框**：正常授权的目标
- **红色框**：未授权进入限制区域的目标
- **边框宽度**：3像素，清晰可见

### 2. ✅ 分割掩码显示
- **支持格式**：
  - Polygon 格式：多边形轮廓
  - Binary mask：base64 编码的二值图
- **显示效果**：半透明绿色覆盖层（透明度 30%）
- **适用场景**：使用 SAM2 跟踪器时返回分割掩码

### 3. ✅ 区域标注
- **区域边界**：橙色多边形边框（透明度 80%）
- **区域填充**：半透明橙色（透明度 20%）
- **区域名称**：显示在区域中心
- **显示时机**：启用区域监控时自动显示

### 4. ✅ 身份识别标签
- **跟踪ID**：显示为 `ID:1`, `ID:2` 等
- **人脸识别**：显示识别出的人名，如 `张三`、`Unknown`
- **类别标签**：显示目标类别，如 `person`、`car`
- **置信度**：显示检测置信度，如 `85%`

### 5. ✅ 授权状态指示
- **图标标识**：
  - ✅ 已授权进入
  - 🚫 未授权进入
- **颜色编码**：
  - 绿色背景：授权状态
  - 红色背景：未授权状态
- **详细信息**：显示每个区域的授权状态

## 📊 数据流程

### 后端 → 前端数据格式

```json
{
  "detection_count": 2,
  "event_count": 1,
  "detections": [
    {
      "box": [100, 200, 300, 400],
      "confidence": 0.85,
      "tracker_id": 1,
      "class_name": "person",
      "face_id": "张三",
      "zones": ["entrance"],
      "zone_authorization": {
        "entrance": true
      },
      "mask": {
        "polygon": [[110, 210], [120, 220], ...],
        // 或
        "data": "base64编码的掩码图像"
      }
    }
  ],
  "zones": [
    {
      "name": "entrance",
      "polygon": [[50, 50], [200, 50], [200, 200], [50, 200]],
      "authorized_persons": ["张三", "李四"]
    }
  ],
  "events": [...]
}
```

## 🎯 绘制流程

### 步骤 1: 绘制区域（底层）

```javascript
// 1. 绘制区域多边形
zones.forEach((zone) => {
  ctx.beginPath();
  ctx.moveTo(zone.polygon[0][0], zone.polygon[0][1]);
  for (let i = 1; i < zone.polygon.length; i++) {
    ctx.lineTo(zone.polygon[i][0], zone.polygon[i][1]);
  }
  ctx.closePath();
  
  // 填充和边框
  ctx.fillStyle = "rgba(255, 165, 0, 0.2)";
  ctx.fill();
  ctx.strokeStyle = "rgba(255, 165, 0, 0.8)";
  ctx.stroke();
  
  // 区域名称
  ctx.fillText(zone.name, centerX, centerY);
});
```

### 步骤 2: 绘制分割掩码（中层）

```javascript
// 2. 绘制分割掩码
detections.forEach((det) => {
  if (det.mask) {
    if (det.mask.polygon) {
      // Polygon 格式
      ctx.beginPath();
      ctx.moveTo(mask.polygon[0][0], mask.polygon[0][1]);
      for (let i = 1; i < mask.polygon.length; i++) {
        ctx.lineTo(mask.polygon[i][0], mask.polygon[i][1]);
      }
      ctx.closePath();
      ctx.fillStyle = "rgba(0, 255, 0, 0.3)";
      ctx.fill();
    } else if (det.mask.data) {
      // Base64 图像格式
      const img = new Image();
      img.onload = () => {
        ctx.globalAlpha = 0.4;
        ctx.drawImage(img, box[0], box[1], width, height);
        ctx.globalAlpha = 1.0;
      };
      img.src = `data:image/png;base64,${det.mask.data}`;
    }
  }
});
```

### 步骤 3: 绘制检测框和标签（顶层）

```javascript
// 3. 绘制检测框
detections.forEach((det) => {
  // 根据授权状态选择颜色
  let boxColor = "#00ff00"; // 默认绿色
  if (det.zone_authorization) {
    const hasUnauthorized = Object.values(det.zone_authorization)
      .some(auth => !auth);
    if (hasUnauthorized) {
      boxColor = "#ff0000"; // 未授权 - 红色
    }
  }
  
  // 绘制边框
  ctx.strokeStyle = boxColor;
  ctx.lineWidth = 3;
  ctx.strokeRect(x1, y1, width, height);
  
  // 构建标签
  let labels = [];
  if (det.tracker_id) labels.push(`ID:${det.tracker_id}`);
  if (det.face_id) labels.push(det.face_id);
  if (det.class_name) labels.push(det.class_name);
  if (det.confidence) labels.push(`${(det.confidence * 100).toFixed(0)}%`);
  if (det.zones) labels.push(`📍${det.zones.join(",")}`);
  
  const label = labels.join(" | ");
  
  // 绘制标签背景和文本
  ctx.fillStyle = bgColor;
  ctx.fillRect(x1, y1 - 20, labelWidth, 20);
  ctx.fillStyle = "#fff";
  ctx.fillText(label, x1 + 5, y1 - 5);
});
```

## 🖼️ 视觉效果示例

### 正常授权场景

```
┌─────────────────────────────────────┐
│  图像                                │
│                                     │
│  ┌────────── 区域:entrance ────┐   │
│  │ (橙色半透明区域)              │   │
│  │                               │   │
│  │  ┏━━━━━━━━━━━━━━━┓           │   │
│  │  ┃ ✅ ID:1 | 张三 | 85%       │   │
│  │  ┃ person | 📍entrance       │   │
│  │  ┃                            │   │
│  │  ┃   (绿色检测框)             │   │
│  │  ┃   (半透明绿色掩码)         │   │
│  │  ┗━━━━━━━━━━━━━━━┛           │   │
│  └───────────────────────────────┘   │
└─────────────────────────────────────┘
```

### 未授权告警场景

```
┌─────────────────────────────────────┐
│  图像                                │
│                                     │
│  ┌─ 区域:restricted_area ───────┐   │
│  │ (橙色半透明区域)              │   │
│  │                               │   │
│  │  ┏━━━━━━━━━━━━━━━━━━┓       │   │
│  │  ┃ 🚫 ID:2 | Unknown | 92%   │   │
│  │  ┃ person | 📍restricted     │   │
│  │  ┃                            │   │
│  │  ┃   (红色检测框)             │   │
│  │  ┃   (半透明绿色掩码)         │   │
│  │  ┗━━━━━━━━━━━━━━━━━━┛       │   │
│  └───────────────────────────────┘   │
└─────────────────────────────────────┘
```

## 📋 检测结果列表

```
┌─────────────────────────────────────┐
│  检测结果                            │
├─────────────────────────────────────┤
│ ✅ 目标 1 | ID: 1 | 类别: person    │
│    置信度: 85.0% | 👤 张三          │
│    📍 entrance                      │
│    授权: entrance(✓)                │
│    (绿色左边框，浅绿背景)            │
├─────────────────────────────────────┤
│ 🚫 目标 2 | ID: 2 | 类别: person    │
│    置信度: 92.0% | 👤 Unknown       │
│    📍 restricted_area               │
│    授权: restricted_area(✗)         │
│    (红色左边框，浅红背景)            │
└─────────────────────────────────────┘
```

## ⚙️ 启用/禁用功能

### 前端控制

```html
<!-- 功能开关 -->
<input type="checkbox" id="enableFace" checked />
<label>人脸识别</label>

<input type="checkbox" id="enableZone" checked />
<label>区域监控</label>

<input type="checkbox" id="enableEvent" checked />
<label>事件检测</label>
```

### 配置说明

| 功能 | 启用时显示 | 禁用时效果 |
|------|-----------|-----------|
| **人脸识别** | 显示人脸ID | 不显示人脸信息 |
| **区域监控** | 显示区域边界、授权状态 | 不显示区域相关信息 |
| **事件检测** | 生成事件记录 | 不生成事件 |

## 🎨 颜色方案

| 元素 | 颜色 | 说明 |
|------|------|------|
| **正常检测框** | `#00ff00` (绿色) | 授权或无区域限制 |
| **告警检测框** | `#ff0000` (红色) | 未授权进入限制区域 |
| **区域边界** | `rgba(255, 165, 0, 0.8)` (橙色) | 区域多边形边框 |
| **区域填充** | `rgba(255, 165, 0, 0.2)` (浅橙) | 区域内部半透明填充 |
| **分割掩码** | `rgba(0, 255, 0, 0.3)` (浅绿) | 目标分割掩码 |
| **标签背景（正常）** | `rgba(0, 255, 0, 0.8)` (绿色) | 标签背景 |
| **标签背景（告警）** | `rgba(255, 0, 0, 0.8)` (红色) | 告警标签背景 |
| **标签文本** | `#ffffff` (白色) | 标签文字 |

## 🔧 配置后端返回数据

### 确保返回完整信息

```python
# backend/api/rest/video.py

# 返回格式
return {
    "detection_count": len(detections),
    "detections": [
        {
            "box": [x1, y1, x2, y2],
            "confidence": 0.85,
            "tracker_id": 1,
            "class_name": "person",
            "face_id": "张三",  # 需要启用人脸识别
            "zones": ["entrance"],  # 需要启用区域监控
            "zone_authorization": {
                "entrance": True
            },
            "mask": {...}  # 使用 SAM2 时返回
        }
    ],
    "zones": [  # 需要启用区域监控
        {
            "name": "entrance",
            "polygon": [[x1, y1], [x2, y2], ...],
            "authorized_persons": ["张三"]
        }
    ],
    "events": [...]
}
```

## 📝 使用示例

### 完整使用流程

```javascript
// 1. 用户选择图像
<input type="file" id="videoInput" accept="image/*,video/*" />

// 2. 配置检测参数
const config = {
  textPrompt: "person",
  threshold: 0.3,
  enableFace: true,
  enableZone: true,
  enableEvent: true
};

// 3. 调用 API 处理
const result = await api.processFrame(file, config);

// 4. 显示结果
displayResults(result);
// → 自动绘制：区域 + 掩码 + 检测框 + 标签

// 5. 结果列表中显示详细信息
// → 授权状态、人脸ID、区域信息
```

## ✨ 特色功能

### 1. 智能颜色编码
- 自动根据授权状态改变检测框颜色
- 直观识别安全威胁

### 2. 分层渲染
- 区域（底层） → 掩码（中层） → 检测框（顶层）
- 保证可视化信息清晰不遮挡

### 3. 完整信息展示
- Canvas 绘制 + 文本列表
- 双重展示，信息完整

### 4. 响应式设计
- 支持不同尺寸图像
- 自动缩放和适配

---

**总结**：PowerGuard V2 前端**完全支持**分割掩码、区域标注和身份识别的可视化显示！🎉

所有功能都已实现，只需后端返回相应数据即可自动渲染。

