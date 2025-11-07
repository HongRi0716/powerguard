# PowerGuard V2 模型权重状态

## 📦 已下载的权重文件

所有必需的模型权重已成功从 PowerGuard 项目复制到 `data/checkpoints/` 目录：

### ✅ 必需权重

- **InsightFace 人脸识别模型**
  - `buffalo_l.onnx` (172 MB)
  - 位置: `data/checkpoints/buffalo_l.onnx`

### ✅ 可选权重

- **GroundingDINO 文本引导检测**

  - `groundingdino_swint_ogc.pth` (664 MB)
  - `GroundingDINO/GroundingDINO_SwinT_OGC.py` (配置)
  - 位置: `data/checkpoints/`

- **SAM (Segment Anything Model)**

  - `sam_vit_b_01ec64.pth` (358 MB)
  - 位置: `data/checkpoints/sam_vit_b_01ec64.pth`

- **SAM2 跟踪分割模型**

  - `sam2.1_hiera_base_plus.pt` (309 MB)
  - 位置: `data/checkpoints/sam2.1_hiera_base_plus.pt`

- **DeAOT 跟踪模型**
  - `R50_DeAOTL_PRE_YTB_DAV.pth` (225 MB)
  - 位置: `data/checkpoints/R50_DeAOTL_PRE_YTB_DAV.pth`

## 🤖 HuggingFace 模型

以下模型在首次运行时会自动从 HuggingFace 下载：

- **OWLv2** (`google/owlv2-base-patch16`) - 文本引导目标检测
  - 缓存位置: `~/.cache/huggingface/hub/`

## 📊 下载统计

```
下载成功: 1
本地复制: 4
已存在跳过: 4
下载失败: 0
总计权重: ~1.7 GB
```

## 🚀 使用说明

1. **权重位置**: 所有权重统一存放在 `data/checkpoints/` 目录
2. **自动下载**: OWLv2 模型会在首次运行时自动下载
3. **权限要求**: 确保程序有读写 `data/` 目录的权限

## 📋 模型用途

| 模型          | 用途         | 大小  | 状态        |
| ------------- | ------------ | ----- | ----------- |
| InsightFace   | 人脸识别     | 172MB | ✅ 已下载   |
| OWLv2         | 目标检测     | ~2GB  | 🤖 自动下载 |
| GroundingDINO | 文本引导检测 | 664MB | ✅ 已下载   |
| SAM           | 图像分割     | 358MB | ✅ 已下载   |
| SAM2          | 跟踪分割     | 309MB | ✅ 已下载   |
| DeAOT         | 视频跟踪     | 225MB | ✅ 已下载   |

## 🔧 配置说明

模型配置位于 `configs/app_config.yaml`：

```yaml
# 检测配置
detection:
  type: "owlv2" # 或 groundingdino

# 人脸识别配置
face:
  recognizer:
    model_path: "data/checkpoints/buffalo_l.onnx"

# 跟踪器配置
tracker:
  type: "bytetrack" # 可选: bytetrack, deaot, sam2
  # SAM2 配置（当 type=sam2 时使用）
  sam2:
    model_type: "sam2.1_hiera_base_plus"
    checkpoint_path: "data/checkpoints/sam2.1_hiera_base_plus.pt"
```

## 💡 注意事项

1. **磁盘空间**: 确保至少有 3GB 可用磁盘空间
2. **网络连接**: 首次运行需要下载 OWLv2 模型 (~2GB)
3. **GPU 推荐**: 如使用 GroundingDINO/SAM，建议使用 GPU
4. **模型兼容**: 所有权重均与 PowerGuard V2 兼容

## 🎯 下一步

现在您可以：

1. **启动服务器**: `python scripts/start_server.bat` (Windows) 或 `python scripts/start_server.sh` (Linux/Mac)
2. **访问界面**: 打开浏览器访问 `http://localhost:8000`
3. **开始使用**: 享受完整的 PowerGuard V2 功能！

---

_权重下载日期: 2025-11-07_
_总权重大小: ~1.7 GB_
