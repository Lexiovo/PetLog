# 摄像头接入

## SRS HLS 直播（当前云端摄像头链路）

本地推流程序从摄像头拉取 RTSP，再把视频推到后端 Pod 中的 SRS。SRS 的 HTTP 服务提供完整 HLS 地址，例如 `http://<可访问的地址>:8080/live/test.m3u8`。在「我的 → 摄像头」的**播放地址**填写这个完整地址；看护页网页使用 hls.js，手机端使用 expo-video 播放。小画面与全屏使用同一地址，不需要反复请求 `.m3u8` 当作图片。

浏览器直连 SRS 时，主播放列表、子播放列表和 `.ts` 视频片段都需要可达且允许跨域访问。若 Network 中出现 CORS 错误，应通过同源代理或 SRS 的跨域配置解决。SRS Pod IP 变化后，保存的 IP 地址也需要更新；长期使用应提供稳定的播放入口。

下文是旧的 go2rtc JPEG 帧地址接入方式，仍保留兼容。

## go2rtc 链路（旧版 JPEG 帧地址）

旧版 JPEG 画面走 **go2rtc 链路**：用户本地跑 go2rtc 把摄像头的 RTSP 流转成前端可显示的 JPEG 帧，前端 `<Image>` 轮询显示。后端（FastAPI）只存「账号 ↔ 设备」绑定关系，不处理视频流。

## 数据流

```
摄像头 ──► go2rtc(用户本地) ──► http://<电脑IP>:1984/api/frame.jpeg?src=<流名>
                                          │
用户登录 App ──► 绑定设备（把上面的帧地址存进 devices 表 providerDeviceId）
                                          │
看护页 CareScreen ──► 读绑定设备的 providerDeviceId ──► <Image> 轮询显示
```

## 一、用户本地装 go2rtc + ffmpeg

1. 下载 go2rtc（`go2rtc_win64/` 里已有 `go2rtc.exe`）
2. 下载 ffmpeg（`ffmpeg/ffmpeg.exe` 里已有）
3. 写 `go2rtc.yaml`（见下），双击 `go2rtc.exe` 启动

### go2rtc.yaml（小米摄像头）

```yaml
xiaomi:
  "<小米账号ID>": V1:<token>
streams:
  camera1:
    - xiaomi://<账号ID>:cn@<摄像头IP>?did=<did>&model=<型号>

bin:
  ffmpeg: D:\PetLog\ffmpeg\ffmpeg.exe
```

### go2rtc.yaml（通用 RTSP 摄像头，如萤石/TP-Link）

```yaml
streams:
  camera1: rtsp://user:pass@<摄像头IP>:554/stream1

bin:
  ffmpeg: D:\PetLog\ffmpeg\ffmpeg.exe
```

> `bin.ffmpeg` 必须配：摄像头输出 H265，前端 `<Image>` 只能看 JPEG，go2rtc 要靠 ffmpeg 把 H265 转成 JPEG。

## 二、App 里绑定摄像头

1. 「我的」→ 设备与联动 →「摄像头管理」
2. 点「＋ 添加摄像头」
3. 填：
   - 名称：如「客厅摄像头」
   - 播放地址：`http://<电脑IP>:1984/api/frame.jpeg?src=camera1`
4. 保存后，看护页顶部即显示该摄像头实时画面

> 播放地址里的 `<电脑IP>` 是跑 go2rtc 那台电脑的局域网 IP（如 `192.168.1.10`），比赛现场连同一个 WiFi。

## 三、比赛现场部署步骤（每个队友）

1. 摄像头通电、连到现场 WiFi
2. 队友电脑连同一个 WiFi
3. 电脑上跑 go2rtc（配好自己摄像头的 RTSP/小米源 + ffmpeg 路径）
4. 用 `ipconfig` 查电脑局域网 IP
5. App 登录 → 绑定摄像头（填 `http://<电脑IP>:1984/api/frame.jpeg?src=camera1`）
6. 看护页看到自己的摄像头画面

## 注意

- **摄像头、go2rtc、看画面的人必须在同一个 WiFi**（go2rtc 是拉流模型）。
- 若现场 WiFi 有「客户端隔离」，摄像头和电脑会连不上，用手机热点兜底。
- 当前为「比赛展示简化版」：播放地址（含 IP）直接存 devices 表，IP 变化需重新绑定；正式版再优化 IP 漂移（存稳定标识 + 流地址解析接口）。
