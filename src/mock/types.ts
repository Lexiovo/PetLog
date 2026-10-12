/**
 * 数据模型：前端按这些接口结构编写，后端真实接口需返回同样结构。
 * 换后端时只改 api.ts 的函数体（fetch），UI 与类型不动。
 * 约定：所有日期均为 JSON 安全的字符串（ISO 或 YYYY-MM-DD），无 Date 对象。
 */

export interface Pet {
  id: string;
  name: string;
  species: 'cat' | 'dog';
  breed: string;
  sex: 'male' | 'female';
  ageYears: number;
  weightKg: number;
  avatar: string; // Icon 图标名（历史字段名保留），后端为头像 URL
  /** 绝育状态：true 已绝育 / false 未绝育 / undefined 未知（旧数据）。 */
  neutered?: boolean;
}

export type BehaviorType = 'rest' | 'play' | 'eat' | 'drink' | 'toilet' | 'active';

export interface PetStatus {
  emoji: string; // Icon 图标名（历史字段名保留）
  label: string; // 如「休息中」
  behavior: BehaviorType;
  source: string; // 「AI 行为识别」
  updatedAt: string; // ISO 时间
}

export interface Alert {
  id: string;
  level: 'warn' | 'danger';
  icon: string;
  title: string;
  desc: string;
  time: string; // HH:mm
}

export interface TimelineEvent {
  id: string;
  time: string; // HH:mm
  type: BehaviorType;
  icon: string;
  act: string;
  /** 来源：ai = 行为识别自动记录（主路径）；manual = 用户手动补记。旧数据缺省视作 ai。 */
  source?: 'ai' | 'manual';
}

/** App 消息推送偏好（免打扰时段 24 小时制 HH:mm）。 */
export interface PushSettings {
  enabled: boolean;
  dndStart: string;
  dndEnd: string;
  /** 飞书机器人 Webhook；空串 = 未配置（此时飞书外发跳过，App 内消息仍写）。 */
  feishuWebhook: string;
}

/** 空气质量读数（米家空气净化器；无设备时字段为 null）。 */
export interface AirQuality {
  pm25?: number | null;
  co2?: number | null;
  tvoc?: number | null;
  hcho?: number | null;
  filterLife?: number | null;
}

/** 环境读数（真实设备读取；未绑定设备/未配米家云时字段为 null）。 */
export interface Environment {
  tempC: number | null;
  humidity: number | null;
  /** 已废弃：不再在界面上展示体感/联动说明文案。保留字段以兼容后端返回。 */
  note?: string;
  acOn: boolean;
  purifierOn: boolean;
  airQuality?: AirQuality | null;
}

export interface CameraFeed {
  id: string;
  label: string; // 「客厅摄像头」
  online: boolean;
}

/**
 * 账号绑定的设备（对齐后端 devices 表 DeviceOut）。
 * camera 类型设备的 providerDeviceId 存播放地址（go2rtc 输出的 HLS/MJPEG 地址）。
 */
export interface Device {
  id: string;
  provider: string; // xiaomi | rtsp | generic
  providerDeviceId: string; // 米家 did / RTSP 流地址 / HLS 播放地址
  deviceType: 'camera' | 'ac_partner' | 'sensor' | 'purifier';
  displayName: string;
  createdAt: string;
  boundPetCount: number;
}

export interface Vlog {
  id: string;
  title: string;
  date: string; // MM月DD日
  durationSec: number;
  desc?: string;
  pushed: boolean;
  cover: string; // Icon 图标名占位
  featured?: boolean;
  /** 集锦视频完整 URL（有则用真视频做封面/播放） */
  videoUrl?: string;
  /** 精彩片段列表（AI 生成） */
  clips?: VlogClip[];
}

/** 一个精彩片段（5-10s） */
export interface VlogClip {
  start: number;
  end: number;
  behavior: string;
  description: string;
  score: number;
}

/** AI 行为分析结果 */
export interface BehaviorAnalysis {
  timeline: BehaviorEntry[];
  alerts: Alert[];
  interventions: InterventionEvent[];
  stats: {
    videoDurationSec: number;
    llmCalls: number;
    motionPct: number;
    totalSec: number;
  };
}

/** Vlog 生成结果 */
export interface VlogResult {
  vlog: Vlog;
  clips: VlogClip[];
  videoUrl: string;
}

/** 行为分析单条结果 */
export interface BehaviorEntry {
  timestamp: number;
  timeStr: string;
  behavior: string;
  category: 'normal' | 'abnormal';
  confidence: number;
  description: string;
  alert: boolean;
  alertLevel: 'info' | 'warning' | 'critical';
  highlightScore: number;
}

/** 远程干预事件 */
export interface InterventionEvent {
  behavior: string;
  sound: string;
  durationSec: number;
  triggeredAt: number;
}

/** 一条体重记录。 */
export interface WeightEntry {
  date: string; // YYYY-MM-DD
  kg: number;
}

/**
 * 记录类型：与预设模块 id 一一对应；自定义模块的记录统一为 'note'。
 * 体重不在此列——它存在 weightLog（与体重趋势图、宠物档案体重共用一个事实源）。
 */
export type RecordKind =
  | 'vaccine'
  | 'deworm'
  | 'diet'
  | 'exam'
  | 'medical'
  | 'temp'
  | 'poop'
  | 'note';

/** 健康档案下某个模块的一条记录（疫苗/体检/驱虫/体温/排便/就医…）。 */
export interface HealthRecord {
  id: string;
  moduleId: string; // 关联 HealthModule.id
  kind: RecordKind;
  title: string; // 展示名 / 疫苗名 / 猫粮名 / 药品名
  date: string; // YYYY-MM-DD
  note?: string;
  // —— 按 kind 使用的结构化字段（全部可选，便于旧数据迁移）——
  /** 仅饮食记录：正在吃 / 吃过。 */
  foodStatus?: 'current' | 'past';
  /** 仅体温记录：体温 ℃。 */
  tempC?: number;
  /** 仅排便记录：1 便秘 … 3 正常 … 5 稀便。 */
  stoolScore?: 1 | 2 | 3 | 4 | 5;
  /** 仅驱虫记录：体内 / 体外 / 内外。 */
  dewormScope?: 'internal' | 'external' | 'both';
  /** 疫苗 / 驱虫：下次到期日。 */
  nextDueDate?: string;
}

/** AI 分析信号等级。 */
export type InsightLevel = 'ok' | 'warn' | 'danger';

/** AI 分析的一条信号。 */
export interface HealthSignal {
  id: string; // 'weight-trend' | 'vaccine-overdue' | ...
  level: InsightLevel;
  text: string; // 一句话，如「体重近3月 +8%，上升偏快」
}

/** AI 健康分析结果（由 mock 规则或真实 LLM 生成）。 */
export interface HealthInsight {
  summary: string;
  score: number; // 0–10，一位小数
  priority: 'P0' | 'P1'; // 任一 danger → P0，否则 P1
  signals: HealthSignal[]; // 展示最多 3 条
  generatedAt: string; // ISO
  source: 'mock' | 'deepseek';
}

/** AI 分析历史条目（统一快照信封：健康分析 / 健康周报）。 */
export type AiHistoryItem =
  | { id: string; kind: 'insight'; generatedAt: string; payload: HealthInsight }
  | { id: string; kind: 'weeklyReport'; generatedAt: string; payload: AiWeeklyReport };

export interface HealthProfile {
  petId: string;
  /** AI 分析结果；null = 尚未生成（显示生成 CTA）。 */
  insight: HealthInsight | null;
  /** AI 分析历史（最新在前，最多 20 条）。 */
  history: AiHistoryItem[];
  weightLog: WeightEntry[]; // 真实体重历史，折线图读取时归一化算高度
  modules: HealthModule[];
  records: HealthRecord[]; // 各模块记录，detail 由此计算
}

export interface HealthModule {
  id: string;
  emoji: string; // Icon 图标名（历史字段名保留）
  title: string;
  detail: string;
  custom?: boolean; // 用户自定义模块，可删除
}

/** 当前登录用户；未登录时接口返回 null。 */
export interface UserProfile {
  id: string;
  email: string;
  name: string;
  avatar: string; // Icon 图标名（历史字段名保留），后端为头像 URL
}

/** 登录入参。 */
export interface LoginInput {
  email: string;
  password: string;
}

/** 注册入参。name 选填，默认取邮箱 @ 前缀；code 为邮箱验证码（服务端开 SMTP 后必填）。 */
export interface RegisterInput {
  email: string;
  password: string;
  name?: string;
  code?: string;
}

/** 找回密码入参（邮箱验证码重置，成功返回新会话）。 */
export interface ResetPasswordInput {
  email: string;
  code: string;
  newPassword: string;
}

/** 发送验证码入参。scene: register 注册 / reset 找回密码。 */
/** AI 问诊结果。 */
export interface AiConsultResult {
  summary: string;
  urgency: 'low' | 'medium' | 'high';
  seeVet: boolean;
  homeCare: string[];
  warning: string;
}

/** AI 视觉识别结果。mode 是模型**识别出**的类别（不再是入参），据此决定要不要给 Bristol 分。 */
export interface AiVisionResult {
  mode: 'poop' | 'food' | 'body';
  verdict: string;
  score?: number | null; // 仅便便类给出 1-5
  advice: string;
  detail: string;
}

/** AI 健康周报。 */
export interface AiWeeklyReport {
  title: string;
  body: string;
  highlights: string[];
  stars: number; // 1-5 本周健康指数
}

/** AI 告警解读。 */
export interface AiAlertExplanation {
  cause: string;
  severity: 'low' | 'medium' | 'high';
  action: string;
  isUrgent: boolean;
}

export interface SendCodeInput {
  email: string;
  scene: 'register' | 'reset';
}

/** 登录/注册成功返回的会话：token 存本地，之后请求自动带 Authorization。 */
export interface AuthSession {
  token: string;
  user: UserProfile;
}

export interface SettingRow {
  id: string;
  icon: string;
  label: string;
  value?: string;
  /** nav=点击进下一级（默认）；switch=行内开关，可直接交互。 */
  kind?: 'nav' | 'switch';
}

export interface SettingGroup {
  id: string;
  title?: string;
  priority?: 'P0' | 'P1';
  rows: SettingRow[];
}

/** 通知中心一条消息。 */
export interface NotificationItem {
  id: string;
  icon: string;
  title: string;
  desc: string;
  time: string; // 如「10:23」「昨天」
  tone: 'brand' | 'warn' | 'accent';
  /** 是否已读（后端 notifications 表字段；本地模式无此字段时视为已读）。 */
  read?: boolean;
}

// ---------------------------------------------------------------- 米家账号绑定
/** 米家账号下的设备（含是否已绑到 PetLog）。 */
export interface MiDevice {
  did: string;
  model: string;
  name: string;
  deviceType: Device['deviceType'] | null;
  bound: boolean;
}

/** 米家账号绑定状态。status: unbound|pending|otp_pending|active|expired */
export interface MiAccountStatus {
  bound: boolean;
  status: 'unbound' | 'pending' | 'otp_pending' | 'active' | 'expired';
  miUsername: string;
  boundAt?: string | null;
  devices: MiDevice[];
}

/** 绑定/验证结果。need_otp 表示触发小米短信风控，需填验证码。 */
export interface MiBindResult {
  status: 'ok' | 'need_otp' | 'failed';
  challengeId?: string | null;
  /** '手机短信' | '邮箱' */
  method?: string | null;
  error?: string | null;
  devices: MiDevice[];
}
