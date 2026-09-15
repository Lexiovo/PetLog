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
  avatar: string; // emoji 占位，后端为头像 URL
  /** 绝育状态：true 已绝育 / false 未绝育 / undefined 未知（旧数据）。 */
  neutered?: boolean;
}

export type BehaviorType = 'rest' | 'play' | 'eat' | 'drink' | 'toilet' | 'active';

export interface PetStatus {
  emoji: string;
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
}

export interface Environment {
  tempC: number;
  humidity: number;
  note: string;
  acOn: boolean;
}

export interface SootheOption {
  id: string;
  emoji: string;
  label: string;
  active: boolean;
}

export interface CameraFeed {
  id: string;
  label: string; // 「客厅摄像头」
  online: boolean;
}

export interface Vlog {
  id: string;
  title: string;
  date: string; // MM月DD日
  durationSec: number;
  desc?: string;
  pushed: boolean;
  cover: string; // emoji 占位
  featured?: boolean;
}

export interface CreateAbility {
  id: string;
  emoji: string;
  title: string;
  subtitle: string;
  tone: 'brand' | 'indigo' | 'accent';
  wide?: boolean;
}

export interface ArtStyle {
  id: string;
  emoji: string;
  label: string;
}

/** AI 创作作品（全局，不按宠物）。icon 为 emoji 占位，后端为图片 URL。 */
export interface Artwork {
  id: string;
  kind: 'avatar' | 'sticker' | 'wallpaper';
  style: string; // 风格中文名，如「卡通」
  icon: string;
  createdAt: string; // ISO
  materialId?: string; // 生成时所用的源物料
}

/**
 * 创作物料：头像 / 表情包 / 壁纸的生成素材。
 * 来自看护页抓拍(snapshot) 或用户上传(upload)。icon 为 emoji 占位，后端为图片 URL。
 */
export interface Material {
  id: string;
  source: 'snapshot' | 'upload';
  icon: string; // emoji 缩略图占位
  label: string; // 如「客厅抓拍」「上传照片」
  createdAt: string; // ISO
  petId?: string; // 抓拍时关联的宠物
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

export interface HealthProfile {
  petId: string;
  /** AI 分析结果；null = 尚未生成（显示生成 CTA）。 */
  insight: HealthInsight | null;
  weightLog: WeightEntry[]; // 真实体重历史，折线图读取时归一化算高度
  modules: HealthModule[];
  records: HealthRecord[]; // 各模块记录，detail 由此计算
}

export interface HealthModule {
  id: string;
  emoji: string;
  title: string;
  detail: string;
  custom?: boolean; // 用户自定义模块，可删除
}

export interface UserProfile {
  name: string;
  avatar: string;
  feishuBound: boolean;
  petCount: number;
}

export interface SettingRow {
  id: string;
  icon: string;
  label: string;
  value?: string;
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
}
