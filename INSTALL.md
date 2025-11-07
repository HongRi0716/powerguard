# PowerGuard V2 安装指南

## 系统要求

- **操作系统**：Windows 10/11, Ubuntu 20.04+, macOS 12+
- **Python**：3.9 或更高版本
- **内存**：最少 8GB RAM（推荐 16GB+）
- **GPU**（可选）：NVIDIA GPU with CUDA 11.8+

## 安装步骤

### 1. 克隆或下载项目

```bash
cd powerGuardV2
```

### 2. 创建 Python 虚拟环境

**使用 conda（推荐）：**

```bash
conda create -n powerguard python=3.10
conda activate powerguard
```

**使用 venv：**

```bash
python -m venv venv

# Linux/Mac
source venv/bin/activate

# Windows
venv\Scripts\activate
```

### 3. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

**如果使用 GPU：**

```bash
# CUDA 11.8
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118

# CUDA 12.1
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
```

**如果只使用 CPU：**

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

### 4. 下载模型权重

#### 4.1 OWLv2（自动下载）

首次运行时会自动从 HuggingFace 下载。

如果网络不好，可以手动下载：

```bash
# 使用 HuggingFace CLI
huggingface-cli download google/owlv2-base-patch16
```

#### 4.2 InsightFace 人脸识别模型

下载 `buffalo_l.onnx`：

```bash
# 方式1：使用 insightface 包
python -c "import insightface; insightface.model_zoo.get_model('buffalo_l')"

# 方式2：手动下载
# 从 https://github.com/deepinsight/insightface/releases 下载
# 放置到: data/checkpoints/buffalo_l.onnx
```

#### 4.3 GroundingDINO（可选）

如果需要使用 GroundingDINO：

```bash
# 1. 下载配置文件
wget https://github.com/IDEA-Research/GroundingDINO/blob/main/groundingdino/config/GroundingDINO_SwinT_OGC.py \
  -O data/checkpoints/GroundingDINO/GroundingDINO_SwinT_OGC.py

# 2. 下载权重文件
wget https://github.com/IDEA-Research/GroundingDINO/releases/download/v0.1.0-alpha/groundingdino_swint_ogc.pth \
  -O data/checkpoints/groundingdino_swint_ogc.pth
```

### 5. 配置系统

编辑 `configs/app_config.yaml`：

```yaml
# 选择使用的模型
detection:
  type: "owlv2" # 或 "groundingdino"

# GPU/CPU 配置
owlv2:
  device: "cuda" # 或 "cpu"

# 人脸识别路径
face:
  recognizer:
    model_path: "data/checkpoints/buffalo_l.onnx"
```

### 6. 测试安装

```bash
# 检查依赖
python -c "import torch; print(f'PyTorch: {torch.__version__}')"
python -c "import transformers; print(f'Transformers: {transformers.__version__}')"
python -c "import fastapi; print(f'FastAPI: {fastapi.__version__}')"

# 启动服务
python backend/main.py
```

### 7. 访问系统

打开浏览器访问：http://localhost:8000

## 常见问题

### Q: 安装 PyTorch 时出错

**A:** 访问 https://pytorch.org/get-started/locally/ 选择合适的版本。

### Q: OWLv2 下载很慢

**A:** 设置 HuggingFace 镜像：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

### Q: InsightFace 安装失败

**A:** 尝试：

```bash
pip install insightface --no-deps
pip install onnxruntime-gpu  # 或 onnxruntime
```

### Q: CUDA out of memory

**A:**

1. 降低批处理大小
2. 使用更小的模型
3. 关闭不需要的功能（人脸识别、区域监控等）

### Q: 前端无法访问

**A:**

1. 检查防火墙设置
2. 确认后端服务已启动
3. 查看浏览器控制台错误信息

## 进阶配置

### 使用 Docker（未来支持）

```bash
docker build -t powerguard-v2 .
docker run -p 8000:8000 powerguard-v2
```

### 性能优化

1. **使用 GPU**：大幅提升检测速度
2. **调整检测阈值**：降低阈值提高召回率
3. **关闭不需要的功能**：减少计算负担
4. **使用更轻量级模型**：如 OWLv2-tiny

## 下一步

- 阅读 [README.md](README.md) 了解系统功能
- 查看 API 文档：http://localhost:8000/docs
- 尝试添加人脸和配置区域

---

如有问题，请提交 Issue 或查看项目文档。
