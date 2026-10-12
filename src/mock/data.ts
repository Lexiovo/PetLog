/**
 * 假数据源。后端做好后，本文件整体被真实请求替换，types.ts 与 UI 不动。
 */
import {
  Alert,
  CameraFeed,
  Environment,
  HealthProfile,
  NotificationItem,
  Pet,
  PetStatus,
  PushSettings,
  SettingGroup,
  TimelineEvent,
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
    avatar: 'paw',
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
    avatar: 'paw',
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
    emoji: 'moonSleep',
    label: '休息中',
    behavior: 'rest',
    source: 'AI 行为识别',
    updatedAt: new Date(Date.now() - 60 * 1000).toISOString(),
  },
  doudou: {
    emoji: 'activity',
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
      icon: 'alert',
      title: '检测到持续吠叫',
      desc: '建议查看回放片段，确认是否异常',
      time: '10:23',
    },
    {
      id: 'a2',
      level: 'warn',
      icon: 'utensils',
      title: '长时间未进食',
      desc: '已 6 小时未检测到进食行为',
      time: '08:15',
    },
  ],
  doudou: [
    {
      id: 'a3',
      level: 'warn',
      icon: 'droplet',
      title: '饮水量偏低',
      desc: '今日饮水低于日常均值 40%',
      time: '11:40',
    },
  ],
};

export const timelineByPet: Record<string, TimelineEvent[]> = {
  cola: [
    { id: 't1', time: '11:05', type: 'play', icon: 'activity', act: '玩耍 · 逗猫棒', source: 'ai' },
    { id: 't2', time: '09:30', type: 'rest', icon: 'moonSleep', act: '窗边晒太阳休息', source: 'ai' },
    { id: 't3', time: '07:50', type: 'eat', icon: 'utensils', act: '进食 · 约 40g', source: 'ai' },
  ],
  doudou: [
    { id: 't4', time: '11:00', type: 'active', icon: 'paw', act: '客厅来回踱步', source: 'ai' },
    { id: 't5', time: '10:10', type: 'play', icon: 'activity', act: '玩耍 · 抛接球', source: 'ai' },
    { id: 't6', time: '08:20', type: 'eat', icon: 'utensils', act: '进食 · 约 90g', source: 'ai' },
  ],
};

/** 环境种子：未绑设备时无真实读数（tempC/humidity 为 null，不再写死假值）。 */
export const environment: Environment = {
  tempC: null,
  humidity: null,
  acOn: false,
  purifierOn: false,
};

/**
 * App 消息推送偏好（种子）。默认**不开启**推送：飞书 Webhook 需用户自己配置
 * （每人自己的群机器人），配好之前开关禁用，避免开了开关却静默无事。
 */
export const pushSettings: PushSettings = {
  enabled: false,
  dndStart: '23:00',
  dndEnd: '07:00',
  feishuWebhook: '',
};

export const featuredVlog: Vlog = {
  id: 'v-today',
  title: '可乐的一天 · 9月8日',
  date: '9月8日',
  durationSec: 38,
  desc: '今天晒了 2 小时太阳，还追了会儿逗猫棒~ 配乐：慵懒午后',
  pushed: true,
  cover: 'film',
  featured: true,
};

export const vlogHistory: Vlog[] = [
  { id: 'v1', title: '慵懒的周日', date: '9月7日', durationSec: 42, pushed: true, cover: 'film' },
  { id: 'v2', title: '躲猫猫大师', date: '9月6日', durationSec: 35, pushed: true, cover: 'film' },
  { id: 'v3', title: '元气早晨', date: '9月5日', durationSec: 29, pushed: true, cover: 'film' },
];

/** 通知中心（App 消息推送收件箱种子）。 */
export const notifications: NotificationItem[] = [
  { id: 'n1', icon: 'alert', title: '检测到持续吠叫', desc: '可乐 · 建议查看回放片段', time: '10:23', tone: 'warn' },
  { id: 'n2', icon: 'film', title: '今日 Vlog 已生成', desc: '「可乐的一天」已推送到 App 消息', time: '09:30', tone: 'brand' },
  { id: 'n3', icon: 'syringe', title: '疫苗即将到期', desc: '可乐 · 猫三联加强 11月20日', time: '昨天', tone: 'accent' },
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
    history: [
      {
        id: 'ah_seed_1',
        kind: 'insight',
        generatedAt: '2025-09-08T02:00:00.000Z',
        payload: {
          summary: '体重较上月 +8%，建议关注饮食结构与运动量。',
          score: 7.2,
          priority: 'P1',
          signals: [
            { id: 'weight-trend', level: 'warn', text: '体重近3月持续上升，增幅约 +8%' },
          ],
          generatedAt: '2025-09-08T02:00:00.000Z',
          source: 'mock',
        },
      },
      {
        id: 'ah_seed_2',
        kind: 'weeklyReport',
        generatedAt: '2025-09-01T02:00:00.000Z',
        payload: {
          title: '本周健康周报',
          body: '本周整体状态良好，体重平稳，建议继续保持规律作息与均衡饮食。',
          highlights: ['体重保持稳定', '饮食记录完整', '暂无异常告警'],
          stars: 4,
        },
      },
      {
        id: 'ah_seed_3',
        kind: 'insight',
        generatedAt: '2025-08-25T02:00:00.000Z',
        payload: {
          summary: '体重略有上升趋势，建议留意每日摄入量。',
          score: 7.8,
          priority: 'P1',
          signals: [
            { id: 'weight-trend', level: 'ok', text: '体重较上月小幅上升约 +2%' },
            { id: 'diet-balance', level: 'ok', text: '饮食记录完整，喂食节奏规律' },
          ],
          generatedAt: '2025-08-25T02:00:00.000Z',
          source: 'mock',
        },
      },
    ],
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
      { id: 'weight', emoji: 'scale', title: '体重记录', detail: '趋势与历史' },
      { id: 'temp', emoji: 'thermometer', title: '体温记录', detail: '点击添加记录' },
      { id: 'vaccine', emoji: 'syringe', title: '疫苗记录', detail: '下次：11月20日' },
      { id: 'deworm', emoji: 'bug', title: '驱虫记录', detail: '体内外 · 已更新' },
      { id: 'poop', emoji: 'droplet', title: '排便记录', detail: '1 便秘 … 5 稀便' },
      { id: 'diet', emoji: 'bowl', title: '饮食记录', detail: '皇家 · 40g/餐' },
      { id: 'exam', emoji: 'stethoscope', title: '体检报告', detail: '最近：8月10日' },
      { id: 'medical', emoji: 'heart', title: '就医记录', detail: '就医 / 复诊' },
      { id: 'export', emoji: 'export', title: '一键导出', detail: '就医 / 寄养调取' },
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
    history: [
      {
        id: 'ah_seed_d1',
        kind: 'insight',
        generatedAt: '2025-09-08T02:00:00.000Z',
        payload: {
          summary: '各项指标平稳，运动量充足，继续保持~',
          score: 9.0,
          priority: 'P1',
          signals: [{ id: 'overall-ok', level: 'ok', text: '体重、排便与驱虫节奏均正常' }],
          generatedAt: '2025-09-08T02:00:00.000Z',
          source: 'mock',
        },
      },
      {
        id: 'ah_seed_d2',
        kind: 'insight',
        generatedAt: '2025-08-20T02:00:00.000Z',
        payload: {
          summary: '体重稳定，驱虫计划已按时完成。',
          score: 8.6,
          priority: 'P1',
          signals: [
            { id: 'overall-ok', level: 'ok', text: '体重与排便节奏正常' },
            { id: 'deworm-ok', level: 'ok', text: '体内外驱虫均在有效期内' },
          ],
          generatedAt: '2025-08-20T02:00:00.000Z',
          source: 'mock',
        },
      },
    ],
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
      { id: 'weight', emoji: 'scale', title: '体重记录', detail: '趋势与历史' },
      { id: 'temp', emoji: 'thermometer', title: '体温记录', detail: '点击添加记录' },
      { id: 'vaccine', emoji: 'syringe', title: '疫苗记录', detail: '下次：10月05日' },
      { id: 'deworm', emoji: 'bug', title: '驱虫记录', detail: '体内 · 待更新' },
      { id: 'poop', emoji: 'droplet', title: '排便记录', detail: '1 便秘 … 5 稀便' },
      { id: 'diet', emoji: 'bowl', title: '饮食记录', detail: '冠能 · 90g/餐' },
      { id: 'exam', emoji: 'stethoscope', title: '体检报告', detail: '最近：7月28日' },
      { id: 'medical', emoji: 'heart', title: '就医记录', detail: '就医 / 复诊' },
      { id: 'export', emoji: 'export', title: '一键导出', detail: '就医 / 寄养调取' },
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

export const settingGroups: SettingGroup[] = [
  {
    // 米家账号：一切设备/环境数据的来源，必须先绑定
    id: 'mi',
    title: '米家账号',
    priority: 'P0',
    rows: [{ id: 'miAccount', icon: 'home', label: '米家账号' }],
  },
  {
    id: 'device',
    title: '设备管理',
    priority: 'P1',
    rows: [
      // icon 用线性图标名（全站零 emoji）；value 由真实绑定状态驱动（MeScreen 计算）
      { id: 'camera', icon: 'camera', label: '摄像头管理' },
      { id: 'ac', icon: 'wind', label: '空调管理' },
      { id: 'purifier', icon: 'sparkles', label: '空气净化器' },
    ],
  },
  {
    id: 'push',
    title: '推送与通知',
    rows: [
      // kind=switch：行内开关直接交互；点行身进详情（内含免打扰时段）
      { id: 'appPush', icon: 'bell', label: 'App 消息推送', kind: 'switch' },
    ],
  },
  {
    id: 'misc',
    rows: [{ id: 'settings', icon: 'settings', label: '设置' }],
  },
];
