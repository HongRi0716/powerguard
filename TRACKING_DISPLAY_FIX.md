# 视频跟踪显示问题深度分析与修复

## 问题现象

1. ❌ **初始标注点框在跟踪初始化后依然显示**
2. ❌ **无法显示跟踪掩码（mask overlay）**
3. ❌ **无法显示历史轨迹（trajectory）**

## 根本原因分析

### 原因 1：跟踪器实现不完整 🔴

**问题定位：**

- `DeAOTTracker.track()` 和 `SAM2Tracker.track()` 是占位实现
- 这两个方法只返回原始 detections，**不更新 mask 数据**

```python
# powerGuardV2/backend/models/tracking/deaot_tracker.py line 149-176
def track(self, frame: np.ndarray, detections: sv.Detections) -> sv.Detections:
    """更新跟踪"""
    if not self.tracker:
        logger.warning("跟踪器未初始化")
        return detections  # ❌ 直接返回

    try:
        # DeAOT 跟踪逻辑
        # 目前返回原始检测结果
        return detections  # ❌ 占位实现，没有mask！
    except Exception as e:
        logger.error(f"DeAOT 跟踪失败: {e}")
        return detections
```

**影响：**

- 跟踪更新时，detections.mask = None
- 导致无法生成 mask_overlay
- 导致无法计算 center（center 依赖 mask）

### 原因 2：track_frame API 缺少分割步骤 🔴

**问题定位：**
`/api/v1/video/advanced/track_frame` 端点的处理流程：

```python
# powerGuardV2/backend/api/rest/video.py line 829-837 (修复前)
result = tracking_service.process_frame(
    frame=frame,
    text_prompt=None,      # ❌ 不执行检测
    enable_face=False,
    enable_zone=False,
    enable_event=False
)

detections = result.get("detections")
# ❌ 没有为跟踪结果生成mask
# ❌ 直接使用跟踪器返回的detections（mask=None）
```

**数据流分析：**

```
初始化 → SAM分割生成mask → tracker.initialize(masks) ✅
  ↓
下一帧 → tracker.track() → 返回detections（mask=None） ❌
  ↓
API返回 → detections.mask = None
  ↓
前端 → 无法显示mask_overlay和轨迹 ❌
```

### 原因 3：center 和 mask_overlay 生成依赖 mask 🔴

**问题定位：**

```python
# powerGuardV2/backend/api/rest/video.py line 850-857 (修复前)
if detections.mask is not None and i < len(detections.mask):
    mask = detections.mask[i]
    if mask.sum() > 0:
        ys, xs = np.where(mask > 0)
        obj_info["center"] = [int(xs.mean()), int(ys.mean())]  # ❌ 不会执行
        obj_info["area"] = int(mask.sum())

# line 861-877 (修复前)
if detections.mask is not None and len(detections) > 0:
    # ...生成mask_overlay
    # ❌ 不会执行
```

**结果：**

- 返回的 objects 中没有 center 字段
- 返回的 mask_overlay 为空字符串
- 前端无法绘制轨迹和掩码

### 原因 4：前端 redrawCanvas 总是绘制初始标注 🔴

**问题定位：**

```javascript
// powerGuardV2/frontend/web/js/video-processing.js (修复前)
function redrawCanvas() {
  if (videoSource) {
    ctx.drawImage(videoSource, 0, 0, canvas.width, canvas.height);
  }

  // ❌ 总是绘制points和boxes，即使跟踪已初始化
  points.forEach((p) => drawPoint(p.x, p.y, p.label));
  boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
}
```

**影响：**

- 即使在`initializeTracking()`中清空了 points 和 boxes
- clearMarkers()调用 redrawCanvas()时会重新绘制
- 导致初始标注一直显示

## 完整修复方案 ✅

### 修复 1：在 track_frame 中补充 mask 生成

**文件：** `powerGuardV2/backend/api/rest/video.py`

```python
@router.post("/advanced/track_frame")
async def track_frame_advanced(request: TrackingUpdateRequest):
    """跟踪下一帧（高级模式）"""
    # ... 执行跟踪 ...
    detections = result.get("detections")

    # ✅ 如果检测结果没有mask，使用分割服务生成
    if len(detections) > 0 and (detections.mask is None or len(detections.mask) == 0):
        logger.debug("跟踪结果缺少mask，尝试使用分割服务生成")
        if tracking_service.segmentor and tracking_service.segmentor.is_available():
            try:
                masks = []
                for i in range(len(detections)):
                    box = detections.xyxy[i]
                    mask = tracking_service.segmentor.segment_from_box(frame, box)
                    if mask is not None:
                        if isinstance(mask, np.ndarray):
                            if mask.ndim == 3:
                                mask = mask[0]
                            masks.append(mask)
                    else:
                        masks.append(np.zeros(frame.shape[:2], dtype=bool))

                if len(masks) > 0:
                    detections.mask = np.array(masks)
                    logger.debug(f"成功为 {len(masks)} 个对象生成mask")
            except Exception as e:
                logger.warning(f"生成mask失败: {e}")
```

**原理：**

- 跟踪器返回的 detections 只有 box 和 tracker_id
- 使用 SAM 分割模块为每个 box 生成 mask
- 更新 detections.mask

### 修复 2：添加 center 降级方案

**文件：** `powerGuardV2/backend/api/rest/video.py`

```python
# 准备返回的对象信息
for i in range(len(detections)):
    obj_info = {
        "id": int(detections.tracker_id[i]) if detections.tracker_id is not None else i,
        "box": detections.xyxy[i].tolist(),
        "confidence": float(detections.confidence[i]) if detections.confidence is not None else 1.0
    }

    # ✅ 添加掩码信息（如果有）
    center_calculated = False
    if detections.mask is not None and i < len(detections.mask):
        mask = detections.mask[i]
        if mask.sum() > 0:
            ys, xs = np.where(mask > 0)
            obj_info["center"] = [int(xs.mean()), int(ys.mean())]
            obj_info["area"] = int(mask.sum())
            center_calculated = True

    # ✅ 降级方案：使用box中心
    if not center_calculated:
        box = detections.xyxy[i]
        center_x = int((box[0] + box[2]) / 2)
        center_y = int((box[1] + box[3]) / 2)
        obj_info["center"] = [center_x, center_y]
        box_width = int(box[2] - box[0])
        box_height = int(box[3] - box[1])
        obj_info["area"] = box_width * box_height
```

**原理：**

- 优先使用 mask 计算准确的 center
- 如果没有 mask，使用 box 几何中心作为降级方案
- 确保 center 字段始终存在

### 修复 3：修复前端 redrawCanvas 逻辑

**文件：** `powerGuardV2/frontend/web/js/video-processing.js`

```javascript
function redrawCanvas() {
  if (videoSource) {
    ctx.drawImage(videoSource, 0, 0, canvas.width, canvas.height);
  } else {
    ctx.fillStyle = "#1a1a1a";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  }

  // ✅ 只在未初始化跟踪时绘制初始标注
  if (!trackingInitialized) {
    points.forEach((p) => drawPoint(p.x, p.y, p.label));
    boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
  }
}
```

**原理：**

- 添加`trackingInitialized`检查
- 跟踪初始化后不再绘制初始标注
- 彻底解决点框残留问题

### 修复 4：前端轨迹和掩码绘制（已完成）

**文件：** `powerGuardV2/frontend/web/js/video-processing.js`

**关键功能：**

1. ✅ `trackingHistory` - 保存每个对象的历史位置
2. ✅ `drawTrackingTrajectories()` - 绘制彩色轨迹线
3. ✅ `displayMaskOverlay()` - 显示半透明掩码
4. ✅ 在`initializeTracking()`后清空 points 和 boxes

## 数据流（修复后）

```
初始化：
用户标注 → API检测 → SAM生成mask → tracker.initialize(masks) ✅

第1帧跟踪：
视频帧 → tracker.track() → detections(mask=None)
       → SAM补充mask → detections(mask=✅)
       → 计算center ✅ → mask_overlay ✅
       → 前端显示轨迹 ✅ + 掩码 ✅

第2-N帧跟踪：
视频帧 → tracker.track() → detections(只有box和tracker_id)
       → SAM补充mask ✅ → detections(完整数据)
       → center + mask_overlay ✅
       → trackingHistory累积 → 绘制轨迹 ✅
```

## 验证清单

测试步骤：

1. ✅ 上传视频文件
2. ✅ 标注对象（点或框）
3. ✅ 点击"初始化跟踪"
   - 检查：初始标注是否消失？
   - 检查：是否显示彩色掩码？
4. ✅ 点击"播放"
   - 检查：是否显示跟踪框（绿色）？
   - 检查：是否显示彩色掩码叠加？
   - 检查：是否显示移动轨迹（彩色线条）？
5. ✅ 检查浏览器 Console
   - 应该看到：`成功为 N 个对象生成mask`
   - 不应该看到：`跟踪结果缺少mask` 警告

## 性能影响

**额外开销：**

- 每帧调用 SAM 分割：约 50-100ms/对象
- 对于 2 个对象：约 100-200ms/帧

**优化建议：**

1. 降低跟踪帧率（如 15fps 而不是 30fps）
2. 使用更快的 SAM 变体（如 mobile_sam）
3. 异步处理分割（前端不等待 mask 完成）

## 已知限制

1. **跟踪器占位实现**
   - DeAOT 和 SAM2 跟踪器未完全实现
   - 当前依赖 ByteTrack + SAM 补充
2. **性能开销**

   - 每帧都要重新分割，计算量较大
   - 适合离线处理或低帧率场景

3. **掩码质量**
   - 依赖 SAM 的分割质量
   - 可能不如原生视频分割模型

## 未来改进

1. **实现完整的 DeAOT/SAM2 视频跟踪**
   - 利用视频时序信息
   - 减少每帧分割开销
2. **添加掩码缓存机制**

   - 只在跟踪 ID 变化时重新分割
   - 平滑插值中间帧掩码

3. **支持实时视频跟踪**
   - 优化分割速度
   - GPU 批处理加速

## 总结

通过以上修复：

- ✅ 解决了初始标注残留问题
- ✅ 实现了掩码显示
- ✅ 实现了轨迹显示
- ✅ 提供了降级方案确保鲁棒性

关键是在 track_frame API 中**补充 mask 生成**，确保每帧返回完整的检测数据。
