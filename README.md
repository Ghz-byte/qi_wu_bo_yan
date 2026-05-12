# 启物博言，以通古意

> 基于多视图图像的智能文物3D重建与AI解读系统

## 项目简介

本项目旨在构建一个完整的智慧博物馆系统：用户上传文物多视图图像并输入文物名称，即可获得高精度3D模型和文物背后的完整故事。

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 18 + Vite + TypeScript + Three.js |
| 后端 | FastAPI + Python 3.11 |
| 3D AI | 腾讯混元3D (hunyuan3D) 开源版 |
| LLM | Google Gemma 3 (4B/12B) |
| 数据库 | PostgreSQL + Neo4j + Milvus |
| 存储 | MinIO |
| DevOps | Docker + Docker Compose |

## 快速开始

### 1. 克隆项目

```bash
git clone <repo-url>
cd qi_wu_bo_yan
```

### 2. 启动开发环境 (Docker)

```bash
docker-compose -f docker/docker-compose.dev.yml up -d
```

### 3. 初始化数据库

```bash
cd backend
pip install -r requirements.txt
python ../scripts/init_db.py
```

### 4. 启动后端

```bash
uvicorn app.main:app --reload --port 8000
```

### 5. 启动前端

```bash
cd frontend
npm install
npm run dev
```

访问 http://localhost:3000 查看应用。

## 项目结构

```
qi_wu_bo_yan/
├── frontend/                 # React 前端应用
│   ├── src/
│   │   ├── components/      # 组件
│   │   ├── pages/           # 页面
│   │   ├── services/        # API 服务
│   │   └── types/           # TypeScript 类型
│   └── package.json
│
├── backend/                  # FastAPI 后端应用
│   ├── app/
│   │   ├── api/v1/         # API 路由
│   │   ├── core/           # 核心配置
│   │   ├── models/          # 数据模型
│   │   ├── services/       # 业务逻辑
│   │   └── main.py          # 入口
│   └── requirements.txt
│
├── scripts/                  # 工具脚本
│   ├── train_hunyuan3d.py  # 3D模型微调
│   ├── train_gemma.py       # LLM微调
│   ├── import_artifacts.py # 数据导入
│   ├── process_images.py    # 图像处理
│   └── utils/              # 共享工具
│
├── configs/                 # 训练配置
│   ├── train_hunyuan3d.yaml
│   └── train_gemma.yaml
│
├── dataset/                 # 数据集目录
│   ├── raw/                # 原始图像
│   ├── processed/          # 处理后数据
│   ├── sample_artifacts.json # 示例数据
│   └── README.md           # 数据集说明
│
├── models/                  # 模型文件
│   ├── hunyuan3d_finetuned/
│   └── gemma3_artifact_story_finetuned/
│
├── docs/                    # 文档
│   ├── api/                # API 文档
│   ├── design/             # 设计文档
│   └── manual/             # 开发手册
│
└── docker/                  # Docker 配置
```

## 功能模块

1. **多视图图像上传** - 上传文物多视图图像
2. **3D模型重建** - 基于混元3D从多视图重建3D模型
3. **3D模型查看** - Three.js交互式3D展示
4. **文物故事生成** - 基于Gemma + RAG生成文物故事
5. **知识图谱查询** - Neo4j知识图谱检索
6. **文物库管理** - 文物增删改查

## 文档

- [开发手册](docs/manual/development.md) - 环境搭建、开发指南
- [API 文档](docs/api/openapi.yaml) - REST API 详细说明
- [系统架构](docs/design/architecture.md) - 架构设计详解
- [数据集说明](dataset/README.md) - 数据格式和处理流程

## 训练配置

### 3D模型微调 (云端)

- 硬件: A100 40GB × 1
- 框架: PyTorch + DeepSpeed
- 预计时间: 48-72 小时

### LLM微调 (QLoRA)

- 硬件: A100 40GB × 1
- 框架: Hugging Face PEFT
- 预计时间: 6-10 小时

## 示例数据

项目提供了5件示例文物的数据：

```bash
# 导入示例数据
python scripts/import_artifacts.py \
    --source dataset/sample_artifacts.json \
    --format json
```

查看示例数据结构：
```json
{
  "artifact_id": "artifact_001",
  "name": "后母戊鼎",
  "dynasty": "商",
  "category": "青铜器",
  "images": [...],
  "story": "...",
  "source": "..."
}
```

## 许可证

MIT

## 联系方式

项目负责人: [待补充]
