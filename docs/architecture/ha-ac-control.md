# 空调控制方案：米家云直连（方案 C）+ App 内 AI 联动

> 结论（团队已定）：**不搭 Home Assistant**。后端通过非官方 MIoT 云接口直连米家，
> 控制真实空调伴侣；米家 App 与我们走同一小米云端设备状态，演示时可现场同步验证。
> 本方案同时回答：AI 体感联动放在我们 App/后端即可实现，**全链路无 HA**。

## 1. 全链路架构（无 HA）

```mermaid
flowchart TB
    subgraph Client["用户侧"]
        App["PetLog App<br/>看护页 · 手动开关 / AI 巡检按钮"]
        MiHome["米家 App<br/>（验证用：同步显示设备状态）"]
    end

    subgraph Cloud["PetLog 后端（云端/内网服务器）"]
        API["FastAPI<br/>POST /environment/ac<br/>POST /environment/climate/auto"]
        AI["AI 联动判断<br/>rule 阈值 / DeepSeek<br/>(climate_ai.py)"]
        XC["米家云客户端<br/>(xiaomi_cloud.py, miservice)"]
        DB[("状态库 SQLite/MySQL<br/>acOn / 温湿度记录")]
    end

    subgraph Xiaomi["小米云（非官方 MIoT 接口）"]
        MIOT["MIoT 云端<br/>设备状态（唯一事实源）"]
    end

    subgraph Home["家庭内网"]
        AC["空调伴侣 → 空调"]
        Sensor["温湿度计（可选）"]
    end

    App -->|"开关 / AI巡检"| API
    API --> AI
    API --> XC
    API --- DB
    AI -->|"决策 on/off + 目标温度"| API
    XC -->|"prop/set 开关+温度"| MIOT
    MIOT -->|"指令下发"| AC
    Sensor -.->|"读数 prop/get"| XC
    MiHome <-->|"同一设备状态"| MIOT
```

**为什么米家 App 会同步**：我们的控制指令和米家 App 都落在小米云的同一份设备状态上，
云端是唯一事实源——PetLog 开空调后，米家 App 刷新即可见「已开启」，这正是演示的验证点。

## 2. AI 联动放在我们 App/后端（不需要 HA）

三个部件全部内置，HA 无存在必要：

| 部件 | 位置 | 实现 |
|---|---|---|
| 室温/湿度获取 | 后端 `xiaomi_cloud.read_sensor()` | 配了温湿度计 did → 从米家云读真实值；没配 → App 传入/库存温度（演示可用，展示时说明数据源可替换） |
| AI 判断 | 后端 `climate_ai.py` | 默认 rule（≥28℃ 开，设定 26℃）；`CLIMATE_AI=deepseek` 时 LLM 判断（考虑宠物舒适区），失败自动回退 rule |
| 执行控制 | 后端 `xiaomi_cloud.set_ac_power()` | 与手动开关同一条米家云通道，真实生效 |

**触发方式**：
1. App 看护页「🤖 AI 联动巡检」按钮 → `POST /api/environment/climate/auto`
2. 后续可加定时巡检（cron/scheduler 调同一接口），App 关着也能自动联动
3. 手动开关走 `POST /api/environment/ac`，同一控制通道

## 3. 关键设计点

1. **凭证安全**：小米账号只存后端环境变量（`XIAOMI_USER/PASS`），不进前端 bundle；建议**专用演示账号**，勿用主人号（非官方接口有风控风险）
2. **米家设备定位**：`python -m scripts.xiaomi_probe` 登录后列出全部设备与 did，按 model 关键字标注空调/温湿度计候选
3. **miot-spec 属性可配**：不同空调伴侣的 siid/piid 不同，用 env `XIAOMI_AC_POWER_SIID/PIID`（默认 2/1）等调整，不用改代码
4. **降级策略**：未配置米家云 → 开关与巡检回退本地 mock（开发/演示环境无账号也能跑）；配置了但云接口失败 → 返回 502，App 端回滚开关并提示
5. **诚实展示口径**：控制一定是真实的（米家 App 现场验证）；AI 温度输入若暂用手填值，展示时说明「传感数据源可接入小米温湿度计」——评委验证的是真对接能力
6. **与摄像头方案的关系**：内网穿透（go2rtc）是摄像头链路的事；空调链路全程走云端，**不依赖家里常开设备与穿透**，两条链路互不阻塞

## 4. 演示脚本（建议）

1. 把米家 App 和 PetLog App 都打开，空调伴侣在米家里可见（当前「已关闭」）
2. PetLog 看护页 → 点手动开关 → 1-2 秒后米家 App 刷新 → **「已开启」**
3. 点「🤖 AI 联动巡检」→ toast 显示判断依据（如「规则：室温 ≥28℃ 开空调 → 空调开启 · 米家云真实控制」）→ 米家 App 同步
4. （有 DeepSeek key 时）`CLIMATE_AI=deepseek` 再来一次，展示 LLM 给出的理由文案
5. 强调：很多项目「对接米家」是 mock；我们走真实 MIoT 云接口，状态与米家 App 同源

## 5. 风险与待办

| 风险 | 应对 |
|---|---|
| 非官方接口被小米风控（登录验证码/限频） | 专用演示账号；演示前用探针预热登录；token 落盘复用 |
| 接口/协议变动 | 封装在 xiaomi_cloud.py 单文件，坏了一处好修 |
| 空调伴侣 spec 差异导致指令无效 | 探针先验证（--on/--off）；siid/piid 走 env 调整 |
| 账号安全 | 后端 env 只在服务器；演示后可改密码 |

**待办**：
- [ ] 设备账号负责人：申请/准备小米演示账号，跑 `python -m scripts.xiaomi_probe` 拿空调伴侣 did 填入 `.env`
- [ ] 设备账号负责人：探针 `--on/--off` 验证真实控制 + 米家 App 同步，确认 siid/piid 默认值是否适用
- [ ] （可选）购置小米温湿度计接入真实传感数据；（可选）`CLIMATE_AI=deepseek` 联调
- [ ] 云端负责人：内网部署平台发布时把 XIAOMI_* 环境变量配到后端应用（见 docs/deploy.md）
