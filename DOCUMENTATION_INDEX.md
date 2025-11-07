# PowerGuard V2 - 文档索引

## 📚 文档导航

本项目包含完整的文档体系，按层级和功能分类如下：

---

## 🏠 项目概览

### 📖 [README.md](README.md) ⭐ **必读**
> 项目主文档，包含快速开始、功能介绍和基本使用说明

**内容**:
- 项目简介和主要特性
- 快速开始指南
- 项目结构说明
- API 接口概览
- 相关链接

**适合**: 所有用户，特别是首次接触项目的开发者

---

## 🚀 快速上手文档

### 📘 [QUICKSTART.md](QUICKSTART.md) ⭐ **推荐新手**
> 5分钟快速上手指南，适合快速体验项目

**内容**:
- 最简安装步骤
- 一键启动命令
- 快速测试方法
- 常见问题解决

**适合**: 想要快速体验系统的用户

### 📗 [INSTALL.md](INSTALL.md)
> 详细的安装和配置说明

**内容**:
- 完整的环境准备
- 依赖安装步骤
- 配置文件详解
- 模型权重下载
- 多平台安装指南

**适合**: 需要完整部署系统的用户

### 📙 [WEIGHTS_README.md](WEIGHTS_README.md)
> 模型权重文件说明和下载指南

**内容**:
- 所有模型权重列表
- 下载方式和脚本
- 权重文件说明
- 存储位置要求

**适合**: 需要下载模型权重的用户

---

## 🏗️ 架构与设计

### 📕 [ARCHITECTURE.md](ARCHITECTURE.md) ⭐ **重要**
> 系统架构详细设计文档

**内容**:
- 前后端分离架构
- 模块层次结构
- 数据流转图
- 核心组件说明
- 技术栈介绍

**适合**: 需要深入理解系统架构的开发者

### 📔 [RUNTIME_LOGIC.md](RUNTIME_LOGIC.md) ⭐ **推荐阅读**
> 🌟 系统运行逻辑说明，简明易懂

**内容**:
- 请求处理流程
- 模块交互逻辑
- 数据处理流程
- 实时处理机制

**适合**: 想要理解系统工作原理的所有用户

### 📓 [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md)
> 项目总结文档

**内容**:
- 项目背景和目标
- 技术选型说明
- 设计理念
- 实现亮点

**适合**: 了解项目全貌和设计思路

---

## 🎯 功能模块文档

### 📘 [FEATURE_ASSESSMENT.md](FEATURE_ASSESSMENT.md) ⭐ **重要参考**
> ⭐ 各功能模块完善度评估

**内容**:
- 前端功能完善度 (90%)
- 后端功能完善度 (85%)
- API 接口完善度 (95%)
- 各模块详细评分
- 改进建议

**适合**: 了解当前开发状态和功能覆盖

### 📗 [FEATURES_COMPARISON.md](FEATURES_COMPARISON.md)
> PowerGuard V2 vs 原版功能对比

**内容**:
- V2 新增功能
- 架构改进对比
- 性能提升说明
- 迁移指南

**适合**: 从旧版本迁移的用户

### 📙 [TRACKER_GUIDE.md](TRACKER_GUIDE.md)
> 跟踪器配置和使用指南

**内容**:
- ByteTrack 配置
- DeAOT 配置
- SAM2 配置
- 性能对比
- 最佳实践

**适合**: 需要配置跟踪功能的用户

### 📕 [VISUALIZATION_GUIDE.md](VISUALIZATION_GUIDE.md)
> 前端可视化功能说明

**内容**:
- 控制台功能
- 视频监控界面
- 数据可视化
- 交互操作说明

**适合**: 使用前端界面的用户

---

## 🔧 模块专项文档

### 📂 Models 模块

#### 📘 [backend/models/README.md](backend/models/README.md) ⭐ **重要**
> Models 模块完整文档（新整理）

**内容**:
- 新的目录结构说明
- 检测/分割/跟踪/人脸四大模块
- 统一导入接口
- 使用示例和最佳实践
- 依赖管理

**适合**: 使用或开发 AI 模型的开发者

#### 📗 [backend/models/REORGANIZATION_SUMMARY.md](backend/models/REORGANIZATION_SUMMARY.md)
> Models 模块重组总结

**内容**:
- 重组前后对比
- 文件移动清单
- 导入路径更新
- 迁移建议

**适合**: 需要了解模块重组细节的开发者

#### 📙 [backend/models/STRUCTURE.txt](backend/models/STRUCTURE.txt)
> Models 目录结构可视化

**内容**:
- ASCII 树状结构图
- 文件功能说明
- 统计信息
- 导入示例

**适合**: 快速浏览目录结构

### 👤 Face 模块

#### 📘 [backend/models/face/README.md](backend/models/face/README.md)
> 人脸识别模块文档

**内容**:
- 模块组件说明
- 快速开始指南
- 配置说明
- 常见问题解决
- 项目集成方法

**适合**: 使用人脸识别功能的开发者

### 🎬 DeAOT 模块

#### 📘 [deot/README.md](deot/README.md)
> DeAOT 主文档

**内容**:
- DeAOT 介绍
- 安装和使用
- Gradio 界面说明
- API 接口

**适合**: 使用 DeAOT 跟踪功能的用户

#### 📗 [deot/aot/README.md](deot/aot/README.md)
> AOT 核心实现文档

**内容**:
- AOT 算法说明
- 训练和评估
- 模型配置

**适合**: 需要深入了解 AOT 算法的研究者

#### 📙 [deot/sam/README.md](deot/sam/README.md)
> SAM 集成文档

**内容**:
- SAM 模型说明
- 使用方法
- 示例代码

**适合**: 使用 SAM 分割功能的开发者

---

## 📝 开发与维护

### 📘 [CHANGELOG.md](CHANGELOG.md)
> 更新日志

**内容**:
- 版本历史
- 功能更新
- Bug 修复
- 重大变更

**适合**: 跟踪项目更新的用户

### 📗 [IMPROVEMENTS_LOG.md](IMPROVEMENTS_LOG.md)
> 改进日志

**内容**:
- 详细的改进记录
- 性能优化
- 代码重构
- 功能增强

**适合**: 了解项目演进过程

---

## 📊 文档分类速查

### 按用户类型

#### 🌟 新手用户
1. [README.md](README.md) - 项目概览
2. [QUICKSTART.md](QUICKSTART.md) - 快速开始
3. [RUNTIME_LOGIC.md](RUNTIME_LOGIC.md) - 运行逻辑

#### 👨‍💻 开发者
1. [ARCHITECTURE.md](ARCHITECTURE.md) - 系统架构
2. [backend/models/README.md](backend/models/README.md) - 模型模块
3. [FEATURE_ASSESSMENT.md](FEATURE_ASSESSMENT.md) - 功能评估

#### 🔧 运维部署
1. [INSTALL.md](INSTALL.md) - 安装指南
2. [WEIGHTS_README.md](WEIGHTS_README.md) - 权重下载
3. [TRACKER_GUIDE.md](TRACKER_GUIDE.md) - 配置指南

### 按功能模块

#### 🎯 检测功能
- [backend/models/README.md](backend/models/README.md) - 检测模型说明

#### ✂️ 分割功能
- [backend/models/README.md](backend/models/README.md) - 分割模型说明
- [deot/sam/README.md](deot/sam/README.md) - SAM 文档

#### 🎬 跟踪功能
- [TRACKER_GUIDE.md](TRACKER_GUIDE.md) - 跟踪器配置
- [deot/README.md](deot/README.md) - DeAOT 文档
- [backend/models/README.md](backend/models/README.md) - 跟踪模型说明

#### 👤 人脸识别
- [backend/models/face/README.md](backend/models/face/README.md) - 人脸模块文档

#### 🖥️ 前端界面
- [VISUALIZATION_GUIDE.md](VISUALIZATION_GUIDE.md) - 可视化指南

---

## 🔍 快速查找

### 我想要...

| 需求 | 推荐文档 |
|------|---------|
| 快速启动系统 | [QUICKSTART.md](QUICKSTART.md) |
| 了解系统架构 | [ARCHITECTURE.md](ARCHITECTURE.md) |
| 配置模型 | [INSTALL.md](INSTALL.md), [WEIGHTS_README.md](WEIGHTS_README.md) |
| 使用 API | [README.md](README.md) - API 接口部分 |
| 配置跟踪器 | [TRACKER_GUIDE.md](TRACKER_GUIDE.md) |
| 使用人脸识别 | [backend/models/face/README.md](backend/models/face/README.md) |
| 理解运行流程 | [RUNTIME_LOGIC.md](RUNTIME_LOGIC.md) |
| 查看功能完成度 | [FEATURE_ASSESSMENT.md](FEATURE_ASSESSMENT.md) |
| 了解模块结构 | [backend/models/README.md](backend/models/README.md) |
| 前端使用说明 | [VISUALIZATION_GUIDE.md](VISUALIZATION_GUIDE.md) |

---

## 📈 文档统计

### 文档数量
- **主文档**: 11 个
- **模块文档**: 6 个
- **技术文档**: 3 个
- **总计**: 20+ 个

### 覆盖范围
- ✅ 快速开始 (100%)
- ✅ 架构设计 (100%)
- ✅ 功能说明 (100%)
- ✅ 安装部署 (100%)
- ✅ 开发指南 (90%)
- ✅ API 文档 (自动生成)

---

## 🎓 学习路径推荐

### 初学者路径
```
1. README.md (项目概览)
   ↓
2. QUICKSTART.md (快速开始)
   ↓
3. RUNTIME_LOGIC.md (理解运行逻辑)
   ↓
4. VISUALIZATION_GUIDE.md (使用前端)
```

### 开发者路径
```
1. README.md (项目概览)
   ↓
2. ARCHITECTURE.md (系统架构)
   ↓
3. backend/models/README.md (模型模块)
   ↓
4. FEATURE_ASSESSMENT.md (功能评估)
   ↓
5. INSTALL.md (详细安装)
```

### 部署运维路径
```
1. INSTALL.md (安装指南)
   ↓
2. WEIGHTS_README.md (下载权重)
   ↓
3. TRACKER_GUIDE.md (配置跟踪器)
   ↓
4. README.md (启动系统)
```

---

## 📞 获取帮助

- **常见问题**: 查看各模块 README 的"常见问题"部分
- **API 文档**: 启动服务后访问 http://localhost:8000/docs
- **问题反馈**: 提交 Issue 到项目仓库

---

## 🔄 文档更新

**最后更新**: 2025-11-07  
**文档版本**: 2.0  
**项目版本**: PowerGuard V2

### 最近更新
- ✅ 2025-11-07: 新增 Models 模块完整文档
- ✅ 2025-11-07: 创建文档索引
- ✅ 2025-11-07: 整理目录结构

---

**📚 持续完善中，欢迎反馈！**

