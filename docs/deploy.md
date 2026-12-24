# PetLog 部署手册（内网部署平台）

> 任务背景：内网部署平台熟悉（操作需本人登录平台完成，本文为操作手册）。

## 1. 架构与容器

docker-compose 定义两个服务（见仓库根目录 `docker-compose.yml`）：

| 服务 | 构建上下文 | 端口 | 说明 |
|---|---|---|---|
| `api` | `backend/`（Dockerfile：python:3.12-slim + uvicorn） | 8000 | FastAPI 后端，健康检查 `GET /api/health` |
| `web` | `.`（已有前端 Dockerfile，node 镜像 + expo web） | 8080 | Expo Web 前端，`EXPO_PUBLIC_API_BASE_URL` 指向 api |

## 2. 本地验证（发布前必做）

```bash
docker compose up --build
# 后端健康检查
curl http://localhost:8000/api/health   # {"ok":true,"service":"petlog-api"}
# 接口冒烟
curl http://localhost:8000/api/pets     # 返回 cola/doudou
# 前端
open http://localhost:8080              # 档案页应显示后端种子数据
```

浏览器 DevTools 控制台应打印 `[PetLog api] data source: backend http://localhost:8000`。

## 3. 环境变量清单

后端（`backend/.env`，模板见 `backend/.env.example`）：

| 变量 | 默认 | 说明 |
|---|---|---|
| `DATABASE_URL` | `sqlite:////app/data/petlog.db` | **已定：SQLite + 挂载磁盘**（MySQL 成本高放弃）。路径必须落在磁盘挂载点（如 `/app/data/`），放容器内重建即丢；未来上 MySQL 只改此 URL |
| `VLOG_OUTPUT_DIR` | `/app/data/vlogs`（后端镜像） | 集锦 MP4 的持久化目录；内部部署平台需将数据盘挂载到 `/app/data`。每个账号的文件位于其子目录。 |
| `AI_PROVIDER` | `mock` | mock（规则引擎）/ deepseek（LLM，已接 MiMo）；生产填 deepseek |
| `DEEPSEEK_API_KEY` | 空 | **LLM 网关 key（MiMo，OpenAI 兼容 chat/completions 实测通过；模型 `xiaomi/mimo-v2.6-pro`）**。Key 仅后端持有不进 bundle，向 LLM 网关管理员申请；网关地址见内部部署记录 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | OpenAI 兼容地址 |
| `DEEPSEEK_MODEL` | `deepseek-chat` | 模型名 |
| `HA_BASE_URL` / `HA_TOKEN` / `HA_AC_ENTITY_ID` | 空 | ~~Home Assistant~~（方案 C 已弃用，保留不影响运行） |
| `XIAOMI_USER` / `XIAOMI_PASS` | 空 | 米家云演示账号（方案 C，真实控制米家设备） |
| `XIAOMI_SERVER` | `cn` | 小米云区域 |
| `XIAOMI_AC_DID` | 空 | 空调伴侣 did（`python -m scripts.xiaomi_probe` 查询） |
| `XIAOMI_SENSOR_DID` | 空 | 传感器 did（可选）：温湿度计/空气净化器均可（siid/piid 按 model 自动映射，如 xiaomi.airp.ua3 已验证） |
| `CLIMATE_AI` | `rule` | AI 联动判断：rule / deepseek |
| `CLIMATE_ON_THRESHOLD` / `CLIMATE_TARGET_TEMP` | 28 / 26 | 联动阈值与设定温度 |
| `JWT_SECRET` | 空（启动时随机生成） | **生产必填**：邮箱登录 JWT 签名密钥（泄漏 = 可伪造登录态）。生成：`python -c "import secrets;print(secrets.token_hex(32))"`；留空仅限本地开发（重启后登录态失效） |
| `JWT_TTL_SECONDS` | `604800` | 登录有效期（秒），默认 7 天 |
| `PBKDF2_ITERATIONS` | `260000` | 密码哈希轮数（PBKDF2-HMAC-SHA256），一般不用改 |
| `QUOTA_INSIGHT_PER_DAY` / `QUOTA_CLIMATE_PER_DAY` | 10 / 30 | AI 功能每日配额（每人每天，服务端代理成本闸门） |
| `QUOTA_TEST_MULTIPLIER` | 5 | 测试账号（test1-5@petlog.com）配额倍数 |
| `CORS_ALLOW_ORIGINS` | `*` | **生产改**为 web 域名白名单（逗号分隔）；登录接口自带 15 分钟防爆破限流 |
| `SMTP_HOST/PORT/FROM/USER/AUTH_CODE` | 空 | 邮箱验证码/找回密码（QQ 授权码）；不配则跳过验证码。**授权码=半个密码，只放平台环境变量** |

测试账号（密码统一 `petlog123`，仅供测试）：`demo@petlog.app`、`test1@petlog.com` ~ `test5@petlog.com`（库表首次建表自动种子，缺了会按邮箱幂等补齐）。

前端（构建时注入）：

| 变量 | 说明 |
|---|---|
| `EXPO_PUBLIC_API_BASE_URL` | 后端地址，如 `http://内网域名:端口`；**不设置则前端走本地 mock** |

## 4. 内网部署平台操作 checklist

1. **登录平台**（地址/账号：向平台管理员或导师获取）
2. **镜像构建/推送**：
   ```bash
   docker build -t <registry>/petlog-api:latest ./backend
   docker build -t <registry>/petlog-web:latest .
   docker push <registry>/petlog-api:latest
   docker push <registry>/petlog-web:latest
   ```
3. **创建应用**：api 与 web 各建一个（或按平台规范一个应用两个组件）
4. **配置环境变量**：api 配上表变量（生产 `AI_PROVIDER=deepseek` 时务必配 key）；web 配 `EXPO_PUBLIC_API_BASE_URL` 为 api 的内网访问地址
5. **存储**：已定 SQLite + 挂载磁盘（向平台方申请磁盘）→ `DATABASE_URL=sqlite:////<磁盘挂载点>/petlog.db`；⚠️ 文件必须在挂载点上，容器重建不丢；SQLite 仅限单实例部署
6. **健康检查**：api 配 `GET /api/health`
7. **端口/域名**：按平台流程申请，记下 api 与 web 的最终访问地址
8. **发布后验证**：手机 Expo Go / 浏览器打开 web 地址 → 控制台确认 data source 是 backend → 健康档案增删改一条记录 → 刷新仍在（数据已落库）

## 5. 已知注意点

- **数据迁移**：首次连上新库时后端自动建表 + 种子（cola/doudou 归演示账号）；升级已有库时后端启动自动补 `pets.user_id` 列并回填演示宠物（未知宠物留空并告警，人工核实归属）——**升级前先备份数据库**
- **数据隔离**：全部宠物/健康/看护接口要求登录且按账号归属校验（越权统一 404）；账号数据互不可见
- **设备绑定（第二批）**：`/api/devices` 管理账号自己的设备（camera/ac_partner/sensor），宠物↔设备绑定同账号校验、一台设备可绑多只宠物；**空调控制**要求账号绑定 ac_partner 或为测试账号；温湿度优先从绑定的传感器（小米温湿度计）经米家云读取
- **CORS**：后端开发期放开全部来源；正式上线建议在 `backend/app/main.py` 把 `allow_origins` 收紧为 web 的实际域名
- **SQLite → MySQL**：models.py 用标准 SQL 类型，切换只改 `DATABASE_URL`；无旧数据迁移需求（当前只有演示数据）
- **分工边界**：云端 API 部署/网关策略以云端负责人的任务为准，本手册的平台操作可与其合并为一次发布

## 6. 集锦从旧 Pod 的临时目录迁移

旧版本将集锦写入 `/app/output/<账号>/`。该目录位于容器临时层，Pod 替换后文件不会跟随数据库迁移。**更新后端部署前**，在仍能读到旧视频的 Pod 终端执行：

```bash
mkdir -p /app/data/vlogs/usr_demo
cp -n /app/output/usr_demo/*.mp4 /app/data/vlogs/usr_demo/
df -T /app/data/vlogs
ls -lh /app/data/vlogs/usr_demo/
```

`df -T` 应显示 `/app/data` 的共享存储挂载；确认旧 MP4 已复制，再发布新后端镜像。其他账号按相同目录结构复制。历史记录对应的 MP4 若早已丢失，只能重新生成；后端会从可播放列表中隐藏这类失效记录，数据库记录本身不删除。

## 7. 后端镜像快速构建

内部构建平台的“全局缓存”只覆盖 pip/npm 等目录，镜像构建命令没有开启层缓存，直接从基础镜像构建会反复下载 ffmpeg。为加速可复用已构建好、包含 ffmpeg 和现有 Python 依赖的预构建基础镜像（保存在内部镜像仓库，地址见内部部署记录）：

```bash
docker build --build-arg BASE_IMAGE=<预构建基础镜像> --build-arg PREBUILT=1 -t <registry>/petlog-api:latest ./backend
```

`PREBUILT=1` 时不访问软件源、离线校验依赖：`backend/requirements.txt` 若有变化，构建立即失败——先准备包含新依赖的基础镜像再更新 `BASE_IMAGE`。默认构建（不传 build-arg）走 `python:3.12-slim` + 安装 ffmpeg + pip 在线装依赖，可从公开仓库直接构建。

## 8. 消息推送配置（App 内消息 + 飞书群机器人）

### 8.1 推送是怎么走的

一条推送同时落两条通道，门禁不同：

| 通道 | 条件 | 说明 |
|-|-|-|
| **App 内消息中心**（看护页铃铛） | 无条件 | 永远写库，用户随时可翻历史 |
| **飞书群机器人** | 三重门禁全过 | 配了 Webhook **且** 总开关开 **且** 不在免打扰时段 |

任一门禁不过 → 只写 App 内消息，飞书不发（接口会如实返回  与原因，不会谎报成功）。

> ⚠️ 飞书**自定义机器人**只支持文本 / 富文本 / 交互卡片，**发不了视频和文件**。
> 所以 Vlog 这类内容的推送口径是「卡片 + 打开 App 查看」，不是把视频发进群。

### 8.2 群机器人创建步骤（拿 Webhook 地址）

1. 打开要接收推送的**飞书群**（手机/桌面端都行）
2. 群右上角 **设置（…）→ 群机器人 → 添加机器人**
3. 选 **自定义机器人**，起个名字（如 `PetLog 推送`），头像随意
4. 创建后**立刻复制 Webhook 地址**，形如
   `https://open.feishu.cn/open-apis/bot/v2/hook/xxxxxxxx-xxxx-...`
   —— 关掉弹窗就只能通过「机器人设置」再找回来
5. **安全设置**（可选但建议）：勾选「自定义关键词」，填 `PetLog`
   —— 只有含该关键词的消息才会进群，可挡住别处误用这个地址刷屏
6. 把地址填进 App：**我的 → App 消息推送 → 飞书机器人 Webhook → 保存**

地址按**用户**存储（每人配自己的群），不在服务端环境变量里。

### 8.3 触发条件

| # | 触发点 | 时机 | 推送内容 |
|-|-|-|-|
| 1 | **发送测试推送**按钮 | 手动点（设置页里） | `🐾 测试推送` 卡片，演示/排查用 |
| 2 | **Vlog 生成完成** | 生成精彩集锦成功后自动 | `🎬 今日 Vlog 已生成`，含片段数/时长 |
| 3 | **新告警汇总** | AI 行为分析产出告警后自动 | `🐾 检测到 N 条异常告警`，**多条合并成一条**不刷屏 |
| 4 | **Vlog 手动推送** | Vlog 页「推送到 App 消息」 | 走同一套门禁 |

### 8.4 配好之后这样验

1. 设置页点 **发送测试推送** → 群里应立刻收到卡片
2. 界面提示「测试推送已发送，请查看飞书群」= 真发出去了
3. 若提示「App 内已记录，但未发到飞书群：xxx」= 被门禁拦住，看括号里的原因
   （未配置 Webhook / 推送总开关已关闭 / 当前处于免打扰时段）

### 8.5 排查

| 现象 | 原因 |
|-|-|
| 群里收不到，界面说已发送 | 多半是**自定义关键词**挡住了：机器人消息必须含关键词才进群，把关键词改宽松或去掉 |
| 提示「未发到飞书群」 | 看原因：没配 Webhook / 总开关关 / 在免打扰时段 |
| 提示「飞书 Webhook 地址格式不正确」 | 地址必须以 `https://open.feishu.cn/open-apis/bot/` 开头 |
| 机器人被移出群 | 重新添加机器人拿新地址再配 |
