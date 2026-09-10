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
├─ App.tsx                    # 入口：底部 5 Tab 导航 + 自定义 TabBar（中间凸起「创作」）
├─ src/
│  ├─ theme.ts                # 设计变量（颜色/圆角/阴影，来自原型 CSS :root）
│  ├─ mock/                   # ★ Mock 数据层，后端就绪后只换这里
│  │  ├─ types.ts             #   数据模型（真接口需返回同结构）
│  │  ├─ data.ts              #   假数据
│  │  └─ api.ts               #   API（模拟网络延迟，async/await）
│  ├─ context/PetContext.tsx  # 全局当前宠物态（顶部切换宠物）
│  ├─ hooks/useAsync.ts       # 通用异步加载 hook（含 loading 骨架）
│  ├─ components/             # 通用元件：Card / SectionTitle / 优先级标签 / 头部 …
│  └─ screens/                # 5 个页面
│     ├─ CareScreen.tsx       #   看护 P0：直播/状态/告警/远程安抚/环境联动/行为时间线
│     ├─ VlogScreen.tsx       #   Vlog  P0：今日精选 + 往期日记
│     ├─ CreateScreen.tsx     #   创作  P1：头像/表情包/壁纸 + 风格选择 + 作品墙
│     ├─ RecordScreen.tsx     #   档案  P0：资料/AI 健康提示/体重趋势/档案模块
│     └─ MeScreen.tsx         #   我的：用户/宠物管理/设备联动/推送设置
```

## 交互（Mock 已可点）

- 顶部头像 → 弹层**切换宠物**（可乐 / 豆豆），各页数据随之刷新
- 远程安抚三个按钮可点选、切换高亮
- 环境联动开关可开合
- 创作页风格可切换选中

## 接真后端

只改 `src/mock/api.ts`：把每个函数体从 `delay(假数据)` 换成 `fetch(...)`，
返回结构对齐 `src/mock/types.ts` 即可，**UI 与调用方无需改动**。

## 说明

后端与算法暂为 Mock。数据、告警、Vlog、健康档案、环境温度均为假数据 + 模拟延迟。
