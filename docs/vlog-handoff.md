# Vlog 集锦生成 — 现状与后续方案

> 本文档供新 session 交接使用，记录当前实现、架构决策、待办事项。

---

## 一、功能概述

**目标**：从猫咪监控视频中自动识别行为，筛选精彩片段，生成 30-60s 集锦视频，推送给主人。

**核心链路**：
```
视频 → 抽帧 → LLM 行为分析 → 筛选精彩片段 → ffmpeg 剪辑拼接 → 集锦视频 → App 播放
```

---

## 二、当前实现（已完成）

### 后端（`backend/`）

| 文件 | 职责 |
|------|------|
| `app/routers/vlog.py` | API 路由：`/vlog/analyze`、`/vlog/generate`、`/vlog/video/{filename}`、`/vlog/intervention/*` |
| `app/services/cat_monitor.py` | 行为分析：抽帧 → 帧间差分运动检测 → 并行 LLM 调用（mimo-v2-omni） |
| `app/services/video_editor.py` | 视频剪辑：ffmpeg 提取片段(5-10s) → 拼接(最多5段) → 加 BGM |
| `app/services/quota.py` | 配额限流（新增 `vlog` 类型） |
| `app/config.py` | MIMO 配置、Vlog 剪辑规则、配额、测试视频路径 |

### 前端（`src/`）

| 文件 | 职责 |
|------|------|
| `services/vlogAnalyzer.ts` | 调后端 `/api/vlog/generate` API |
| `screens/VlogScreen.tsx` | Vlog 页面：生成按钮 + hero 播放器 + 片段列表 |

### 关键配置

```bash
# backend/.env
MIMO_API_KEY=sk-xxx          # 多模态 LLM API Key（只存后端）
MIMO_BASE_URL=               # LLM 网关地址（OpenAI 兼容 base URL），按环境配置
MIMO_MODEL=xiaomi/mimo-v2-omni
TEST_VIDEO_PATH=             # 测试视频路径（空则自动查找 videos/test2.mp4）
QUOTA_VLOG_PER_DAY=1        # （已移除：集锦生成不限次数，LLM 成本由 LLM_DAILY_BUDGET 硬顶）
VLOG_MAX_CLIPS=5
VLOG_CLIP_MIN_SEC=5
VLOG_CLIP_MAX_SEC=10
VLOG_TOTAL_MIN_SEC=30
VLOG_TOTAL_MAX_SEC=60
```

### 已验证的测试

- ✅ 手机 App 调后端生成集锦（ADB 转发 `localhost:8000`）
- ✅ LLM 行为识别（playing/grooming/walking 等，置信度 85-95%）
- ✅ ffmpeg 剪辑拼接（4 片段 31s 集锦）
- ✅ 配额限流接口对接
- ✅ 同事代码合并（45 个提交，含 MiMo 接入、AI 工具箱、摄像头接入）

---

## 三、架构问题（待解决）

### 当前流程（仅限本地测试）

```
手机 App → localhost:8000（需本地启动后端）→ 读本地 videos/test2.mp4 → ffmpeg 剪辑
```

**问题**：真实 App 不能要求用户本地启动后端，云端没有测试视频文件。

### 方案 A：App 上传视频给后端（Demo 阶段，先实现）

```
手机 App 选视频 → POST /api/vlog/generate（FormData 上传视频）→ 后端分析剪辑 → 返回集锦 URL → App 播放
```

**改动**：

| 文件 | 改动 |
|------|------|
| `backend/app/routers/vlog.py` | `POST /vlog/generate` 改为 `UploadFile` 接收视频文件 |
| `src/services/vlogAnalyzer.ts` | 用 `FormData` 上传视频文件 |
| `src/screens/VlogScreen.tsx` | 从设备选视频（`expo-image-picker` 或 `expo-document-picker`） |
| `docker-compose.yml` | 加 `MIMO_API_KEY` 等环境变量 |

### 方案 B：云端视频存储（后续接摄像头）

```
摄像头 → 云端存储(S3/OSS) → 后端读取分析 → 剪辑 → App 播放
```

**改动**：后端从云存储读视频，而非上传。

### 部署到云容器

```bash
docker-compose up -d  # 后端含 ffmpeg
```

需要：
- 云服务器 / K8s 容器
- 环境变量：`MIMO_API_KEY`、`JWT_SECRET` 等
- 持久化卷：`/app/output/`（集锦视频）
- 域名 / HTTPS

---

## 四、当前分支状态

| 项目 | 状态 |
|------|------|
| **分支** | `feat/ai-vlog-monitor`（已推送到远程） |
| **远程** | `内网 GitLab（地址不公开）` |
| **合并** | 已合并同事的 `origin/master`（45 个提交，零冲突） |
| **未提交改动** | 无（已全部提交） |
| **待办** | 见下方 TODO |

---

## 五、TODO

### 优先级 P0（Demo 必需）

- [ ] **方案 A：视频上传** — 改 `POST /vlog/generate` 接收 `UploadFile`，前端传视频文件
- [ ] **前端选视频** — 集成 `expo-image-picker`（同事已装）或 `expo-document-picker` 选本地视频
- [ ] **后端上云** — `docker-compose up`，配置 `MIMO_API_KEY`，暴露端口
- [ ] **App 连云端** — `.env` 的 `EXPO_PUBLIC_API_BASE_URL` 改为云端地址

### 优先级 P1（生产化）

- [ ] **摄像头接入** — 同事已做 `feat/camera-access`，对接视频流
- [ ] **方案 B：云存储** — 视频存 S3/OSS，后端读取分析
- [ ] **配额限流实测** — 验证超限返回 429
- [ ] **异常告警** — `vomiting`/`anxious` 等触发告警推送（飞书/APP）
- [x] ~~远程干预接口~~ — 已废弃：远程安抚模块为纯 mock，已于 2026-10-10 整体移除

### 优先级 P2（优化）

- [ ] **并发 LLM 调用** — 当前已并行 3 路，可调优
- [ ] **快层运动检测** — 已实现帧间差分，阈值可调
- [ ] **BGM 优化** — 当前是 ffmpeg sine 合成，换真实音乐文件
- [ ] **单测** — `test_vlog_pipeline.py` 可作为参考

---

## 六、关键技术决策

| 决策 | 理由 |
|------|------|
| **LLM 用 mimo-v2-omni** | 支持图片输入（多模态），`mimo-v2.5-pro` 是纯文本不支持 |
| **API 格式用 Anthropic** | `/anthropic/v1/messages`，非 OpenAI 格式 |
| **ffmpeg 剪辑拼接**（非跳播） | 真实剪辑更专业，跳播只是 Demo 临时方案 |
| **快慢分离架构** | 运动检测过滤静止帧 → 减少 LLM 调用 → 提速 |
| **配额限流** | LLM API 有成本，防止滥用 |
| **配置优先级** | 环境变量 > `.env` > 默认值 |

---

## 七、开发环境快速启动

```bash
# 1. 启动后端（本地测试用）
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 2. 手机连电脑（ADB 转发）
adb reverse tcp:8000 tcp:8000

# 3. 前端配置
echo "EXPO_PUBLIC_API_BASE_URL=http://127.0.0.1:8000" > .env

# 4. 打包 APK
npx expo prebuild --platform android
cd android && ./gradlew assembleDebug

# 5. 或 Docker 启动后端
docker-compose up api
```

---

## 八、API 文档

### POST /api/vlog/generate
生成 Vlog 集锦（当前：读本地测试视频；后续：接收视频上传）

**响应**：
```json
{
  "clips": [{"start": 64, "end": 72, "score": 2, "behavior": "playing", "description": "..."}],
  "video_url": "/api/vlog/video/vlog_abc123.mp4",
  "total_sec": 31.0,
  "clip_count": 4,
  "timeline": [...],
  "alerts": [...],
  "interventions": [...],
  "vlog": {"title": "今日精彩集锦", "desc": "...", "clips": [...]}
}
```

### POST /api/vlog/analyze
仅行为分析，不生成视频。

### GET /api/vlog/video/{filename}
服务生成的集锦视频文件。

---

*最后更新：2026-10-04 | 分支：feat/ai-vlog-monitor | 状态：已推送远程*
