# PetLog · AI 原生宠物生态 App

[![CI](https://github.com/Lexiovo/PetLog/actions/workflows/ci.yml/badge.svg)](https://github.com/Lexiovo/PetLog/actions/workflows/ci.yml)

由原型 `index.html` 开发的 React Native + Expo 真 App。改代码即热更新，无需重新编译。

## 快速开始

```bash
cd petlog
npx expo start
```

启动后：

| 预览方式 | 操作 |
| --- | --- |
| **浏览器**（边写边看） | 终端里按 `w`，或打开 http://localhost:8080 。测试账号 `demo@petlog.app` 或 `test1~5@petlog.com`，密码统一 `petlog123`。 |
| **真机**（最接近成品） | 手机装 **Expo Go**（应用商店搜），用它扫终端里的二维码 |
| **安卓模拟器** | 装好 Android Studio 开模拟器后按 `a` |

> 手机和电脑需在**同一 WiFi**下才能扫码连上。

## 目录结构

```
petlog/
├─ App.tsx                    # 入口：底部 4 Tab 导航 + 自定义 TabBar
├─ backend/                   # ★ FastAPI 后端（健康档案/看护/AI 分析/登录/米家云）
│  ├─ app/                    #   main / config / models / schemas / seed
│  │  ├─ routers/             #   auth / pets / health / care 接口
│  │  └─ services/            #   insight(AI 分析) / xiaomi_cloud(米家云) / quota(配额) / ratelimit
│  ├─ tests/                  #   pytest 175 例
│  └─ scripts/xiaomi_probe.py #   米家设备探针（查 did / 验证真实控制）
├─ docs/                      # deploy.md 部署手册 · architecture/ha-ac-control.md 空调方案
├─ src/
│  ├─ api/                    # client.ts（后端地址+Bearer）· authToken.ts 登录态
│  ├─ theme.ts                # 设计变量（颜色/圆角/阴影）
│  ├─ mock/                   # 数据层契约（api.ts 双模式：配 API_BASE_URL 走后端，否则本地 mock）
│  ├─ context/                # PetContext 当前宠物 · AuthContext 登录态
│  ├─ hooks/useAsync.ts       # 通用异步加载 hook（含 loading 骨架）
│  ├─ components/             # Card / Sheet / RecordForm / AiInsightCard / HealthTrendCard …
│  └─ screens/                # 4 个页面
│     ├─ CareScreen.tsx       #   看护 P0：直播/状态/告警/环境联动/行为时间线
│     ├─ VlogScreen.tsx       #   Vlog  P0：今日精选 + 往期日记
│     ├─ RecordScreen.tsx     #   档案  P0：资料/AI 健康提示/体重趋势/档案模块
│     └─ MeScreen.tsx         #   我的：用户/宠物管理/设备联动/设置（含家庭共享/帮助/关于）
```

## 交互（Mock 已可点）

- 顶部头像 → 弹层**切换宠物**（可乐 / 豆豆），各页数据随之刷新
- 环境联动开关可开合

## 接真后端

后端代码在 `backend/`（Python + FastAPI + SQLite/MySQL），接口字段与 `src/mock/types.ts` 同构。

**双模式**：配置 `EXPO_PUBLIC_API_BASE_URL` 后前端走真实后端；不配置则自动回退本地 mock（演示不依赖后端）。

```bash
# 1. 起后端
cd backend && pip install -r requirements.txt
uvicorn app.main:app --port 8000     # 健康检查 http://localhost:8000/api/health

# 2. 起前端（指向后端）
cd .. && EXPO_PUBLIC_API_BASE_URL=http://localhost:8000 npx expo start
# 手机 Expo Go 联调：把地址换成电脑局域网 IP，如 http://192.168.1.100:8000
```

- 接口测试：`cd backend && python -m pytest tests/`（175 例）
- **测试账号**（密码统一 `petlog123`）：`demo@petlog.app`、`test1@petlog.com` ~ `test5@petlog.com`，首次建库自动种子
- **AI 配额**：健康分析 10 次/人/天、AI 联动 30 次/人/天（服务端代理成本闸门），测试账号 ×5；超限返回 429 中文提示
- Docker 一键起前后端：`docker compose up --build`（api:8000 / web:8080）
- **Vercel 一键部署（前后端同域）**：`docs/vercel.md`（视频/剪辑功能不在范围）
- **头像上传**：文件本体存 Vercel Blob，数据库只存路径；分工与接入套路见 `docs/vercel.md`
- 部署手册与环境变量：`docs/deploy.md`
- 空调控制架构（HA 公网/内网）：`docs/architecture/ha-ac-control.md`
- AI 分析：配 `AI_PROVIDER=deepseek` + key（`backend/.env`）即切换真实 DeepSeek，key 不进前端 bundle

## 说明

Vlog 仍为 Mock + 模拟延迟。健康档案与看护模块已接后端（双模式），数据、告警、健康记录、环境温度等种子数据见 `backend/app/seed.py` 与 `src/mock/data.ts`。

**消息推送**走双通道：App 内「通知中心」（看护页铃铛）无条件记录；飞书群机器人在
「我的 → App 消息推送」按用户配置 Webhook 后外发（受总开关/免打扰约束）。
群机器人创建与排查见 `docs/deploy.md` 第 8 章。
