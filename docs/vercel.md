# PetLog × Vercel 部署（前后端同域，单项目）

> 适用：把整站（Expo web 前端 + FastAPI 后端）部署成一个 Vercel 项目。
> 范围说明：Vercel 无 ffmpeg、无常驻进程、无持久盘——**Vlog 生成/剪辑、往期回放补录、摄像头直播不可用**（预期降级，接口报错或前端空态）；登录、宠物、健康档案、看护、AI 分析、消息推送等核心功能全量可用。

## 架构

`vercel.json` 用 Vercel Services（官方「前端 + Python 后端同项目」方案，Beta，全套餐可用）：

| 服务 | root | 说明 |
|---|---|---|
| `web` | `.`（仓库根） | `npx expo export --platform web` 静态产物。`framework` 填 `vite`：Vercel 的合法枚举里没有 "other"/"expo"，显式钉一个静态前端类 slug 可跳过自动探测（否则根目录 Dockerfile 会被误判成 Container），构建命令与产物目录以本配置为准 |
| `api` | `backend/` | FastAPI，入口 `app.main:app`——与本地 `uvicorn app.main:app` 完全一致，零代码分叉 |

路由（`vercel.json` 顶层 rewrites）：`/api/*` 与 `/live/*` → api 服务；其余 → web 服务。**同域**：前端 `EXPO_PUBLIC_API_BASE_URL=/`，没有 CORS、没有混合内容问题，预览部署也不用改地址。

## 部署步骤

1. [vercel.com](https://vercel.com) → **Add New… → Project** → Import `Lexiovo/PetLog`（GitHub）
2. **Storage → Marketplace → Neon**（免费档）→ Provision → 把生成的 `DATABASE_URL` **附加到本项目**
   —— SQLite 是文件，Vercel 函数盘是临时的，数据库必须外置（代码是 SQLAlchemy ORM，换 URL 即换库）
3. **Settings → Environment Variables** 按下表配齐（勾选 Production/Preview/Development 全环境）
4. **Deploy**，完成后按下节验证

## 环境变量

| 变量 | 值 | 说明 |
|---|---|---|
| `DATABASE_URL` | Neon 连接串，形如 `postgresql://user:pass@host/db?sslmode=require` | **必配**（Neon 附加后自动注入） |
| `JWT_SECRET` | `python -c "import secrets;print(secrets.token_hex(32))"` | **必配**：不配则每实例随机生成，多实例登录态互不认 |
| `EXPO_PUBLIC_API_BASE_URL` | `/` | **构建时注入**：同源调用后端 |
| `DEMO_VLOG_HISTORY_SEED` | `0` | 关掉启动后台补历史线程（serverless 无常驻进程） |
| `AI_PROVIDER` | `mock`（或 `deepseek`） | deepseek 时再配 `DEEPSEEK_API_KEY`（**公网 key**；内网 LLM 网关从 Vercel 不可达） |
| `JWT_TTL_SECONDS` | `604800` | 可选，登录有效期 |

## 首次部署后验证

1. 打开站点 → 控制台应打印 `[PetLog api] data source: backend ...`（不是 local mock）
2. 注册/登录 → 健康档案增删改一条 → 刷新仍在（数据已落 Neon）
3. 浏览器直接开 `<域名>/api/health` → `{"ok":true,"service":"petlog-api"}`

## 已知行为

- **冷启动**：空闲后首个请求慢 1~2 秒
- **函数时长上限 60s**（`vercel.json` 里 `maxDuration`）：AI 分析（单次 LLM 调用超时 20s）在内都够；长任务（Vlog 管线）本来就不在范围
- **升级已有数据**：后端启动自动建表/补列（`migrate.py`，SQLAlchemy 方言分支，Postgres 兼容）；首连 Neon 是空库，自动种子

## Plan B（仅当部署报错时）

Services 的 `"root": "."` 若被拒绝（文档未明示支持），退回经典模式：`api/index.py` 写入
`import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend")); from app.main import app`，
删掉 `services` 段，顶层加 `buildCommand`/`outputDirectory`，rewrites 目标改 `/api/index`。
见 Vercel 文档 “Python functions in the /api directory”。

## 文件存储（Vercel Blob）

**数据库和文件存储的分工**：Neon 存「文件的档案信息」（谁的、哪天、存储路径），
Blob 存「文件本体」。PetLog 用它存宠物头像与账户头像——数据库里的 `avatar` 字段只放
`avatars/<user_id>/<uuid>.<ext>` 这样的路径，不放图片本体。

### 接存储的三步套路（Vercel 通用）

1. **建 store**：Storage → Create → Blob（`petlog-files`，**private** 区域 `iad1`）
2. **发钥匙**：Vercel 自动把 `BLOB_READ_WRITE_TOKEN` 注入项目环境变量（三个环境都有）
3. **代码用钥匙**：后端用 `vercel-blob` SDK 读写

```python
from vercel.blob import sync as blob   # 同步 API，配同步风格的 FastAPI 路由

blob.put(pathname, data, access="private", content_type="image/jpeg")  # 上传
body, ctype = blob.get(pathname, access="private")                     # 读取
blob.delete(pathname)                                                  # 删除
```

> 注意 `delete_blob`/`head_blob` **不接受** `access` 参数，只有 `put_blob`/`get_blob` 要求
> 且必须与 store 的 access 一致（这里是 `private`）。

### 为什么不让前端直连 Blob

私有 store 的文件不公开，且「谁能看」这道闸必须在我们自己的接口上（账号数据互不可见）。
前端拿不到也不该拿到 Blob 凭据。链路是：

```
前端 <Image> → GET /api/files/<pathname>?token=<jwt> → 后端鉴权 + 归属校验 → 从 Blob 取出转发
```

`<Image>`/`<video>` 发不出自定义请求头，所以走 `?token=` 查询串（与 vlog 视频同一套规则，
见 `src/api/client.ts` 的 `authedMediaUri`）。

### avatar 字段的读写约定

- **读**：库里是存储路径 → API 吐出取流地址 `/api/files/<pathname>`
- **写**：客户端把取流地址原样回传也行，后端 `pathname_from_avatar_url` 归一回存储路径
- **历史值**（emoji / 图标名 / data URI）原样存原样出，不受影响

本地开发想跑上传功能：把 Vercel 项目 → Storage → `petlog-files` 的 `BLOB_READ_WRITE_TOKEN`
填进 `backend/.env`；不填则上传/取流返回 503，其余功能照常。
