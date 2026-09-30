/**
 * 可变内存 store：种子来自 data.ts，从 AsyncStorage 水合，编辑后防抖持久化。
 * 只被 api.ts 读写；UI / 屏幕不直接 import 本文件（保持「换后端只改 mock」）。
 * 无 React import。
 */
import * as seed from './data';
import { installFlushOnBackground, load, save } from './persist';
import {
  AiHistoryItem,
  AiWeeklyReport,
  Alert,
  Device,
  HealthInsight,
  HealthModule,
  HealthProfile,
  HealthRecord,
  NotificationItem,
  Pet,
  PushSettings,
  TimelineEvent,
  Vlog,
  WeightEntry,
} from './types';

/** 仅持有会被编辑的领域；纯静态数据(camera / statusByPet 等)仍直接从 data.ts 读。 */
export interface StoreState {
  pets: Pet[];
  devices: Device[];
  alertsByPet: Record<string, Alert[]>;
  timelineByPet: Record<string, TimelineEvent[]>;
  activeSootheByPet: Record<string, string | null>;
  acOn: boolean;
  featuredVlog: Vlog | null;
  vlogHistory: Vlog[];
  notifications: NotificationItem[];
  healthByPet: Record<string, HealthProfile>;
  /** App 消息推送偏好（含免打扰时段）。 */
  push: PushSettings;
}

function clone<T>(v: T): T {
  return JSON.parse(JSON.stringify(v)) as T;
}

function uid(prefix: string): string {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`;
}

/** AI 分析历史最多保留的条数（最新在前）。 */
const AI_HISTORY_LIMIT = 20;

/** YYYY-MM-DD（本地日期）。 */
export function today(): string {
  const d = new Date();
  const p = (n: number) => n.toString().padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

const defaultSootheId = seed.sootheOptions.find((o) => o.active)?.id ?? null;

function seedState(): StoreState {
  const activeSootheByPet: Record<string, string | null> = {};
  for (const p of seed.pets) activeSootheByPet[p.id] = defaultSootheId;
  return {
    pets: clone(seed.pets),
    devices: [],
    alertsByPet: clone(seed.alertsByPet),
    timelineByPet: clone(seed.timelineByPet),
    activeSootheByPet,
    acOn: seed.environment.acOn,
    featuredVlog: clone(seed.featuredVlog),
    vlogHistory: clone(seed.vlogHistory),
    notifications: clone(seed.notifications),
    healthByPet: clone(seed.healthByPet),
    push: clone(seed.pushSettings),
  };
}

/** 单例可变状态。 */
export const state: StoreState = seedState();

function persist(): void {
  save(state);
}

/**
 * 模块级单例水合 promise：整个进程只跑一次(StrictMode 双挂载也安全)。
 * 有持久化数据则注入，否则落一次种子。api 的每个方法都先 await 它。
 */
export const ready: Promise<void> = (async () => {
  installFlushOnBackground();
  const loaded = await load<StoreState>();
  if (loaded) {
    Object.assign(state, loaded.data);
    // 迁移而来的旧数据立即落盘为新 schema，避免下次启动重复迁移。
    if (loaded.migrated) persist();
  } else {
    persist();
  }
})();

// ---------------------------------------------------------------- Pet
export function addPet(input: Omit<Pet, 'id'>): Pet {
  const pet: Pet = { id: uid('pet'), ...input };
  state.pets.push(pet);
  state.activeSootheByPet[pet.id] = defaultSootheId;
  state.alertsByPet[pet.id] = [];
  state.timelineByPet[pet.id] = [];
  state.healthByPet[pet.id] = {
    petId: pet.id,
    insight: null,
    history: [],
    weightLog: pet.weightKg ? [{ date: today(), kg: pet.weightKg }] : [],
    modules: seed.healthByPet.cola.modules.map((m) => ({ ...m })),
    records: [],
  };
  persist();
  return clone(pet);
}

export function updatePet(id: string, patch: Partial<Omit<Pet, 'id'>>): Pet | undefined {
  const pet = state.pets.find((p) => p.id === id);
  if (!pet) return undefined;
  Object.assign(pet, patch);
  persist();
  return clone(pet);
}

export function deletePet(id: string): void {
  state.pets = state.pets.filter((p) => p.id !== id);
  delete state.alertsByPet[id];
  delete state.timelineByPet[id];
  delete state.activeSootheByPet[id];
  delete state.healthByPet[id];
  persist();
}

// ---------------------------------------------------------------- Device
export function addDevice(input: {
  provider: string;
  providerDeviceId: string;
  deviceType: Device['deviceType'];
  displayName: string;
}): Device {
  const list = state.devices ?? (state.devices = []);
  const device: Device = {
    id: uid('dev'),
    createdAt: new Date().toISOString(),
    boundPetCount: 0,
    ...input,
  };
  list.push(device);
  persist();
  return clone(device);
}

export function deleteDevice(id: string): void {
  state.devices = (state.devices ?? []).filter((d) => d.id !== id);
  persist();
}

// ---------------------------------------------------------------- Vlog
/** 在精选 + 往期里按 id 找到那条 Vlog。 */
function findVlog(id: string): Vlog | undefined {
  if (state.featuredVlog?.id === id) return state.featuredVlog;
  return state.vlogHistory.find((v) => v.id === id);
}

export function renameVlog(id: string, title: string): Vlog | undefined {
  const v = findVlog(id);
  if (!v) return undefined;
  v.title = title;
  persist();
  return clone(v);
}

export function toggleVlogPushed(id: string): Vlog | undefined {
  const v = findVlog(id);
  if (!v) return undefined;
  v.pushed = !v.pushed;
  persist();
  return clone(v);
}

/** 删除只作用于往期列表；精选不可删。 */
export function deleteVlog(id: string): void {
  state.vlogHistory = state.vlogHistory.filter((v) => v.id !== id);
  persist();
}

// ---------------------------------------------------------------- 通知中心（App 消息推送）
/** 写入一条 App 消息（新消息在前）。 */
export function pushNotification(input: Omit<NotificationItem, 'id'>): NotificationItem {
  const item: NotificationItem = { id: uid('ntf'), ...input };
  state.notifications.unshift(item);
  persist();
  return clone(item);
}

/** 按标题回收一条 App 消息（用于「取消推送」）。 */
export function removeNotificationByTitle(title: string): void {
  state.notifications = state.notifications.filter((n) => n.title !== title);
  persist();
}

// ---------------------------------------------------------------- Health
export function addHealthRecord(
  petId: string,
  input: Omit<HealthRecord, 'id'>,
): HealthRecord | undefined {
  const profile = state.healthByPet[petId];
  if (!profile) return undefined;
  const rec: HealthRecord = { id: uid('rec'), ...input };
  profile.records.push(rec);
  persist();
  return clone(rec);
}

export function updateHealthRecord(
  petId: string,
  id: string,
  patch: Partial<Omit<HealthRecord, 'id' | 'moduleId'>>,
): HealthRecord | undefined {
  const rec = state.healthByPet[petId]?.records.find((r) => r.id === id);
  if (!rec) return undefined;
  // kind / moduleId 不可改：防止调用方把记录挪到别的类型/模块。
  const { kind: _kind, ...rest } = patch as Partial<HealthRecord>;
  Object.assign(rec, rest);
  persist();
  return clone(rec);
}

export function deleteHealthRecord(petId: string, id: string): void {
  const profile = state.healthByPet[petId];
  if (!profile) return;
  profile.records = profile.records.filter((r) => r.id !== id);
  persist();
}

/** 新增自定义档案模块（插在「一键导出」之前，导出永远在最后）。 */
export function addHealthModule(
  petId: string,
  input: { emoji: string; title: string },
): HealthModule | undefined {
  const profile = state.healthByPet[petId];
  if (!profile) return undefined;
  const mod: HealthModule = { id: uid('mod'), detail: '点击添加记录', custom: true, ...input };
  const exportIdx = profile.modules.findIndex((m) => m.id === 'export');
  if (exportIdx >= 0) profile.modules.splice(exportIdx, 0, mod);
  else profile.modules.push(mod);
  persist();
  return clone(mod);
}

/** 删除自定义模块及其记录（内置模块不可删）。 */
export function deleteHealthModule(petId: string, moduleId: string): void {
  const profile = state.healthByPet[petId];
  if (!profile) return;
  const mod = profile.modules.find((m) => m.id === moduleId);
  if (!mod?.custom) return;
  profile.modules = profile.modules.filter((m) => m.id !== moduleId);
  profile.records = profile.records.filter((r) => r.moduleId !== moduleId);
  persist();
}

/** 同步宠物档案的「当前体重」= 最新一条体重记录。 */
function syncPetWeight(petId: string): void {
  const profile = state.healthByPet[petId];
  const pet = state.pets.find((p) => p.id === petId);
  if (!profile || !pet || profile.weightLog.length === 0) return;
  pet.weightKg = profile.weightLog[profile.weightLog.length - 1].kg;
}

export function addWeightEntry(petId: string, entry: WeightEntry): WeightEntry | undefined {
  const profile = state.healthByPet[petId];
  if (!profile) return undefined;
  profile.weightLog = [...profile.weightLog, entry]
    .sort((a, b) => a.date.localeCompare(b.date))
    .slice(-24); // 最多留最近 24 条，足够覆盖近一年趋势
  syncPetWeight(petId);
  persist();
  return clone(entry);
}

/** 编辑一条体重记录（按原日期定位）。重新排序后同步当前体重。 */
export function updateWeightEntry(
  petId: string,
  originalDate: string,
  entry: WeightEntry,
): WeightEntry | undefined {
  const profile = state.healthByPet[petId];
  if (!profile) return undefined;
  const idx = profile.weightLog.findIndex((e) => e.date === originalDate);
  if (idx < 0) return undefined;
  profile.weightLog[idx] = entry;
  profile.weightLog = profile.weightLog
    .slice()
    .sort((a, b) => a.date.localeCompare(b.date))
    .slice(-24);
  syncPetWeight(petId);
  persist();
  return clone(entry);
}

export function deleteWeightEntry(petId: string, date: string): void {
  const profile = state.healthByPet[petId];
  if (!profile) return;
  profile.weightLog = profile.weightLog.filter((e) => e.date !== date);
  syncPetWeight(petId); // 删掉最新条时回退到次新
  persist();
}

/** 往 AI 分析历史里追加一条快照（最新在前，裁到 AI_HISTORY_LIMIT）。 */
function pushAiHistory(profile: HealthProfile, item: AiHistoryItem): void {
  profile.history = [item, ...(profile.history ?? [])].slice(0, AI_HISTORY_LIMIT);
}

/** 写入 AI 分析结果（由 api 层的 refreshHealthInsight 调用）。 */
export function setHealthInsight(petId: string, insight: HealthInsight): HealthInsight | undefined {
  const profile = state.healthByPet[petId];
  if (!profile) return undefined;
  profile.insight = insight;
  pushAiHistory(profile, {
    id: uid('ah'),
    kind: 'insight',
    generatedAt: insight.generatedAt,
    payload: clone(insight),
  });
  persist();
  return clone(insight);
}

/** 落一条 AI 健康周报到分析历史（由 api 层的 aiWeeklyReport 调用）。 */
export function addAiWeeklyReport(petId: string, report: AiWeeklyReport): AiHistoryItem | undefined {
  const profile = state.healthByPet[petId];
  if (!profile) return undefined;
  const item: AiHistoryItem = {
    id: uid('ah'),
    kind: 'weeklyReport',
    generatedAt: new Date().toISOString(),
    payload: clone(report),
  };
  pushAiHistory(profile, item);
  persist();
  return clone(item);
}

// ---------------------------------------------------------------- Care
export function dismissAlert(petId: string, id: string): void {
  const list = state.alertsByPet[petId];
  if (!list) return;
  state.alertsByPet[petId] = list.filter((a) => a.id !== id);
  persist();
}

export function setAcState(on: boolean): void {
  state.acOn = on;
  persist();
}

/** 更新 App 消息推送偏好（含免打扰时段）。 */
export function setPush(patch: Partial<PushSettings>): PushSettings {
  // 旧持久化数据没有 push 字段时补一份默认值，避免 undefined 传播到 UI。
  const cur = state.push ?? (state.push = clone(seed.pushSettings));
  state.push = { ...cur, ...patch };
  persist();
  return clone(state.push);
}

export function setSoothe(petId: string, optionId: string | null): void {
  state.activeSootheByPet[petId] = optionId;
  persist();
}

export function addTimelineEvent(
  petId: string,
  input: Omit<TimelineEvent, 'id'>,
): TimelineEvent | undefined {
  const list = state.timelineByPet[petId] ?? (state.timelineByPet[petId] = []);
  const evt: TimelineEvent = { id: uid('tl'), ...input };
  // 按时间倒序插入(时间线自上而下为最新)。
  list.push(evt);
  list.sort((a, b) => b.time.localeCompare(a.time));
  persist();
  return clone(evt);
}
