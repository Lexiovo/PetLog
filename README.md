# PetLog · AI 原生宠物生态 App

由原型 `index.html` 开发的 React Native + Expo 真 App。改代码即热更新，无需重新编译。

## 快速开始

```bash
cd petlog
npx expo start
```

启动后：

| 预览方式 | 操作 |
| --- | --- |
| **浏览器**（边写边看） | 终端里按 `w`，或打开 http://localhost:8081 |
| **真机**（最接近成品） | 手机装 **Expo Go**（应用商店搜），用它扫终端里的二维码 |
| **安卓模拟器** | 装好 Android Studio 开模拟器后按 `a` |

> 手机和电脑需在**同一 WiFi**下才能扫码连上。

## 目录结构

```
petlog/
├─ App.tsx                    # 入口：底部 4 Tab 导航 + 自定义 TabBar
├─ src/
│  ├─ theme.ts                # 设计变量（颜色/圆角/阴影，来自原型 CSS :root）
│  ├─ mock/                   # ★ Mock 数据层，后端就绪后只换这里
│  │  ├─ types.ts             #   数据模型（真接口需返回同结构）
│  │  ├─ data.ts              #   假数据
│  │  └─ api.ts               #   API（模拟网络延迟，async/await）
│  ├─ context/PetContext.tsx  # 全局当前宠物态（顶部切换宠物）
│  ├─ hooks/useAsync.ts       # 通用异步加载 hook（含 loading 骨架）
│  ├─ components/             # 通用元件：Card / SectionTitle / 优先级标签 / 头部 …
│  └─ screens/                # 4 个页面
│     ├─ CareScreen.tsx       #   看护 P0：直播/状态/告警/远程安抚/环境联动/行为时间线
│     ├─ VlogScreen.tsx       #   Vlog  P0：今日精选 + 往期日记
│     ├─ RecordScreen.tsx     #   档案  P0：资料/AI 健康提示/体重趋势/档案模块
│     └─ MeScreen.tsx         #   我的：用户/宠物管理/设备联动/设置（含家庭共享/帮助/关于）
```

## 交互（Mock 已可点）

- 顶部头像 → 弹层**切换宠物**（可乐 / 豆豆），各页数据随之刷新
- 远程安抚三个按钮可点选、切换高亮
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

- 接口测试：`cd backend && python -m pytest tests/`（34 例）
- **测试账号**（密码统一 `petlog123`）：`demo@petlog.app`、`test1@petlog.com` ~ `test5@petlog.com`，首次建库自动种子
- **AI 配额**：健康分析 10 次/人/天、AI 联动 30 次/人/天（服务端代理成本闸门），测试账号 ×5；超限返回 429 中文提示
- Docker 一键起前后端：`docker compose up --build`（api:8000 / web:8080）
- 部署手册与环境变量：`docs/deploy.md`
- 空调控制架构（HA 公网/内网）：`docs/architecture/ha-ac-control.md`
- AI 分析：配 `AI_PROVIDER=deepseek` + key（`backend/.env`）即切换真实 DeepSeek，key 不进前端 bundle

## 说明

Vlog 仍为 Mock + 模拟延迟。健康档案与看护模块已接后端（双模式），数据、告警、健康记录、环境温度等种子数据见 `backend/app/seed.py` 与 `src/mock/data.ts`。

推送通道只有 **App 消息**：告警与 Vlog 推送都写入 App 内「通知中心」（看护页铃铛），不再有飞书等第三方推送。
