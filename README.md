# 🎭 人脸识别监控系统 (Face Recognition System)

基于 **Python (FastAPI + Face Recognition)** 和 **Vue 3** 的全栈人脸识别监控系统。支持实时视频监控、拍照/上传录入人脸、系统日志记录、管理系统面板等功能。采用消息队列+多线程架构，确保视频流畅同时实现高效识别。

---

## 🌟 主要功能

1.  **用户认证系统**：
    *   注册与登录（统一管理员身份，无角色区分）
    *   密码使用 PBKDF2-SHA256 加密存储，绝不保存明文
    *   进入管理系统时需要二次密码验证

2.  **实时视频监控**：
    *   MJPEG 流技术实时传输摄像头画面到网页
    *   自动识别已录入的人脸并用彩色方框标注

3.  **人脸管理**：
    *   支持拍照录入和上传图片录入
    *   管理页面可查看所有人脸（姓名+头像）
    *   支持彻底删除（数据库 + 图片文件 + 内存特征同时移除）

4.  **系统日志**：
    *   自动记录：识别事件、人脸录入/删除、用户登录/注册
    *   日志按日期存储在 `logs/` 文件夹（JSON 格式）
    *   管理页面实时查看日志

5.  **管理系统面板**：
    *   统计卡片（已录入人脸数、系统用户数、今日识别数）
    *   人脸管理列表（显示头像+姓名，支持删除）
    *   系统日志查看器

---

## ⚡️ 架构亮点（2026新版）

1. **消息队列+多线程架构**：
    - 主线程只负责采集和推送视频帧，极致流畅（30fps+）
    - 识别采用「时间驱动截图」：每 3 秒截取一帧送后台计算（识别慢也不影响视频）
    - 识别线程异步处理，自动节流，永不阻塞视频
    - 识别和拍照录入都在后台队列中处理，互不影响
2. **前后端分离，体验极佳**：
    - 视频画面画彩色方框（绿色=已知，红色=未知）
    - 识别结果在左侧侧边栏独立展示，支持多个人脸同时显示
    - 侧边栏每 1.5 秒自动刷新（识别后台约每 3 秒更新一次），体验类似门禁大屏
3. **健壮性与安全性**：
    - 所有线程均有异常保护，后端不会因识别崩溃
    - 识别线程自愈机制，异常后自动重启
    - 密码加密、二次验证、日志全记录

---

## 📂 项目结构

```
Face recognition/
├── docker-compose.yml  # Docker 编排（仅 MySQL 服务）
├── .env                # 环境变量配置（数据库密码等，不入 Git）
├── .gitignore          # Git 忽略规则
├── camera.py           # 摄像头控制与人脸识别逻辑
├── database.py         # SQLAlchemy ORM 模型定义（从 .env 读取配置）
├── main.py             # FastAPI 后端（14个API接口）
├── create_tables.py    # 初始化数据库表脚本
├── faces/              # 已录入的人脸图片
├── logs/               # 系统日志（按日期分文件）
├── mysql_data/         # MySQL 数据持久化目录（Docker 挂载，不入 Git）
├── web_ui/             # Vue 3 前端
│   └── src/
│       ├── router/     # 路由配置（登录拦截）
│       └── views/      # 页面组件
│           ├── Login.vue           # 登录页
│           ├── FaceMonitor.vue     # 监控页
│           └── AdminDashboard.vue  # 管理系统页
│       └── App.vue       # 根组件（路由画框）
└── README.md
```

---

## 🛠️ 环境准备

> 本项目采用 **混合部署模式**：MySQL 运行在 Docker 容器中，Python 后端运行在本机。

### 0. 前置要求

*   **Docker Desktop**：已安装并正在运行（[下载地址](https://www.docker.com/products/docker-desktop/)）
*   **Python 3.9+**：已安装（推荐 conda 环境）
*   **Node.js 18+**：已安装

### 1. 配置环境变量

项目根目录已有 `.env` 文件，按需修改数据库配置：

```dotenv
# .env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=你的数据库密码
DB_NAME=face_db
```

> ⚠️ `.env` 文件包含敏感信息，已在 `.gitignore` 中排除，**不会上传到 Git**。

### 2. 启动 MySQL（Docker）

```bash
# 首次启动（自动拉取镜像、创建 face_db 数据库）
docker compose up -d

# 查看运行状态
docker compose ps

# 查看 MySQL 日志（确认启动完成）
docker compose logs -f db
```

*   MySQL 数据存储在 `./mysql_data/` 目录，容器删除后数据不丢失
*   `docker-compose.yml` 会自动读取 `.env` 中的 `DB_PASSWORD` 作为 root 密码
*   首次启动会自动创建 `face_db` 数据库，无需手动建库

### 3. 后端 (Python)

安装依赖库（推荐使用 conda 环境）：

```bash
pip install fastapi uvicorn opencv-python face_recognition numpy python-multipart sqlalchemy pymysql passlib python-dotenv
```

> ⚠️ dlib 推荐安装 CPU 版本以避免 CUDA 兼容问题：
> ```bash
> conda install dlib=20.0.0=cpu_py39* -c conda-forge
> ```

初始化数据库表：
```bash
python create_tables.py
```

### 4. 前端 (Node.js)

```bash
cd web_ui
npm install
```

---

## 🚀 运行方法

### 1. 启动 MySQL（Docker）

```bash
docker compose up -d
```

### 2. 启动后端

```bash
python main.py
```
*   后端地址：`http://localhost:8000`
*   API 文档：`http://localhost:8000/docs`

### 2. 启动前端

```bash
cd web_ui
npm run dev
```
*   前端地址：`http://localhost:5173`

### 4. 使用流程

1. 打开 `http://localhost:5173`，注册账号并登录
2. 进入监控页面，点击"开始监控"开启摄像头
3. 录入人脸（拍照或上传）
4. 点击右上角"管理系统"按钮进入管理页面（需重新输入密码）
5. 管理页面可查看统计、管理人脸、查看日志

---

## 🚀 体验效果

1. 打开 `http://localhost:5173`，注册账号并登录
2. 进入监控页面，点击“开始监控”开启摄像头
3. 录入人脸（拍照或上传）
4. 识别时，**视频画面显示彩色方框**，不显示名字
5. **识别结果在左侧侧边栏实时显示**，支持多个人脸同时出现（后台约每 3 秒更新一次）
6. 管理系统可查看统计、管理人脸、查看日志

---

## 📋 API 接口列表

| 接口 | 方法 | 说明 |
|------|------|------|
| `/video_feed` | GET | 实时视频流 |
| `/stop_video` | GET | 停止监控 |
| `/camera_status` | GET | 摄像头状态 |
| `/register_camera` | POST | 拍照录入人脸 |
| `/register_upload` | POST | 上传图片录入 |
| `/register` | POST | 用户注册 |
| `/login` | POST | 用户登录 |
| `/verify_password` | POST | 密码二次验证 |
| `/api/stats` | GET | 统计数据 |
| `/api/faces` | GET | 人脸列表 |
| `/api/face_image/{id}` | GET | 人脸头像图片 |
| `/api/faces/{id}` | DELETE | 删除人脸 |
| `/api/logs` | GET | 系统日志 |
| `/api/recognized` | GET | 获取当前识别结果（侧边栏轮询） |

---


### 后端 (Python)
1.  **生成器 (Generator)**: `yield` 实现视频流持续传输
2.  **密码哈希 (PBKDF2)**: 单向加密，无法从哈希值还原密码
3.  **CORS 跨域**: 前端(5173)和后端(8000)端口不同，需要配置 CORSMiddleware
4.  **文件日志系统**: JSON 格式按日期存储，读写 logs/ 文件夹

### 前端 (Vue 3)
1.  **Composition API**: `<script setup>` + `ref()` 响应式数据
2.  **Vue Router**: 路由守卫实现登录拦截
3.  **Axios**: 异步 HTTP 请求（async/await）
4.  **组件通信**: 密码验证弹窗的状态管理


