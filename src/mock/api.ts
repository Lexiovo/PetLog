/**
 * 数据出入口（UI 唯一依赖的接口契约）。
 * 双模式：
 * - 配置了 EXPO_PUBLIC_API_BASE_URL → 走真实后端（backend/，字段 camelCase 同构）
 * - 未配置 → 走本地 mock（内存态 + AsyncStorage），演示不依赖后端
 * 已接后端：健康档案 / 看护 / 宠物 / 设备 / AI 工具箱 / 消息推送（App 内 + 飞书）。
 * Vlog 生成走后端，Vlog 列表仍为本地 mock。
 */
import { API_BASE_URL, API_FETCH_BASE, http, httpForm, httpJson, isRemote } from '../api/client';
import {
  AuthPersist,
  clearAuth,
  loadAuth,
  MockAccount,
  saveAuth,
  seedDemoAccount,
  setAuthToken,
} from '../api/authToken';
import * as db from './data';
import * as store from './store';
import { generateHealthInsight, HealthInsightInput } from '../services/ai';
import {
  Alert,
  AuthSession,
  BehaviorAnalysis,
  CameraFeed,
  Device,
  Environment,
  HealthInsight,
  HealthModule,
  HealthProfile,
  HealthRecord,
  LoginInput,
  MiAccountStatus,
  MiBindResult,
  NotificationItem,
  Pet,
  PetStatus,
  PushSettings,
  AiAlertExplanation,
  AiConsultResult,
  AiVisionResult,
  AiWeeklyReport,
  RegisterInput,
  ResetPasswordInput,
  SendCodeInput,
  SettingGroup,
  TimelineEvent,
  UserProfile,
  Vlog,
  VlogClip,
  WeightEntry,
} from './types';

/** 纯 JSON 深拷贝，避免调用方误改内存态。 */
function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

/** 水合完成后读取一份快照拷贝。 */
async function read<T>(select: () => T): Promise<T> {
  await store.ready;
  return clone(select());
}

/** 后端往期回放记录（VlogRecordOut，camelCase）→ 前端 Vlog */
interface VlogRecordWire {
  id: string;
  title: string;
  date: string;
  dateLabel: string;
  durationSec: number;
  desc?: string;
  cover?: string;
  pushed?: boolean;
  featured?: boolean;
  videoUrl: string;
  clipCount?: number;
  clips?: VlogClip[];
}

function mapVlog(r: VlogRecordWire): Vlog {
  return {
    id: r.id,
    title: r.title,
    date: r.dateLabel, // 「10月9日」展示文案
    durationSec: r.durationSec,
    desc: r.desc ?? '',
    pushed: r.pushed ?? false,
    cover: r.cover ?? '🎬',
    featured: r.featured ?? false,
    videoUrl: r.videoUrl ? `${API_FETCH_BASE}${r.videoUrl}` : undefined, // 完整 URL，直接喂播放器
    clips: r.clips ?? [],
  };
}

/** 随机 id（仅 mock 模式造用户 id / token 用；与 store.uid 同款格式）。 */
function uid(prefix: string): string {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
}

/**
 * 读登录态，并按模式维护本地账号列表。
 *
 * ⚠️ 不变式：accounts 里的**明文密码只允许存在于 mock 模式**。
 * remote 模式账号在后端，本地必须是空 —— 含历史残留也一并清掉。
 * 这是唯一决定「落不落明文密码」的地方；authToken.ts 只做纯存储。
 */
async function authState(): Promise<AuthPersist> {
  const p = await loadAuth();
  if (isRemote()) {
    if (!p.accounts.length) return p;
    const clean: AuthPersist = { ...p, accounts: [] };
    await saveAuth(clean);
    return clean;
  }
  return p.accounts.length ? p : seedDemoAccount(p);
}

/** 登录/注册成功后：落盘会话并把 token 交给 client。 */
async function persistSession(s: AuthSession): Promise<AuthSession> {
  const p = await authState();
  await saveAuth({ token: s.token, user: s.user, accounts: p.accounts });
  setAuthToken(s.token);
  return s;
}

/** 按记录计算各模块 detail（条数 / 最近日期），避免与底层记录漂移。
 *  体重模块的数据源是 weightLog（非 records），需特判。 */
function withComputedDetails(profile: HealthProfile): HealthProfile {
  const modules: HealthModule[] = profile.modules.map((m) => {
    if (m.id === 'weight') {
      const log = profile.weightLog;
      if (log.length === 0) return { ...m, detail: '点击添加记录' };
      const latest = log.map((e) => e.date).sort()[log.length - 1];
      return { ...m, detail: `${log.length} 条 · 最近 ${latest}` };
    }
    const recs = profile.records.filter((r) => r.moduleId === m.id);
    if (recs.length === 0) return { ...m };
    const latest = recs.map((r) => r.date).sort()[recs.length - 1];
    return { ...m, detail: `${recs.length} 条 · 最近 ${latest}` };
  });
  return { ...profile, history: profile.history ?? [], modules };
}

/** 从内存态组装 AI 分析入参快照（纯数据，服务层不反向依赖 api/store）。 */
function buildInsightInput(petId: string): HealthInsightInput | null {
  const pet = store.state.pets.find((p) => p.id === petId);
  const profile = store.state.healthByPet[petId];
  if (!pet || !profile) return null;
  return {
    pet: {
      name: pet.name,
      species: pet.species,
      breed: pet.breed,
      ageYears: pet.ageYears,
      weightKg: pet.weightKg,
      neutered: pet.neutered,
    },
    today: store.today(),
    weightLog: clone(profile.weightLog),
    records: clone(profile.records),
  };
}

export const api = {
  // ---------------------------------------------------------------- 读
  getPets: async (): Promise<Pet[]> => {
    if (isRemote()) return http<Pet[]>('/api/pets');
    return read<Pet[]>(() => store.state.pets);
  },

  getPet: async (petId: string): Promise<Pet | undefined> => {
    if (isRemote()) {
      try {
        return await http<Pet>(`/api/pets/${petId}`);
      } catch {
        return undefined;
      }
    }
    return read<Pet | undefined>(() => store.state.pets.find((p) => p.id === petId));
  },

  getCamera: () => read<CameraFeed>(() => db.camera),

  /** 当前账号绑定的设备列表。 */
  getDevices: async (): Promise<Device[]> => {
    if (isRemote()) return http<Device[]>('/api/devices');
    return read<Device[]>(() => store.state.devices ?? []);
  },

  getStatus: async (petId: string): Promise<PetStatus> => {
    if (isRemote()) return http<PetStatus>(`/api/pets/${petId}/status`);
    return read<PetStatus>(() => db.statusByPet[petId] ?? db.statusByPet.cola);
  },

  getAlerts: async (petId: string): Promise<Alert[]> => {
    if (isRemote()) return http<Alert[]>(`/api/pets/${petId}/alerts`);
    return read<Alert[]>(() => store.state.alertsByPet[petId] ?? []);
  },

  getTimeline: async (petId: string): Promise<TimelineEvent[]> => {
    if (isRemote()) return http<TimelineEvent[]>(`/api/pets/${petId}/timeline`);
    return read<TimelineEvent[]>(() => store.state.timelineByPet[petId] ?? []);
  },

  getEnvironment: async (): Promise<Environment> => {
    if (isRemote()) return http<Environment>('/api/environment');
    // 本地模式：未绑设备时无真实读数，不写死温湿度/空气质量
    return read<Environment>(() => ({
      ...db.environment,
      acOn: store.state.acOn,
    }));
  },

  /** 往期回放：最新一条作「今日精选」hero。 */
  getFeaturedVlog: async (): Promise<Vlog | null> => {
    if (isRemote()) {
      const rows = await http<VlogRecordWire[]>('/api/vlogs');
      return rows.length ? mapVlog(rows[0]) : null;
    }
    return read<Vlog | null>(() => store.state.featuredVlog);
  },

  /** 往期回放列表（持久化在后端 vlog_records，按账号隔离）。 */
  getVlogHistory: async (): Promise<Vlog[]> => {
    if (isRemote()) {
      const rows = await http<VlogRecordWire[]>('/api/vlogs');
      return rows.map(mapVlog);
    }
    return read<Vlog[]>(() => store.state.vlogHistory);
  },

  getNotifications: async (): Promise<NotificationItem[]> => {
    if (isRemote()) return http<NotificationItem[]>('/api/notifications');
    return read<NotificationItem[]>(() => store.state.notifications);
  },

  /** 打开通知中心时调用：标记全部已读。 */
  markAllNotificationsRead: async (): Promise<void> => {
    if (isRemote()) {
      await httpJson('/api/notifications/read-all', 'PATCH');
      return;
    }
    // 本地模式：没有持久 read 字段，打开即视为已读（无操作）
  },

  getHealthProfile: async (petId: string): Promise<HealthProfile> => {
    if (isRemote()) return http<HealthProfile>(`/api/pets/${petId}/health-profile`);
    return read<HealthProfile>(() =>
      withComputedDetails(store.state.healthByPet[petId] ?? store.state.healthByPet.cola),
    );
  },

  getSettingGroups: () => read<SettingGroup[]>(() => db.settingGroups),

  // ---------------------------------------------------------------- Auth
  /**
   * 水合登录态：把持久化的 token 恢复进 client.ts，返回当前用户（null = 未登录）。
   * AuthContext 挂载时调一次。remote 模式顺带用 /api/auth/me 校验 token，失效自愈清理。
   */
  async getUser(): Promise<UserProfile | null> {
    const p = await authState();
    setAuthToken(p.token);
    if (!p.token || !p.user) return null;
    if (isRemote()) {
      try {
        return await http<UserProfile>('/api/auth/me');
      } catch {
        // token 失效自愈：remote 下连本地残留账号一起抹掉
        await clearAuth(false);
        return null;
      }
    }
    return p.user;
  },

  /** 更新当前账号资料（目前只用到头像：可传图片 URI 或图标名）。 */
  async updateUser(patch: { name?: string; avatar?: string }): Promise<UserProfile> {
    if (isRemote()) {
      const u = await httpJson<UserProfile>('/api/auth/me', 'PATCH', patch);
      const p = await authState();
      await saveAuth({ ...p, user: u });
      return u;
    }
    const p = await authState();
    if (!p.token || !p.user) throw new Error('请先登录');
    const nextUser: UserProfile = {
      id: p.user.id,
      email: p.user.email,
      name: patch.name ?? p.user.name,
      avatar: patch.avatar ?? p.user.avatar,
    };
    // mock 账号表同步一份，重新登录后头像仍在
    const accounts = p.accounts.map((a) =>
      a.id === nextUser.id ? { ...a, name: nextUser.name, avatar: nextUser.avatar } : a,
    );
    await saveAuth({ token: p.token, user: nextUser, accounts });
    return nextUser;
  },

  // ---------------------------------------------------------------- App 消息推送偏好
  /** 提交反馈（remote 落库 feedbacks 表；mock 本地模拟）。 */
  async submitFeedback(content: string): Promise<{ ok: true; id: string }> {
    if (isRemote()) return httpJson('/api/feedback', 'POST', { content });
    await new Promise((r) => setTimeout(r, 300));
    return { ok: true, id: 'mock' };
  },

  async getPushSettings(): Promise<PushSettings> {
    if (isRemote()) return http<PushSettings>('/api/settings/push');
    return read<PushSettings>(() => store.state.push ?? db.pushSettings);
  },

  /**
   * 发一条测试推送（演示兜底：飞书群立刻收卡片）。
   * 返回是否真的外发到飞书 + 未外发的原因 —— 免打扰/开关关时如实告知，
   * 不能让前端弹「已发送」而群里没有。
   */
  async sendTestPush(): Promise<{ sentToFeishu: boolean; skippedReason?: string | null }> {
    if (isRemote()) {
      return httpJson('/api/notifications/test', 'POST');
    }
    await store.ready;
    store.pushNotification({
      icon: 'bell',
      title: '🐾 测试推送',
      desc: '这是一条来自 PetLog 的测试消息，说明推送链路已打通。',
      time: '刚刚',
      tone: 'brand',
    });
    return { sentToFeishu: true };
  },
  async updatePushSettings(patch: Partial<PushSettings>): Promise<PushSettings> {
    if (isRemote()) return httpJson<PushSettings>('/api/settings/push', 'PATCH', patch);
    await store.ready;
    return store.setPush(patch);
  },

  async register(input: RegisterInput): Promise<AuthSession> {
    const email = input.email.trim().toLowerCase();
    const name = input.name?.trim() || email.split('@')[0];
    if (isRemote()) {
      return persistSession(
        await httpJson<AuthSession>('/api/auth/register', 'POST', {
          email,
          password: input.password,
          name,
          ...(input.code ? { code: input.code } : {}),
        }),
      );
    }
    const p = await authState();
    if (p.accounts.some((a) => a.email === email)) throw new Error('该邮箱已注册');
    const account: MockAccount = { id: uid('usr'), email, password: input.password, name, avatar: 'user' };
    const s: AuthSession = {
      token: uid('mock'),
      user: { id: account.id, email, name, avatar: account.avatar },
    };
    await saveAuth({ token: s.token, user: s.user, accounts: [...p.accounts, account] });
    setAuthToken(s.token);
    return s;
  },

  async login(input: LoginInput): Promise<AuthSession> {
    const email = input.email.trim().toLowerCase();
    if (isRemote()) {
      return persistSession(
        await httpJson<AuthSession>('/api/auth/login', 'POST', { email, password: input.password }),
      );
    }
    const p = await authState();
    const a = p.accounts.find((x) => x.email === email);
    // 账号不存在与密码错误统一文案，不泄露是哪一个
    if (!a || a.password !== input.password) throw new Error('邮箱或密码错误');
    return persistSession({
      token: uid('mock'),
      user: { id: a.id, email: a.email, name: a.name, avatar: a.avatar },
    });
  },

  /** 发送邮箱验证码（注册/找回密码）。mock 模式直接成功（无真实发信）。 */
  async sendEmailCode(input: SendCodeInput): Promise<{ ok: true; ttlSeconds: number }> {
    if (isRemote()) {
      return httpJson('/api/auth/send-code', 'POST', { email: input.email.trim().toLowerCase(), scene: input.scene });
    }
    return { ok: true, ttlSeconds: 600 };
  },

  /** 邮箱验证码重置密码，成功返回新会话。 */
  async resetPassword(input: ResetPasswordInput): Promise<AuthSession> {
    if (isRemote()) {
      return persistSession(
        await httpJson<AuthSession>('/api/auth/reset-password', 'POST', {
          email: input.email.trim().toLowerCase(),
          code: input.code,
          newPassword: input.newPassword,
        }),
      );
    }
    const p = await authState();
    const a = p.accounts.find((x) => x.email === input.email.trim().toLowerCase());
    if (!a) throw new Error('验证码错误或已过期');
    a.password = input.newPassword;
    await saveAuth(p);
    return persistSession({ token: uid('mock'), user: { id: a.id, email: a.email, name: a.name, avatar: a.avatar } });
  },

  // ---------------------------------------------------------------- AI 工具箱（问诊/识别/周报/告警解读）
  /** AI 问诊：症状 → 初步判断 + 居家护理建议。 */
  async aiConsult(
    petId: string,
    input: { symptoms: string; duration?: string },
  ): Promise<AiConsultResult> {
    if (isRemote()) {
      return httpJson(`/api/pets/${petId}/ai/consult`, 'POST', {
        symptoms: input.symptoms,
        duration: input.duration ?? '',
      });
    }
    // mock：本地规则化回复（演示不依赖后端）
    await new Promise((r) => setTimeout(r, 600));
    return {
      summary: '疑似肠胃不适或应激，建议先观察精神与食欲变化',
      urgency: 'medium',
      seeVet: false,
      homeCare: ['提供清淡易消化饮食', '保证充足饮水', '安静休息环境，避免打扰', '记录症状变化'],
      warning: '以上为 AI 初步分析，不能替代执业兽医诊断',
    };
  },

  /** AI 视觉识别：上传一张图，由模型判别便便/食物/体况再评估。 */
  async aiVision(petId: string, input: { imageUrl: string }): Promise<AiVisionResult> {
    if (isRemote()) {
      return httpJson(`/api/pets/${petId}/ai/vision`, 'POST', input);
    }
    await new Promise((r) => setTimeout(r, 800));
    // mock 没有真实视觉模型，判不了图里是什么；固定给体况读数，类别判别在 remote（MiMo）里做。
    return {
      mode: 'body',
      verdict: '体况评分适中，身材匀称',
      score: null,
      advice: '保持当前喂养节奏',
      detail: '本地演示数据（真实判别请连后端）',
    };
  },

  /** AI 健康周报：本周数据 → 可分享文案。生成后落入分析历史（与后端对齐）。 */
  async aiWeeklyReport(petId: string): Promise<AiWeeklyReport> {
    if (isRemote()) return httpJson(`/api/pets/${petId}/ai/weekly-report`, 'POST');
    await new Promise((r) => setTimeout(r, 900));
    const report: AiWeeklyReport = {
      title: '本周健康周报',
      body: '本周整体状态良好，体重平稳，建议继续保持规律作息与均衡饮食。',
      highlights: ['体重保持稳定', '饮食记录完整', '暂无异常告警'],
      stars: 4,
    };
    await store.ready;
    store.addAiWeeklyReport(petId, report);
    return report;
  },

  /** AI 告警解读：告警 → 原因 / 严重度 / 处理建议。 */
  async aiExplainAlert(alertId: string): Promise<AiAlertExplanation> {
    if (isRemote()) return httpJson(`/api/alerts/${alertId}/ai/explain`, 'POST');
    await new Promise((r) => setTimeout(r, 500));
    return {
      cause: '可能因环境变化或需求未满足引起',
      severity: 'low',
      action: '持续观察，必要时查看回放片段',
      isUrgent: false,
    };
  },

  /** 登录后修改密码（校验旧密码）；成功后建议重新登录。 */
  async changePassword(input: { oldPassword: string; newPassword: string }): Promise<{ ok: true }> {
    if (isRemote()) {
      return httpJson('/api/auth/change-password', 'POST', {
        oldPassword: input.oldPassword,
        newPassword: input.newPassword,
      });
    }
    await new Promise((r) => setTimeout(r, 300));
    return { ok: true };
  },

  /** 注销账号：删除账号及全部关联数据（服务端级联）。 */
  async deleteAccount(): Promise<{ ok: true }> {
    if (isRemote()) return httpJson('/api/auth/me', 'DELETE');
    await clearAuth(false);
    return { ok: true };
  },

  async logout(): Promise<{ ok: true }> {
    if (isRemote()) {
      try {
        await httpJson<{ ok: boolean }>('/api/auth/logout', 'POST');
      } catch {
        // JWT 无状态，服务端失败不阻塞本地清理
      }
    }
    // remote 模式账号在后端：登出连本地残留明文账号一起抹掉
    await clearAuth(!isRemote());
    setAuthToken(null);
    return { ok: true };
  },

  // ---------------------------------------------------------------- Pet 写
  async addPet(input: Omit<Pet, 'id'>): Promise<Pet> {
    if (isRemote()) return httpJson<Pet>('/api/pets', 'POST', input);
    await store.ready;
    return store.addPet(input);
  },
  async updatePet(id: string, patch: Partial<Omit<Pet, 'id'>>): Promise<Pet | undefined> {
    if (isRemote()) {
      // 后端 PATCH 接收完整资料（与 PetForm 表单一致）
      const current = await http<Pet>(`/api/pets/${id}`);
      return httpJson<Pet>(`/api/pets/${id}`, 'PATCH', { ...current, ...patch });
    }
    await store.ready;
    return store.updatePet(id, patch);
  },
  async deletePet(id: string): Promise<void> {
    if (isRemote()) {
      await httpJson<{ ok: boolean }>(`/api/pets/${id}`, 'DELETE');
      return;
    }
    await store.ready;
    store.deletePet(id);
  },

  /**
   * 上传宠物头像：文件本体存 Vercel Blob，返回的 avatar 可直接写进 Pet.avatar。
   * 本地 mock 模式没有后端可传，回落成 data URI 塞字段里（演示可用，不落盘）。
   */
  async uploadAvatar(file: {
    uri: string;
    mimeType: string;
    fileName: string;
    base64?: string;
  }): Promise<{ avatar: string }> {
    if (isRemote()) {
      const form = new FormData();
      // RN 的 FormData 认识 { uri, name, type }，会把文件本体传上去
      form.append('file', {
        uri: file.uri,
        name: file.fileName,
        type: file.mimeType,
      } as unknown as Blob);
      return httpForm<{ avatar: string }>('/api/avatars', form);
    }
    if (!file.base64) {
      throw new Error('图片读取失败，请换一张再试');
    }
    return { avatar: `data:${file.mimeType};base64,${file.base64}` };
  },

  // ---------------------------------------------------------------- Device 写
  async addDevice(input: {
    provider?: string;
    providerDeviceId: string;
    deviceType: 'camera' | 'ac_partner' | 'sensor' | 'purifier';
    displayName?: string;
  }): Promise<Device> {
    if (isRemote()) return httpJson<Device>('/api/devices', 'POST', input);
    await store.ready;
    return store.addDevice({
      provider: input.provider ?? 'xiaomi',
      providerDeviceId: input.providerDeviceId,
      deviceType: input.deviceType,
      displayName: input.displayName ?? input.deviceType,
    });
  },
  async deleteDevice(id: string): Promise<void> {
    if (isRemote()) {
      await httpJson<{ ok: boolean }>(`/api/devices/${id}`, 'DELETE');
      return;
    }
    await store.ready;
    store.deleteDevice(id);
  },

  // ---------------------------------------------------------------- 米家账号（按用户绑定）
  /** 米家账号绑定状态（含设备列表快照）。 */
  getMiAccount: async (): Promise<MiAccountStatus> => {
    if (isRemote()) return http<MiAccountStatus>('/api/mi/account');
    // 本地模式：不伪造设备，返回未绑定空态
    return { bound: false, status: 'unbound', miUsername: '', devices: [] };
  },
  /**
   * 绑定米家账号（也用于重新登录）。触发小米短信风控时返回 status='need_otp'，
   * 前端展示验证码输入框 → 调 verifyMiOtp。
   */
  bindMiAccount: async (username: string, password: string): Promise<MiBindResult> => {
    if (isRemote()) return httpJson<MiBindResult>('/api/mi/bind', 'POST', { username, password });
    return { status: 'failed', error: '本地演示模式不支持绑定米家账号', devices: [] };
  },
  /** 提交短信验证码完成登录。 */
  verifyMiOtp: async (challengeId: string, code: string): Promise<MiBindResult> => {
    if (isRemote()) {
      return httpJson<MiBindResult>('/api/mi/verify', 'POST', { challengeId, code });
    }
    return { status: 'failed', error: '本地演示模式不支持绑定米家账号', devices: [] };
  },
  /** token 过期后重新登录（用户名已存，只补密码）。 */
  reloginMiAccount: async (password: string): Promise<MiBindResult> => {
    if (isRemote()) return httpJson<MiBindResult>('/api/mi/relogin', 'POST', { password });
    return { status: 'failed', error: '本地演示模式不支持绑定米家账号', devices: [] };
  },
  /** 解绑米家账号（并移除自动绑定的米家设备）。 */
  unbindMiAccount: async (): Promise<void> => {
    if (isRemote()) {
      await httpJson<{ ok: boolean }>('/api/mi/account', 'DELETE');
      return;
    }
  },

  // ---------------------------------------------------------------- Vlog 写
  async renameVlog(id: string, title: string): Promise<Vlog | undefined> {
    if (isRemote()) {
      const r = await httpJson<VlogRecordWire>(`/api/vlogs/${id}`, 'PATCH', { title });
      return mapVlog(r);
    }
    await store.ready;
    return store.renameVlog(id, title);
  },
  /**
   * 切换 Vlog 推送。推送通道只有 App 消息：切到「已推送」写入通知中心，
   * 切回「未推送」回收那条消息。
   */
  async toggleVlogPushed(id: string, pushed: boolean): Promise<Vlog | undefined> {
    const title = '今日 Vlog 已推送';
    if (isRemote()) {
      const r = await httpJson<VlogRecordWire>(`/api/vlogs/${id}`, 'PATCH', { pushed });
      const v = mapVlog(r);
      // 真实推送：写 App 内消息中心 + 条件外发飞书（后端受推送偏好/免打扰约束）
      if (v.pushed) {
        await httpJson('/api/notifications', 'POST', {
          title,
          desc: `「${v.title}」已推送到 App 消息`,
          tone: 'brand',
          icon: 'film',
        });
      } else {
        await http(`/api/notifications/by-title?title=${encodeURIComponent(title)}`, { method: 'DELETE' });
      }
      return v;
    }
    await store.ready;
    const v = store.toggleVlogPushed(id); // mock：内部翻转
    if (!v) return undefined;
    if (v.pushed) {
      const now = new Date();
      const hh = now.getHours().toString().padStart(2, '0');
      const mm = now.getMinutes().toString().padStart(2, '0');
      store.pushNotification({
        icon: 'film',
        title,
        desc: `「${v.title}」已推送到 App 消息`,
        time: `${hh}:${mm}`,
        tone: 'brand',
      });
    } else {
      store.removeNotificationByTitle(title);
    }
    return v;
  },
  async deleteVlog(id: string): Promise<void> {
    if (isRemote()) {
      await http(`/api/vlogs/${id}`, { method: 'DELETE' });
      return;
    }
    await store.ready;
    store.deleteVlog(id);
  },

  // ---------------------------------------------------------------- Health 写
  async addHealthRecord(petId: string, input: Omit<HealthRecord, 'id'>): Promise<HealthRecord | undefined> {
    if (isRemote()) return httpJson<HealthRecord>(`/api/pets/${petId}/health-records`, 'POST', input);
    await store.ready;
    return store.addHealthRecord(petId, input);
  },
  async updateHealthRecord(
    petId: string,
    id: string,
    patch: Partial<Omit<HealthRecord, 'id' | 'moduleId'>>,
  ): Promise<HealthRecord | undefined> {
    if (isRemote()) return httpJson<HealthRecord>(`/api/health-records/${id}`, 'PATCH', patch);
    await store.ready;
    return store.updateHealthRecord(petId, id, patch);
  },
  async deleteHealthRecord(petId: string, id: string): Promise<void> {
    if (isRemote()) {
      await httpJson<{ ok: boolean }>(`/api/health-records/${id}`, 'DELETE');
      return;
    }
    await store.ready;
    store.deleteHealthRecord(petId, id);
  },
  async addHealthModule(
    petId: string,
    input: { emoji: string; title: string },
  ): Promise<HealthModule | undefined> {
    if (isRemote()) return httpJson<HealthModule>(`/api/pets/${petId}/health-modules`, 'POST', input);
    await store.ready;
    return store.addHealthModule(petId, input);
  },
  async deleteHealthModule(petId: string, moduleId: string): Promise<void> {
    if (isRemote()) {
      await httpJson<{ ok: boolean }>(`/api/pets/${petId}/health-modules/${moduleId}`, 'DELETE');
      return;
    }
    await store.ready;
    store.deleteHealthModule(petId, moduleId);
  },
  async addWeightEntry(petId: string, entry: WeightEntry): Promise<WeightEntry | undefined> {
    if (isRemote()) return httpJson<WeightEntry>(`/api/pets/${petId}/weights`, 'POST', entry);
    await store.ready;
    return store.addWeightEntry(petId, entry);
  },
  async updateWeightEntry(
    petId: string,
    originalDate: string,
    entry: WeightEntry,
  ): Promise<WeightEntry | undefined> {
    if (isRemote()) {
      return httpJson<WeightEntry>(`/api/pets/${petId}/weights/${originalDate}`, 'PATCH', entry);
    }
    await store.ready;
    return store.updateWeightEntry(petId, originalDate, entry);
  },
  async deleteWeightEntry(petId: string, date: string): Promise<void> {
    if (isRemote()) {
      await httpJson<{ ok: boolean }>(`/api/pets/${petId}/weights/${date}`, 'DELETE');
      return;
    }
    await store.ready;
    store.deleteWeightEntry(petId, date);
  },
  /** 一键导出健康档案 PDF（Web 直接下载文件；mock/原生端给提示）。 */
  async exportHealthPdf(petId: string): Promise<void> {
    if (isRemote() && typeof document !== 'undefined') {
      const token = (await import('../api/authToken')).getAuthToken();
      const res = await fetch(`${API_FETCH_BASE}/api/pets/${petId}/export`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error('导出失败，请稍后重试');
      const blob = await res.blob();
      const petName = await api.getPet(petId).then((p) => p?.name ?? 'pet');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `PetLog-健康档案-${petName}.pdf`;
      a.click();
      URL.revokeObjectURL(a.href);
      return;
    }
    // mock / 非 Web 端：演示提示（真实导出需连后端 + 浏览器）
    await new Promise((r) => setTimeout(r, 400));
  },

  /**
   * 重新生成 AI 健康分析（仅用户显式触发，不随数据变更自动重算）。
   * remote 模式下由后端调 DeepSeek/mock（key 不进前端 bundle）。
   */
  async refreshHealthInsight(petId: string): Promise<HealthInsight | undefined> {
    if (isRemote()) return httpJson<HealthInsight>(`/api/pets/${petId}/insight/refresh`, 'POST');
    await store.ready;
    const input = buildInsightInput(petId);
    if (!input) return undefined;
    const insight = await generateHealthInsight(input);
    return store.setHealthInsight(petId, insight);
  },

  // ---------------------------------------------------------------- Care 写
  async dismissAlert(petId: string, id: string): Promise<void> {
    if (isRemote()) {
      await httpJson<{ ok: boolean }>(`/api/alerts/${id}`, 'DELETE');
      return;
    }
    await store.ready;
    store.dismissAlert(petId, id);
  },
  /** 切换空调联动开关（持久化）；可选设定温度（℃）与模式（制冷/制热等）。 */
  async toggleAc(
    on: boolean,
    opts?: { tempC?: number; mode?: 'auto' | 'cool' | 'dry' | 'heat' | 'fan' },
  ): Promise<{ acOn: boolean }> {
    if (isRemote()) {
      return httpJson<{ acOn: boolean }>('/api/environment/ac', 'POST', {
        on,
        ...(opts?.tempC != null ? { tempC: opts.tempC } : {}),
        ...(opts?.mode ? { mode: opts.mode } : {}),
      });
    }
    await store.ready;
    store.setAcState(on);
    return { acOn: on };
  },
  /** 切换空气净化器开关。 */
  async togglePurifier(on: boolean): Promise<{ purifierOn: boolean }> {
    if (isRemote()) return httpJson<{ purifierOn: boolean }>('/api/environment/purifier', 'POST', { on });
    return { purifierOn: on };
  },
  /**
   * AI 体感巡检：读室温 → AI/规则判断 → 开关空调。
   * remote 模式下后端走米家云真实控制；mock 模式本地规则模拟。
   */
  async climateAuto(inputTempC?: number): Promise<{
    tempC: number | null;
    humidity: number | null;
    decision: boolean;
    acOn: boolean;
    control: string;
    detail: string;
  }> {
    if (isRemote()) {
      return httpJson('/api/environment/climate/auto', 'POST', inputTempC != null ? { tempC: inputTempC } : {});
    }
    await store.ready;
    const envData = { ...db.environment, acOn: store.state.acOn };
    const tempC = inputTempC ?? envData.tempC;
    // 本地模式无真实温湿度时无法判断，返回现状
    if (tempC == null) {
      return {
        tempC: null,
        humidity: envData.humidity,
        decision: store.state.acOn,
        acOn: store.state.acOn,
        control: 'none',
        detail: '未获取到温湿度读数，无法判断',
      };
    }
    const decision = tempC >= 28; // 与后端 rule 同款阈值
    if (decision !== store.state.acOn) store.setAcState(decision);
    return {
      tempC,
      humidity: envData.humidity,
      decision,
      acOn: decision,
      control: 'local-mock',
      detail: `规则：室温 ≥ 28℃ 开空调（本地 mock，未配置米家云）`,
    };
  },
  async addTimelineEvent(
    petId: string,
    input: Omit<TimelineEvent, 'id'>,
  ): Promise<TimelineEvent | undefined> {
    if (isRemote()) return httpJson<TimelineEvent>(`/api/pets/${petId}/timeline`, 'POST', input);
    await store.ready;
    return store.addTimelineEvent(petId, input);
  },

  // ---------------------------------------------------------------- AI 行为分析
  /**
   * 触发视频行为分析（长视频批处理：视觉快层 + LLM ≤100 次/天打标）。
   * 后端起后台任务，这里轮询到 done；结果同时落库（timeline/alerts 接口可见）。
   * 始终调后端真实分析，无 mock。
   */
  async analyzeBehavior(petId: string): Promise<BehaviorAnalysis> {
    const job = await httpJson<{ jobId: string; status: string; error?: string; analysis?: BehaviorAnalysis }>(
      '/api/vlog/analyze', 'POST', { petId },
    );
    if (job.status === 'done' && job.analysis) return job.analysis;
    if (job.status === 'failed') throw new Error(job.error || '分析失败');

    // 轮询任务状态（长视频分钟级；上限 15 分钟与后端 ANALYSIS_JOB_TIMEOUT 对齐）
    const deadline = Date.now() + 15 * 60 * 1000;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 4000));
      const s = await http<{ status: string; error?: string; analysis?: BehaviorAnalysis }>(
        `/api/vlog/analysis?petId=${encodeURIComponent(petId)}`,
      );
      if (s.status === 'done' && s.analysis) return s.analysis;
      if (s.status === 'failed') throw new Error(s.error || '分析失败');
    }
    throw new Error('分析超时，请稍后在时间线查看结果');
  },

  /**
   * 生成每日 Vlog 精彩集锦（读分析快照 + ffmpeg 剪辑，不限次数）。
   * 未分析时后端 409「请先进行 AI 行为分析」。
   */
  async generateVlog(petId: string): Promise<{ vlog: Vlog; clips: VlogClip[]; videoUrl: string }> {
    return httpJson('/api/vlog/generate', 'POST', { petId });
  },
};

export type Api = typeof api;

// 便于调试：控制台可查当前数据源模式
if (typeof console !== 'undefined') {
  console.log(`[PetLog api] data source: ${isRemote() ? `backend ${API_BASE_URL}` : 'local mock'}`);
}
