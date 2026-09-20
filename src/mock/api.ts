/**
 * 数据出入口（UI 唯一依赖的接口契约）。
 * 双模式：
 * - 配置了 EXPO_PUBLIC_API_BASE_URL → 走真实后端（backend/，字段 camelCase 同构）
 * - 未配置 → 走本地 mock（内存态 + AsyncStorage），演示不依赖后端
 * 仅「健康档案 + 看护 + 宠物」接入后端；Vlog/创作/物料等仍为 mock（后端不在本期范围）。
 */
import { API_BASE_URL, http, httpJson, isRemote } from '../api/client';
import * as db from './data';
import * as store from './store';
import { generateHealthInsight, HealthInsightInput } from '../services/ai';
import {
  Alert,
  ArtStyle,
  Artwork,
  CameraFeed,
  CreateAbility,
  Environment,
  HealthInsight,
  HealthModule,
  HealthProfile,
  HealthRecord,
  Material,
  NotificationItem,
  Pet,
  PetStatus,
  SettingGroup,
  SootheOption,
  TimelineEvent,
  UserProfile,
  Vlog,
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
  return { ...profile, modules };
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
    return read<Environment>(() => ({ ...db.environment, acOn: store.state.acOn }));
  },

  /** 安抚选项：active 取当前宠物的持久化选择。 */
  getSootheOptions: async (petId: string): Promise<SootheOption[]> => {
    if (isRemote()) {
      return http<SootheOption[]>(`/api/soothe-options?petId=${encodeURIComponent(petId)}`);
    }
    return read<SootheOption[]>(() => {
      const activeId = store.state.activeSootheByPet[petId] ?? null;
      return db.sootheOptions.map((o) => ({ ...o, active: o.id === activeId }));
    });
  },

  getFeaturedVlog: () => read<Vlog | null>(() => store.state.featuredVlog),

  getVlogHistory: () => read<Vlog[]>(() => store.state.vlogHistory),

  getCreateAbilities: () => read<CreateAbility[]>(() => db.createAbilities),

  getArtStyles: () => read<ArtStyle[]>(() => db.artStyles),

  getArtworks: () => read<Artwork[]>(() => store.state.artworks),

  getMaterials: () => read<Material[]>(() => store.state.materials),

  getNotifications: () => read<NotificationItem[]>(() => db.notifications),

  getHealthProfile: async (petId: string): Promise<HealthProfile> => {
    if (isRemote()) return http<HealthProfile>(`/api/pets/${petId}/health-profile`);
    return read<HealthProfile>(() =>
      withComputedDetails(store.state.healthByPet[petId] ?? store.state.healthByPet.cola),
    );
  },

  getUser: () => read<UserProfile>(() => db.user),

  getSettingGroups: () => read<SettingGroup[]>(() => db.settingGroups),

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

  // ---------------------------------------------------------------- Vlog 写（mock only）
  async renameVlog(id: string, title: string): Promise<Vlog | undefined> {
    await store.ready;
    return store.renameVlog(id, title);
  },
  async toggleVlogPushed(id: string): Promise<Vlog | undefined> {
    await store.ready;
    return store.toggleVlogPushed(id);
  },
  async deleteVlog(id: string): Promise<void> {
    await store.ready;
    store.deleteVlog(id);
  },

  // ---------------------------------------------------------------- Artwork / Material 写（mock only）
  async addArtwork(input: Omit<Artwork, 'id' | 'createdAt'>): Promise<Artwork> {
    await store.ready;
    return store.addArtwork(input);
  },
  async deleteArtwork(id: string): Promise<void> {
    await store.ready;
    store.deleteArtwork(id);
  },
  async addMaterial(input: Omit<Material, 'id' | 'createdAt'>): Promise<Material> {
    await store.ready;
    return store.addMaterial(input);
  },
  async deleteMaterial(id: string): Promise<void> {
    await store.ready;
    store.deleteMaterial(id);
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
  /** 切换空调联动开关（持久化）。 */
  async toggleAc(on: boolean): Promise<{ acOn: boolean }> {
    if (isRemote()) return httpJson<{ acOn: boolean }>('/api/environment/ac', 'POST', { on });
    await store.ready;
    store.setAcState(on);
    return { acOn: on };
  },
  /** 触发一次安抚动作（持久化当前宠物的选择）。 */
  async triggerSoothe(petId: string, optionId: string): Promise<{ ok: true; optionId: string }> {
    if (isRemote()) {
      return httpJson<{ ok: true; optionId: string }>(`/api/pets/${petId}/soothe`, 'POST', { optionId });
    }
    await store.ready;
    store.setSoothe(petId, optionId);
    return { ok: true, optionId };
  },
  /**
   * AI 体感巡检：读室温 → AI/规则判断 → 开关空调。
   * remote 模式下后端走米家云真实控制；mock 模式本地规则模拟。
   */
  async climateAuto(inputTempC?: number): Promise<{
    tempC: number;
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
};

export type Api = typeof api;

// 便于调试：控制台可查当前数据源模式
if (typeof console !== 'undefined') {
  console.log(`[PetLog api] data source: ${isRemote() ? `backend ${API_BASE_URL}` : 'local mock'}`);
}
