/**
 * Mock API：可写 + 本地持久化的数据出入口。
 * 读写都走 store（内存态 + AsyncStorage 水合），每个方法先 await store.ready，
 * 彻底避免「先闪种子再被覆盖」。静态数据仍直接从 data.ts 读。
 *
 * 换后端时：把每个函数体换成 fetch(...)，删掉 store.ts / persist.ts / data.ts，
 * 调用方（屏幕/组件）无需改动——它们只依赖本文件导出的 api。
 */
import * as db from './data';
import * as store from './store';
import {
  Alert,
  ArtStyle,
  Artwork,
  CameraFeed,
  CreateAbility,
  Environment,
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

/** 按记录计算各模块 detail（条数 / 最近日期），避免与底层记录漂移。 */
function withComputedDetails(profile: HealthProfile): HealthProfile {
  const modules: HealthModule[] = profile.modules.map((m) => {
    const recs = profile.records.filter((r) => r.moduleId === m.id);
    if (recs.length === 0) return { ...m };
    const latest = recs.map((r) => r.date).sort()[recs.length - 1];
    return { ...m, detail: `${recs.length} 条 · 最近 ${latest}` };
  });
  return { ...profile, modules };
}

export const api = {
  // ---------------------------------------------------------------- 读
  getPets: () => read<Pet[]>(() => store.state.pets),

  getPet: (petId: string) =>
    read<Pet | undefined>(() => store.state.pets.find((p) => p.id === petId)),

  getCamera: () => read<CameraFeed>(() => db.camera),

  getStatus: (petId: string) =>
    read<PetStatus>(() => db.statusByPet[petId] ?? db.statusByPet.cola),

  getAlerts: (petId: string) =>
    read<Alert[]>(() => store.state.alertsByPet[petId] ?? []),

  getTimeline: (petId: string) =>
    read<TimelineEvent[]>(() => store.state.timelineByPet[petId] ?? []),

  getEnvironment: () =>
    read<Environment>(() => ({ ...db.environment, acOn: store.state.acOn })),

  /** 安抚选项：active 取当前宠物的持久化选择。 */
  getSootheOptions: (petId: string) =>
    read<SootheOption[]>(() => {
      const activeId = store.state.activeSootheByPet[petId] ?? null;
      return db.sootheOptions.map((o) => ({ ...o, active: o.id === activeId }));
    }),

  getFeaturedVlog: () => read<Vlog | null>(() => store.state.featuredVlog),

  getVlogHistory: () => read<Vlog[]>(() => store.state.vlogHistory),

  getCreateAbilities: () => read<CreateAbility[]>(() => db.createAbilities),

  getArtStyles: () => read<ArtStyle[]>(() => db.artStyles),

  getArtworks: () => read<Artwork[]>(() => store.state.artworks),

  getMaterials: () => read<Material[]>(() => store.state.materials),

  getNotifications: () => read<NotificationItem[]>(() => db.notifications),

  getHealthProfile: (petId: string) =>
    read<HealthProfile>(() =>
      withComputedDetails(store.state.healthByPet[petId] ?? store.state.healthByPet.cola),
    ),

  getUser: () => read<UserProfile>(() => db.user),

  getSettingGroups: () => read<SettingGroup[]>(() => db.settingGroups),

  // ---------------------------------------------------------------- Pet 写
  async addPet(input: Omit<Pet, 'id'>): Promise<Pet> {
    await store.ready;
    return store.addPet(input);
  },
  async updatePet(id: string, patch: Partial<Omit<Pet, 'id'>>): Promise<Pet | undefined> {
    await store.ready;
    return store.updatePet(id, patch);
  },
  async deletePet(id: string): Promise<void> {
    await store.ready;
    store.deletePet(id);
  },

  // ---------------------------------------------------------------- Vlog 写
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

  // ---------------------------------------------------------------- Artwork 写
  async addArtwork(input: Omit<Artwork, 'id' | 'createdAt'>): Promise<Artwork> {
    await store.ready;
    return store.addArtwork(input);
  },
  async deleteArtwork(id: string): Promise<void> {
    await store.ready;
    store.deleteArtwork(id);
  },

  // ---------------------------------------------------------------- Material 写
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
    await store.ready;
    return store.addHealthRecord(petId, input);
  },
  async updateHealthRecord(
    petId: string,
    id: string,
    patch: Partial<Omit<HealthRecord, 'id' | 'moduleId'>>,
  ): Promise<HealthRecord | undefined> {
    await store.ready;
    return store.updateHealthRecord(petId, id, patch);
  },
  async deleteHealthRecord(petId: string, id: string): Promise<void> {
    await store.ready;
    store.deleteHealthRecord(petId, id);
  },
  async addHealthModule(
    petId: string,
    input: { emoji: string; title: string },
  ): Promise<HealthModule | undefined> {
    await store.ready;
    return store.addHealthModule(petId, input);
  },
  async deleteHealthModule(petId: string, moduleId: string): Promise<void> {
    await store.ready;
    store.deleteHealthModule(petId, moduleId);
  },
  async addWeightEntry(petId: string, entry: WeightEntry): Promise<WeightEntry | undefined> {
    await store.ready;
    return store.addWeightEntry(petId, entry);
  },

  // ---------------------------------------------------------------- Care 写
  async dismissAlert(petId: string, id: string): Promise<void> {
    await store.ready;
    store.dismissAlert(petId, id);
  },
  /** 切换空调联动开关（持久化）。 */
  async toggleAc(on: boolean): Promise<{ acOn: boolean }> {
    await store.ready;
    store.setAcState(on);
    return { acOn: on };
  },
  /** 触发一次安抚动作（持久化当前宠物的选择）。 */
  async triggerSoothe(petId: string, optionId: string): Promise<{ ok: true; optionId: string }> {
    await store.ready;
    store.setSoothe(petId, optionId);
    return { ok: true, optionId };
  },
  async addTimelineEvent(
    petId: string,
    input: Omit<TimelineEvent, 'id'>,
  ): Promise<TimelineEvent | undefined> {
    await store.ready;
    return store.addTimelineEvent(petId, input);
  },
};

export type Api = typeof api;
