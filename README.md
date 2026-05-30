# Academic Document Review System

多模态学术出版文档审校系统

## 系统架构

### 前端 (Next.js 14 + Fabric.js)
- PDF逐层渲染（文本层、图片层、矢量层分离）
- 版面分析结果的可视化编辑（拖动调整、合并/拆分）
- WebSocket实时光标同步
- Operational Transformation (OT) 协作编辑

### 后端 (Python + FastAPI)
- 文档解析管道：pdfplumber + pymupdf
- 版面分析：LayoutLMv3（Triton部署）
- 公式识别：pix2tex（Triton部署）
- 引文追踪：GNN图构建
- 版本对比：Myers算法

### 数据库
- **PostgreSQL**: 审校记录、用户数据、版本历史
- **Neo4j**: 章节关系图、引用网络

## 快速开始

### 使用 Docker Compose

```bash
docker-compose up -d
```

### 本地开发

#### 前端
```bash
cd frontend
npm install
npm run dev
```

#### 后端
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## API 文档

启动后访问 `http://localhost:8000/docs` 查看 Swagger 文档

## 核心功能

### 1. 文档上传与解析
```
POST /api/documents/upload
Content-Type: multipart/form-data
```

**双栏布局检测与阅读顺序拓扑排序：**
- 自动检测分栏（使用 scipy.signal.find_peaks 分析x坐标直方图）
- 基于最近分栏中心距离分配词语到对应分栏
- 先按分栏索引排序，每分栏内按纵坐标排序，无坐标阈值聚类
- 支持任意栏数的文档

### 2. 版面分析
```
POST /api/documents/{document_id}/analyze
```

### 3. 公式识别
```
POST /api/analysis/equation/recognize?model=auto&enable_multi_line=true
```

**多模型支持与cases环境重组：**
- `model`: `auto` (自动选择) / `pix2tex` (单行) / `pix2tex_multiline` (多行结构)
- `enable_multi_line`: 启用多行公式拆分识别
- `\begin{cases}` 环境处理流程：
  1. 水平投影拆分多行公式
  2. 按左/右/中对齐分类表达式和条件
  3. 重组为完整 cases 环境

### 4. 引文追踪
```
GET /api/analysis/citations/{document_id}?page=1&page_size=100&use_neo4j=true
```

**增量构建与查询优化：**
- 文档 > 10 页自动启用增量构建（每10页一个子图）
- 跨子图引用专门检测和处理
- Neo4j 查询使用 `USING INDEX` 提示和 page 范围过滤
- Chunk 元数据节点支持断点续处理

### 5. 导出 Word
```
POST /api/export/documents/{document_id}/docx
```

### 6. 版本对比
```
GET /api/export/documents/{document_id}/diff
```

## WebSocket 事件

### 连接
```javascript
const socket = io('ws://localhost:8000');
```

### 加入文档
```javascript
socket.emit('join-document', { documentId, userId, userName });
```

### 事件列表
- `user-joined`: 用户加入
- `user-left`: 用户离开
- `cursor-update`: 光标位置更新
- `operation`: 操作变换
- `comment`: 评论
- `selection`: 文本选择

## 项目结构

```
.
├── frontend/                 # Next.js 前端
│   ├── app/                 # App Router 页面
│   ├── components/          # React 组件
│   ├── lib/                 # 工具函数和状态
│   └── styles/              # 样式文件
├── backend/                  # FastAPI 后端
│   └── app/
│       ├── api/             # API 路由
│       ├── core/            # 核心配置
│       ├── models/          # SQLAlchemy 模型
│       ├── schemas/         # Pydantic 模型
│       ├── services/        # 业务逻辑服务
│       └── websocket/       # WebSocket 处理
├── triton/                   # Triton 模型部署
│   └── models/
│       ├── layoutlmv3/
│       ├── pix2tex/
│       └── pix2tex_multiline/
├── database/                 # 数据库初始化脚本
│   ├── postgres/
│   └── neo4j/
└── docker/                   # Docker 配置
```

## 技术栈

| 模块 | 技术 |
|------|------|
| 前端框架 | Next.js 14 |
| UI 渲染 | Fabric.js |
| PDF 处理 | PDF.js |
| 状态管理 | Zustand |
| 后端框架 | FastAPI |
| WebSocket | python-socketio |
| PDF 解析 | pdfplumber, PyMuPDF |
| 推理服务 | Triton Inference Server |
| 关系数据库 | PostgreSQL |
| 图数据库 | Neo4j |
| 模型 | LayoutLMv3, pix2tex |
