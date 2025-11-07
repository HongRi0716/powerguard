# 跟踪器使用指南

PowerGuard V2 支持三种跟踪器，可根据需求选择。

## 跟踪器对比

| 特性 | ByteTrack | DeAOT | SAM2 |
|------|-----------|-------|------|
| **类型** | 目标跟踪 | 视频目标跟踪 | 分割+跟踪 |
| **速度** | ⚡⚡⚡ 最快 | ⚡⚡ 中等 | ⚡ 较慢 |
| **精度** | ⭐⭐⭐ 良好 | ⭐⭐⭐⭐ 很好 | ⭐⭐⭐⭐⭐ 最好 |
| **内存** | 💾 低 | 💾💾 中等 | 💾💾💾 高 |
| **依赖** | supervision | deot模块 | SAM2库 |
| **权重** | 不需要 | 需要 | 需要 |
| **适用场景** | 实时多目标跟踪 | 视频分析 | 高精度分割跟踪 |

## 配置方法

### 方式 1: 使用 ByteTrack（默认，推荐）

**特点**：
- ✅ 无需额外权重
- ✅ 实时性能优秀
- ✅ 适合多目标场景

**配置**：

```yaml
# configs/app_config.yaml
tracker:
  type: "bytetrack"
  track_activation_threshold: 0.25
  lost_track_buffer: 30
  minimum_matching_threshold: 0.8
  frame_rate: 30
  device: "cuda"
```

### 方式 2: 使用 DeAOT

**特点**：
- ✅ 视频目标跟踪专用
- ✅ 精度更高
- ❌ 需要预训练权重

**下载权重**：

```bash
# 下载 DeAOT 预训练权重
wget https://github.com/yoxu515/aot-benchmark/releases/download/v1.0/R50_DeAOTL_PRE_YTB_DAV.pth \
  -O data/checkpoints/R50_DeAOTL_PRE_YTB_DAV.pth
```

**配置**：

```yaml
# configs/app_config.yaml
tracker:
  type: "deaot"
  checkpoint_path: "data/checkpoints/R50_DeAOTL_PRE_YTB_DAV.pth"
  device: "cuda"
```

### 方式 3: 使用 SAM2

**特点**：
- ✅ 最高精度
- ✅ 同时提供分割掩码
- ❌ 计算量大
- ❌ 需要SAM2库和权重

**安装 SAM2**：

```bash
# 方式1：从源码安装
git clone https://github.com/facebookresearch/segment-anything-2.git
cd segment-anything-2
pip install -e .

# 方式2：使用 pip（如果可用）
pip install sam2
```

**下载权重**：

```bash
# 下载 SAM2 权重
# 访问：https://github.com/facebookresearch/segment-anything-2/releases
# 下载 sam2.1_hiera_base_plus.pt 到 data/checkpoints/
```

**配置**：

```yaml
# configs/app_config.yaml
tracker:
  type: "sam2"
  model_type: "sam2.1_hiera_base_plus"
  checkpoint_path: "data/checkpoints/sam2.1_hiera_base_plus.pt"
  device: "cuda"
```

## 使用建议

### 场景 1: 实时监控（推荐 ByteTrack）

```yaml
tracker:
  type: "bytetrack"
  frame_rate: 30  # 30 FPS
```

**适用于**：
- 实时视频流处理
- 多摄像头并发
- 资源受限环境

### 场景 2: 视频分析（推荐 DeAOT）

```yaml
tracker:
  type: "deaot"
  checkpoint_path: "data/checkpoints/R50_DeAOTL_PRE_YTB_DAV.pth"
```

**适用于**：
- 录像回放分析
- 目标行为分析
- 高精度要求

### 场景 3: 精细分割（推荐 SAM2）

```yaml
tracker:
  type: "sam2"
  model_type: "sam2.1_hiera_base_plus"
```

**适用于**：
- 需要精确分割边界
- 复杂场景分析
- 离线处理

## 性能优化

### ByteTrack 优化

```yaml
tracker:
  type: "bytetrack"
  track_activation_threshold: 0.3  # 提高阈值减少误检
  lost_track_buffer: 20  # 减少缓冲提升速度
```

### DeAOT 优化

```yaml
tracker:
  type: "deaot"
  checkpoint_path: "data/checkpoints/R50_DeAOTL_PRE_YTB_DAV.pth"
  device: "cuda"  # 使用 GPU 加速
```

### SAM2 优化

```yaml
tracker:
  type: "sam2"
  model_type: "sam2.1_hiera_tiny"  # 使用更小的模型
  device: "cuda"
```

## API 使用

所有跟踪器使用统一的接口，无需修改代码：

```python
# 在 tracking_service 中自动选择配置的跟踪器
result = tracking_service.process_frame(
    frame=frame,
    text_prompt="person",
    threshold=0.3
)

# 检测结果自动包含跟踪ID
detections = result["detections"]
for i in range(len(detections)):
    tracker_id = detections.tracker_id[i]  # 跟踪ID
    box = detections.xyxy[i]  # 边界框
```

## 切换跟踪器

切换跟踪器很简单，只需修改配置文件：

```bash
# 1. 编辑配置文件
vim configs/app_config.yaml

# 2. 修改 tracker.type
tracker:
  type: "bytetrack"  # 改为 "deaot" 或 "sam2"

# 3. 重启服务
python backend/main.py
```

## 故障排除

### ByteTrack 不工作

**问题**：跟踪ID不连续

**解决**：
```yaml
tracker:
  lost_track_buffer: 50  # 增加缓冲时间
  minimum_matching_threshold: 0.7  # 降低匹配阈值
```

### DeAOT 初始化失败

**问题**：找不到模块

**解决**：
```bash
# 确保 deot 目录存在
ls -la powerGuardV2/deot

# 检查权重文件
ls -la data/checkpoints/R50_DeAOTL_PRE_YTB_DAV.pth
```

### SAM2 内存溢出

**问题**：CUDA out of memory

**解决**：
```yaml
# 使用更小的模型
tracker:
  model_type: "sam2.1_hiera_tiny"  # 或 small

# 或使用 CPU
tracker:
  device: "cpu"
```

## 进阶配置

### 多跟踪器混合（未来支持）

```yaml
# 计划支持：不同场景使用不同跟踪器
tracker_modes:
  realtime:
    type: "bytetrack"
  analysis:
    type: "deaot"
  segmentation:
    type: "sam2"
```

---

**选择建议**：
- 🚀 **快速启动**：使用 ByteTrack（默认）
- 📊 **视频分析**：使用 DeAOT
- 🎯 **最高精度**：使用 SAM2

如有问题，请查看日志或提交 Issue。

