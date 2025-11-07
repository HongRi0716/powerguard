# DeAOT 模块设置指南

## 🎯 问题说明

如果你看到以下错误：

```
WARNING - DeAOT 模块不可用: No module named 'deot'
WARNING - DeAOT 模块不可用: No module named 'aot_tracker'
```

这表示 DeAOT 跟踪模块未正确配置。

---

## ✅ 解决方案

### 方案 1：使用 ByteTrack（推荐）

PowerGuardV2 默认使用 ByteTrack 作为跟踪器，它不需要额外的 DeAOT 依赖。

**配置文件**: `configs/app_config.yaml`

```yaml
tracker:
  type: "bytetrack" # 使用 ByteTrack
  track_activation_threshold: 0.25
  lost_track_buffer: 30
  minimum_matching_threshold: 0.8
  frame_rate: 30
```

### 方案 2：配置 DeAOT 模块

如果你需要使用 DeAOT 跟踪功能：

#### 步骤 1: 检查目录结构

确保以下目录存在：

```
powerGuardV2/
├── deot/                    # DeAOT 完整实现
│   ├── __init__.py         # ✅ 已更新
│   ├── aot_tracker.py
│   └── aot/
│       ├── __init__.py     # ✅ 已更新
│       ├── networks/
│       ├── utils/
│       └── ...
```

#### 步骤 2: 验证 Python 路径

运行以下命令检查：

```python
import sys
import os

# 检查 deot 路径
deot_path = os.path.abspath('powerGuardV2/deot')
print(f"DeAOT 路径: {deot_path}")
print(f"路径存在: {os.path.exists(deot_path)}")

# 尝试导入
sys.path.insert(0, deot_path)
try:
    from deot.aot_tracker import AOTTracker, get_aot
    print("✅ DeAOT 导入成功!")
except ImportError as e:
    print(f"❌ DeAOT 导入失败: {e}")
```

#### 步骤 3: 安装依赖

DeAOT 需要额外的依赖：

```bash
pip install torch torchvision
pip install opencv-python
pip install scikit-image
pip install supervision
```

#### 步骤 4: 下载模型权重

DeAOT 需要预训练权重：

```bash
cd powerGuardV2/deot/ckpt/

# 下载 DeAOT 权重 (示例)
# 实际下载地址请参考 DeAOT 官方文档
wget https://your-model-url/DeAOTB_PRE_YTB_DAV.pth
```

#### 步骤 5: 更新配置

编辑 `configs/app_config.yaml`:

```yaml
tracker:
  type: "deaot" # 使用 DeAOT
  checkpoint_path: "deot/ckpt/DeAOTB_PRE_YTB_DAV.pth"
  device: "cuda"
  long_term_mem_gap: 9999
  max_len_long_term: 9999
```

---

## 🔍 故障排除

### 问题 1: 导入路径错误

**症状**: `ModuleNotFoundError: No module named 'deot'`

**解决**:

1. 确保在项目根目录运行程序
2. 检查 `deot/__init__.py` 是否存在
3. 验证 Python 路径配置

### 问题 2: AOT 子模块导入失败

**症状**: `ImportError: cannot import name 'build_vos_model'`

**解决**:

1. 检查 `deot/aot/__init__.py` 是否存在
2. 确保 `deot/aot/networks/` 目录完整
3. 验证所有必需的文件都存在

### 问题 3: 权重文件缺失

**症状**: `FileNotFoundError: [Errno 2] No such file or directory: 'xxx.pth'`

**解决**:

1. 下载相应的权重文件
2. 将权重放在 `deot/ckpt/` 目录
3. 更新配置文件中的路径

---

## 📊 当前状态

### 已完成的修复

- ✅ 更新 `deot/__init__.py`，添加路径配置
- ✅ 更新 `deot/aot/__init__.py`，导出核心模块
- ✅ 更新 `backend/models/tracking/tracker.py`，改进导入逻辑
- ✅ 添加双重导入机制（deot + tracking\_\_备用）
- ✅ 改进错误提示和日志

### 默认行为

系统现在会：

1. 首先尝试从 `deot/` 导入 AOTTracker
2. 如果失败，尝试从 `backend/models/tracking__/` 导入
3. 如果都失败，使用 ByteTrack 或基本跟踪模式
4. 记录详细的错误信息以便调试

---

## 🎯 推荐配置

### 对于大多数用户

**使用 ByteTrack（无需 DeAOT）**:

```yaml
# configs/app_config.yaml
tracker:
  type: "bytetrack"
  track_activation_threshold: 0.25
  lost_track_buffer: 30
  minimum_matching_threshold: 0.8
  frame_rate: 30
```

**优势**:

- ✅ 无需额外依赖
- ✅ 快速且稳定
- ✅ 适合实时应用
- ✅ 开箱即用

### 对于研究用户

**使用 DeAOT（需要配置）**:

```yaml
# configs/app_config.yaml
tracker:
  type: "deaot"
  checkpoint_path: "deot/ckpt/DeAOTB_PRE_YTB_DAV.pth"
  device: "cuda"
  long_term_mem_gap: 9999
  max_len_long_term: 9999
```

**优势**:

- ✅ 更准确的跟踪
- ✅ 支持视频分割
- ✅ 长期记忆能力
- ⚠️ 需要额外配置

---

## 📝 验证安装

运行测试脚本验证配置：

```bash
cd powerGuardV2/backend
python -c "
import sys
import os

# 添加路径
sys.path.insert(0, os.path.abspath('..'))

# 测试导入
try:
    from deot import AOTTracker, get_aot, DEAOT_AVAILABLE
    print(f'✅ DeAOT 可用: {DEAOT_AVAILABLE}')
    if DEAOT_AVAILABLE:
        print('✅ AOTTracker 导入成功')
        print('✅ get_aot 函数可用')
    else:
        print('⚠️ DeAOT 不可用，但模块已加载')
except Exception as e:
    print(f'❌ 导入失败: {e}')
    print('💡 建议使用 ByteTrack 作为替代')
"
```

---

## 🔗 相关文档

- [TRACKER_GUIDE.md](TRACKER_GUIDE.md) - 跟踪器配置指南
- [deot/README.md](deot/README.md) - DeAOT 详细文档
- [INSTALL.md](INSTALL.md) - 完整安装指南

---

## 📞 获取帮助

如果问题仍未解决：

1. 检查日志文件中的详细错误信息
2. 参考 [FEATURE_ASSESSMENT.md](FEATURE_ASSESSMENT.md) 了解功能状态
3. 提交 Issue 并附上：
   - 错误日志
   - 配置文件
   - 系统环境信息

---

**最后更新**: 2025-11-07  
**状态**: ✅ DeAOT 模块配置已优化
