# 空调控制方案：Home Assistant 公网 / 内网调用架构

> 任务：空调控制方案细化——绘制 HA 公网架构图，明确内网调用逻辑。
> 状态：初稿，待与硬件同学确认 HA 实例访问方式与 Token 管理约定后定稿。

## 1. 总体架构图

```mermaid
flowchart TB
    subgraph Client["用户侧"]
        Phone["手机 App<br/>(Expo Go / APK)"]
        PC["电脑浏览器<br/>(Expo Web)"]
    end

    subgraph Cloud["云端 / 公网"]
        API["PetLog 后端 API<br/>(FastAPI, 云端同学部署)"]
        Tunnel["内网穿透入口<br/>(frp / Cloudflare Tunnel / Tailscale)"]
    end

    subgraph Home["家庭内网"]
        HA["Home Assistant<br/>(REST API :8123)"]
        Go2rtc["go2rtc<br/>(摄像头流)"]
        AC["空调伴侣<br/>(miio 协议)"]
        Cam["摄像头"]
    end

    Phone & PC -->|"HTTPS 写库/读库<br/>EXPO_PUBLIC_API_BASE_URL"| API
    API -->|"① 内网同网时直连<br/>② 公网时经穿透"| HA
    Tunnel --- HA
    HA -->|"miio 指令"| AC
    Go2rtc --> Cam
    Phone -.->|"视频流（硬件同学负责）"| Go2rtc
```

## 2. 两条调用链路

### 内网链路（家里 / 同一局域网）

```
App ──(局域网 IP:8000)──> PetLog 后端 ──(http://HA内网IP:8123)──> Home Assistant ──(miio)──> 空调伴侣
```

- 后端通过环境变量 `HA_BASE_URL=http://192.168.x.x:8123` + `HA_TOKEN` 直接调 HA REST API
- 公司网络存在客户端隔离时无法直连——需改用公网链路

### 公网链路（户外 / 公司网络）

```
App ──(HTTPS, 内网部署平台域名)──> PetLog 后端 ──(穿透通道)──> 家里 HA ──> 空调伴侣
```

- 穿透方案对比：

| 方案 | 原理 | 优点 | 缺点 | 适用 |
|---|---|---|---|---|
| frp 自建 | 家里 frpc 连云端 frps，公网端口转发 | 全自控、内网部署平台可承载 frps | 需维护公网入口、注意鉴权 | 公司内网服务器资源充足时（推荐） |
| Cloudflare Tunnel | 家里 cloudflared 长连接到 CF 边缘 | 无需公网 IP、免费、自带 TLS | 依赖外部服务、公司网络或需代理 | 快速验证 |
| Tailscale | WireGuard 组网，设备互联 | 配置最简单、点对点加密 | 需装客户端、依赖其控制面 | 个人调试 |

## 3. 关键设计点

1. **Token 只在服务端**：`HA_TOKEN` 仅存于后端环境变量，永远不下发客户端。App 只对 PetLog 后端说「开/关空调」，由后端转调 HA。
2. **DHCP 漂移**：摄像头/HA 的内网 IP 随 DHCP 变化 → 路由器里为 HA、摄像头、空调伴侣做静态 IP 绑定；后端配置用固定 IP 不用 mDNS 名。
3. **公司网络客户端隔离**：同网设备互访被隔开 → 局域网直连不可用，一律走公网链路（穿透）。
4. **空调开关接口现状**：`POST /api/environment/ac {on}` 目前后端只落库返回状态（`backend/app/routers/care.py`）。设备联动点预留在此函数内：读 `HA_BASE_URL/HA_TOKEN`，调用 `POST /api/services/climate/turn_on|turn_off`（实体 id 配 `HA_AC_ENTITY_ID`）。空调伴侣硬件测试（硬件同学）通过后接入。
5. **鉴权与内网调用逻辑**：
   - 外网 App → PetLog 后端：走内网部署平台的域名/网关（平台侧 TLS 与访问控制）
   - PetLog 后端 → HA：仅允许从后端所在主机访问 HA（家里路由器防火墙限制 8123 只对穿透通道/固定出口 IP 开放）

## 4. 待确认事项

- [ ] 硬件同学：HA 部署形态（树莓派 / NAS / Docker）、内网 IP、长期在线方案
- [ ] 硬件同学：空调伴侣型号与 miio/转换器测试结论，HA 里实体 id
- [ ] 云端同学：云端 API 部署位置的出口能否做 frps；内网部署平台对穿透端口的策略
- [ ] 团队：选型 frp / Cloudflare Tunnel / Tailscale（倾向 frp 自建，与内网部署平台一致）
