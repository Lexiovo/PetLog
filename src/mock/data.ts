/**
 * 假数据源。后端做好后，本文件整体被真实请求替换，types.ts 与 UI 不动。
 */
import {
  Alert,
  ArtStyle,
  Artwork,
  CameraFeed,
  CreateAbility,
  Environment,
  HealthProfile,
  Material,
  NotificationItem,
  Pet,
  PetStatus,
  SettingGroup,
  SootheOption,
  TimelineEvent,
  UserProfile,
  Vlog,
} from './types';

export const pets: Pet[] = [
  {
    id: 'cola',
    name: '可乐',
    species: 'cat',
    breed: '英国短毛猫',
    sex: 'male',
    ageYears: 3,
    weightKg: 4.2,
    avatar: '🐱',
    neutered: true,
  },
  {
    id: 'doudou',
    name: '豆豆',
    species: 'dog',
    breed: '柯基',
    sex: 'female',
    ageYears: 2,
    weightKg: 11.5,
    avatar: '🐶',
    neutered: false,
  },
];

export const camera: CameraFeed = {
  id: 'living-room',
  label: '客厅摄像头',
  online: true,
};

export const statusByPet: Record<string, PetStatus> = {
  cola: {
    emoji: '😴',
    label: '休息中',
    behavior: 'rest',
    source: 'AI 行为识别',
    updatedAt: new Date(Date.now() - 60 * 1000).toISOString(),
  },
  doudou: {
    emoji: '🧶',
    label: '玩耍中',
    behavior: 'play',
    source: 'AI 行为识别',
    updatedAt: new Date(Date.now() - 3 * 60 * 1000).toISOString(),
  },
};

export const alertsByPet: Record<string, Alert[]> = {
  cola: [
    {
      id: 'a1',
      level: 'danger',
      icon: '⚠️',
      title: '检测到持续吠叫',
      desc: '建议远程安抚，或查看回放片段',
      time: '10:23',
    },
    {
      id: 'a2',
      level: 'warn',
      icon: '🍽️',
      title: '长时间未进食',
      desc: '已 6 小时未检测到进食行为',
      time: '08:15',
    },
  ],
  doudou: [
    {
      id: 'a3',
      level: 'warn',
      icon: '💧',
      title: '饮水量偏低',
      desc: '今日饮水低于日常均值 40%',
      time: '11:40',
    },
  ],
};

export const timelineByPet: Record<string, TimelineEvent[]> = {
  cola: [
    { id: 't1', time: '11:05', type: 'play', icon: '🧶', act: '玩耍 · 逗猫棒' },
    { id: 't2', time: '09:30', type: 'rest', icon: '😴', act: '窗边晒太阳休息' },
    { id: 't3', time: '07:50', type: 'eat', icon: '🍽️', act: '进食 · 约 40g' },
  ],
  doudou: [
    { id: 't4', time: '11:00', type: 'active', icon: '🐾', act: '客厅来回踱步' },
    { id: 't5', time: '10:10', type: 'play', icon: '🎾', act: '玩耍 · 抛接球' },
    { id: 't6', time: '08:20', type: 'eat', icon: '🍽️', act: '进食 · 约 90g' },
  ],
};

export const environment: Environment = {
  tempC: 27.5,
  humidity: 55,
  note: 'AI 体感判断联动空调 · Home Assistant',
  acOn: true,
};

export const sootheOptions: SootheOption[] = [
  { id: 'music', emoji: '🎵', label: '安抚音乐', active: true },
  { id: 'peer', emoji: '🐾', label: '同类叫声', active: false },
  { id: 'owner', emoji: '🗣️', label: '主人语音', active: false },
];

export const featuredVlog: Vlog = {
  id: 'v-today',
  title: '可乐的一天 · 9月8日',
  date: '9月8日',
  durationSec: 38,
  desc: '今天晒了 2 小时太阳☀️，还追了会儿逗猫棒~ 🎵 配乐：慵懒午后',
  pushed: true,
  cover: '🐱',
  featured: true,
};

export const vlogHistory: Vlog[] = [
  { id: 'v1', title: '慵懒的周日', date: '9月7日', durationSec: 42, pushed: true, cover: '🎬' },
  { id: 'v2', title: '躲猫猫大师', date: '9月6日', durationSec: 35, pushed: true, cover: '🎬' },
  { id: 'v3', title: '元气早晨', date: '9月5日', durationSec: 29, pushed: true, cover: '🎬' },
];

export const createAbilities: CreateAbility[] = [
  { id: 'avatar', emoji: '🎨', title: '宠物头像', subtitle: '一键生成专属头像', tone: 'brand' },
  { id: 'sticker', emoji: '😹', title: '表情包', subtitle: '斗图神器', tone: 'accent' },
  {
    id: 'wallpaper',
    emoji: '🖼️',
    title: '定制壁纸',
    subtitle: '支持卡通 / 油画 / 赛博 / 水彩 多风格',
    tone: 'indigo',
    wide: true,
  },
];

export const artStyles: ArtStyle[] = [
  { id: 'cartoon', emoji: '🖌️', label: '卡通' },
  { id: 'oil', emoji: '🎭', label: '油画' },
  { id: 'cyber', emoji: '🌆', label: '赛博' },
  { id: 'water', emoji: '💧', label: '水彩' },
  { id: 'sketch', emoji: '✏️', label: '手绘' },
];

export const artworks: Artwork[] = [
  { id: 'w1', kind: 'wallpaper', style: '卡通', icon: '🖼️', createdAt: '2025-09-06T09:00:00.000Z' },
  { id: 'w2', kind: 'wallpaper', style: '油画', icon: '🖼️', createdAt: '2025-09-05T09:00:00.000Z' },
  { id: 'w3', kind: 'sticker', style: '卡通', icon: '😹', createdAt: '2025-09-04T09:00:00.000Z' },
  { id: 'w4', kind: 'avatar', style: '水彩', icon: '🎨', createdAt: '2025-09-03T09:00:00.000Z' },
  { id: 'w5', kind: 'wallpaper', style: '赛博', icon: '🖼️', createdAt: '2025-09-02T09:00:00.000Z' },
];

/** 创作物料库：抓拍/上传的照片素材（全局共享，emoji 占位）。 */
export const materials: Material[] = [
  { id: 'm1', source: 'snapshot', icon: '🐱', label: '客厅抓拍', createdAt: '2025-09-08T10:20:00.000Z', petId: 'cola' },
  { id: 'm2', source: 'snapshot', icon: '😽', label: '窗边晒太阳', createdAt: '2025-09-07T15:02:00.000Z', petId: 'cola' },
  { id: 'm3', source: 'upload', icon: '📷', label: '上传照片', createdAt: '2025-09-05T20:11:00.000Z' },
];

/** 通知中心（静态 mock）。 */
export const notifications: NotificationItem[] = [
  { id: 'n1', icon: '⚠️', title: '检测到持续吠叫', desc: '可乐 · 建议远程安抚', time: '10:23', tone: 'warn' },
  { id: 'n2', icon: '🎬', title: '今日 Vlog 已生成', desc: '「可乐的一天」已推送到飞书', time: '09:30', tone: 'brand' },
  { id: 'n3', icon: '💉', title: '疫苗即将到期', desc: '可乐 · 猫三联加强 11月20日', time: '昨天', tone: 'accent' },
];

export const healthByPet: Record<string, HealthProfile> = {
  cola: {
    petId: 'cola',
    insight: {
      summary: '体重较上月 +8%，建议关注饮食结构与运动量。',
      score: 7.2,
      priority: 'P1',
      signals: [
        { id: 'weight-trend', level: 'warn', text: '体重近3月持续上升，增幅约 +8%' },
      ],
      generatedAt: '2025-09-08T02:00:00.000Z',
      source: 'mock',
    },
    weightLog: [
      { date: '2024-10-01', kg: 3.6 },
      { date: '2024-11-01', kg: 3.65 },
      { date: '2024-12-01', kg: 3.7 },
      { date: '2025-01-01', kg: 3.7 },
      { date: '2025-02-01', kg: 3.75 },
      { date: '2025-03-01', kg: 3.78 },
      { date: '2025-04-01', kg: 3.8 },
      { date: '2025-05-01', kg: 3.9 },
      { date: '2025-06-01', kg: 4.0 },
      { date: '2025-07-01', kg: 4.05 },
      { date: '2025-08-01', kg: 4.1 },
      { date: '2025-09-01', kg: 4.2 },
    ],
    modules: [
      { id: 'weight', emoji: '⚖️', title: '体重记录', detail: '趋势与历史' },
      { id: 'temp', emoji: '🌡️', title: '体温记录', detail: '点击添加记录' },
      { id: 'vaccine', emoji: '💉', title: '疫苗记录', detail: '下次：11月20日' },
      { id: 'deworm', emoji: '🐛', title: '驱虫记录', detail: '体内外 · 已更新' },
      { id: 'poop', emoji: '💩', title: '排便记录', detail: '1 便秘 … 5 稀便' },
      { id: 'diet', emoji: '🥣', title: '饮食记录', detail: '皇家 · 40g/餐' },
      { id: 'exam', emoji: '🩺', title: '体检报告', detail: '最近：8月10日' },
      { id: 'medical', emoji: '🏥', title: '就医记录', detail: '就医 / 复诊' },
      { id: 'export', emoji: '📤', title: '一键导出', detail: '就医 / 寄养调取' },
    ],
    records: [
      {
        id: 'r1',
        moduleId: 'vaccine',
        kind: 'vaccine',
        title: '猫三联加强',
        date: '2024-11-20',
        note: '下次 2025-11-20',
        nextDueDate: '2025-11-20',
      },
      { id: 'r2', moduleId: 'vaccine', kind: 'vaccine', title: '狂犬疫苗', date: '2024-11-20' },
      {
        id: 'r3',
        moduleId: 'exam',
        kind: 'exam',
        title: '年度体检 · 血常规正常',
        date: '2025-08-10',
        note: '肾指标偏高一点点',
      },
      {
        id: 'r4',
        moduleId: 'medical',
        kind: 'medical',
        title: '软便就诊',
        date: '2025-06-18',
        note: '肠胃炎，已开药',
      },
      { id: 'r5', moduleId: 'medical', kind: 'medical', title: '复诊 · 痊愈', date: '2025-06-25' },
      {
        id: 'r6',
        moduleId: 'deworm',
        kind: 'deworm',
        title: '大宠爱 · 体内外驱虫',
        date: '2025-06-01',
        dewormScope: 'both',
        nextDueDate: '2025-09-01',
      },
      { id: 't1', moduleId: 'temp', kind: 'temp', title: '晨起体温', date: '2025-08-20', tempC: 38.5 },
      { id: 't2', moduleId: 'temp', kind: 'temp', title: '午后体温', date: '2025-08-28', tempC: 38.8 },
      {
        id: 't3',
        moduleId: 'temp',
        kind: 'temp',
        title: '就诊前体温',
        date: '2025-09-05',
        tempC: 39.6,
        note: '略偏高',
      },
      { id: 'p1', moduleId: 'poop', kind: 'poop', title: '排便', date: '2025-09-01', stoolScore: 3 },
      { id: 'p2', moduleId: 'poop', kind: 'poop', title: '排便', date: '2025-09-03', stoolScore: 3 },
      { id: 'p3', moduleId: 'poop', kind: 'poop', title: '排便', date: '2025-09-06', stoolScore: 4 },
      {
        id: 'd1',
        moduleId: 'diet',
        kind: 'diet',
        title: '皇家 幼猫粮 K36',
        date: '2025-08-01',
        note: '40g/餐 · 一天两餐',
        foodStatus: 'current',
      },
      {
        id: 'd2',
        moduleId: 'diet',
        kind: 'diet',
        title: '渴望 六种鱼',
        date: '2025-08-15',
        note: '拌餐 · 5g',
        foodStatus: 'current',
      },
      {
        id: 'd3',
        moduleId: 'diet',
        kind: 'diet',
        title: '爱肯拿 农场盛宴',
        date: '2025-05-01',
        note: '换粮后软便，已停',
        foodStatus: 'past',
      },
    ],
  },
  doudou: {
    petId: 'doudou',
    insight: {
      summary: '各项指标平稳，运动量充足，继续保持~',
      score: 9.0,
      priority: 'P1',
      signals: [{ id: 'overall-ok', level: 'ok', text: '体重、排便与驱虫节奏均正常' }],
      generatedAt: '2025-09-08T02:00:00.000Z',
      source: 'mock',
    },
    weightLog: [
      { date: '2024-10-01', kg: 10.4 },
      { date: '2024-11-01', kg: 10.6 },
      { date: '2024-12-01', kg: 10.7 },
      { date: '2025-01-01', kg: 10.8 },
      { date: '2025-02-01', kg: 10.9 },
      { date: '2025-03-01', kg: 11.0 },
      { date: '2025-04-01', kg: 11.0 },
      { date: '2025-05-01', kg: 11.1 },
      { date: '2025-06-01', kg: 11.2 },
      { date: '2025-07-01', kg: 11.3 },
      { date: '2025-08-01', kg: 11.4 },
      { date: '2025-09-01', kg: 11.5 },
    ],
    modules: [
      { id: 'weight', emoji: '⚖️', title: '体重记录', detail: '趋势与历史' },
      { id: 'temp', emoji: '🌡️', title: '体温记录', detail: '点击添加记录' },
      { id: 'vaccine', emoji: '💉', title: '疫苗记录', detail: '下次：10月05日' },
      { id: 'deworm', emoji: '🐛', title: '驱虫记录', detail: '体内 · 待更新' },
      { id: 'poop', emoji: '💩', title: '排便记录', detail: '1 便秘 … 5 稀便' },
      { id: 'diet', emoji: '🥣', title: '饮食记录', detail: '冠能 · 90g/餐' },
      { id: 'exam', emoji: '🩺', title: '体检报告', detail: '最近：7月28日' },
      { id: 'medical', emoji: '🏥', title: '就医记录', detail: '就医 / 复诊' },
      { id: 'export', emoji: '📤', title: '一键导出', detail: '就医 / 寄养调取' },
    ],
    records: [
      {
        id: 'r7',
        moduleId: 'vaccine',
        kind: 'vaccine',
        title: '狂犬疫苗',
        date: '2024-10-05',
        note: '下次 2025-10-05',
        nextDueDate: '2025-10-05',
      },
      { id: 'r8', moduleId: 'exam', kind: 'exam', title: '年度体检 · 全部正常', date: '2025-07-28' },
      { id: 't4', moduleId: 'temp', kind: 'temp', title: '常规体温', date: '2025-08-15', tempC: 38.2 },
      { id: 'p4', moduleId: 'poop', kind: 'poop', title: '排便', date: '2025-09-02', stoolScore: 3 },
      {
        id: 'd4',
        moduleId: 'diet',
        kind: 'diet',
        title: '冠能 成犬粮',
        date: '2025-07-01',
        note: '90g/餐 · 一天两餐',
        foodStatus: 'current',
      },
      {
        id: 'd5',
        moduleId: 'diet',
        kind: 'diet',
        title: '皇家 柯基专用',
        date: '2025-03-01',
        note: '幼犬阶段',
        foodStatus: 'past',
      },
    ],
  },
};

export const user: UserProfile = {
  name: '梁欣',
  avatar: '👤',
  feishuBound: true,
  petCount: 3,
};

export const settingGroups: SettingGroup[] = [
  {
    id: 'device',
    title: '设备与联动',
    priority: 'P1',
    rows: [
      { id: 'camera', icon: '📷', label: '摄像头管理', value: '客厅 · 在线' },
      { id: 'climate', icon: '❄️', label: '智能家居联动控温', value: '已连接' },
      { id: 'ha', icon: '🏠', label: 'Home Assistant', value: '配置' },
    ],
  },
  {
    id: 'push',
    title: '推送与通知',
    rows: [
      { id: 'feishu', icon: '💬', label: '飞书推送设置', value: '1–2 条/日' },
      { id: 'dnd', icon: '⏰', label: '告警免打扰时段', value: '23:00–07:00' },
    ],
  },
  {
    id: 'misc',
    rows: [
      { id: 'family', icon: '👥', label: '家庭成员共享' },
      { id: 'help', icon: '❓', label: '帮助与反馈' },
      { id: 'about', icon: 'ℹ️', label: '关于 PetLog', value: 'v0.1' },
    ],
  },
];
