# 摄像头接入（go2rtc 链路）

摄像头实时画面走 **go2rtc 链路**：用户本地跑 go2rtc 把摄像头的 RTSP 流转成前端可播的 MJPEG 帧，前端 `<Image>` 轮询显示。后端（FastAPI）只存「账号 ↔ 设备」绑定关系，不碰视频流。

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
