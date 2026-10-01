/**
 * 数据迁移链（v2 → v3 → v4 → v5）。纯函数，无 IO。
 * v3 变更：记录补 kind 结构化字段、新增体重/体温/排便模块、
 * aiHint 静态文案升级为 insight 结构化分析结果。
 * v4 变更：删除创作模块（artworks / materials）；通知中心改为可写收件箱 notifications。
 * v5 变更：新增 AI 分析历史 history（健康分析 / 健康周报统一快照）。
 */
import {
  AiHistoryItem,
  HealthInsight,
  HealthModule,
  HealthProfile,
  HealthRecord,
  RecordKind,
} from './types';

/** 预设模块 id → 记录类型。自定义模块 / 未知 id → 'note'。 */
const KIND_BY_MODULE: Record<string, RecordKind> = {
  vaccine: 'vaccine',
  deworm: 'deworm',
  diet: 'diet',
  exam: 'exam',
  medical: 'medical',
  temp: 'temp',
  poop: 'poop',
};

/** v3 新增的预设模块（迁移时插到「一键导出」之前）。 */
const NEW_MODULES: HealthModule[] = [
  { id: 'weight', emoji: 'scale', title: '体重记录', detail: '趋势与历史' },
  { id: 'temp', emoji: 'thermometer', title: '体温记录', detail: '点击添加记录' },
  { id: 'poop', emoji: 'droplet', title: '排便记录', detail: '1 便秘 … 5 稀便' },
];

/** 从旧 note 里提取「下次 YYYY-MM-DD」作为结构化到期日。 */
const NEXT_DUE_RE = /下次\s*(\d{4}-\d{2}-\d{2})/;

function migrateRecord(r: HealthRecord): HealthRecord {
  const kind = r.kind ?? KIND_BY_MODULE[r.moduleId] ?? 'note';
  const next: HealthRecord = { ...r, kind };
  if ((kind === 'vaccine' || kind === 'deworm') && !next.nextDueDate && r.note) {
    const m = r.note.match(NEXT_DUE_RE);
    if (m) next.nextDueDate = m[1];
  }
  return next;
}

/** 把一条 insight 包成 history 的首条快照（升级后立刻有对比数据）。 */
function insightHistory(petId: string, insight: HealthInsight | null): AiHistoryItem[] {
  if (!insight) return [];
  return [
    {
      id: `ah_mig_${petId}`,
      kind: 'insight',
      generatedAt: insight.generatedAt,
      payload: insight,
    },
  ];
}

function migrateProfile(p: HealthProfile): HealthProfile {
  // aiHint → insight：旧静态文案包成一条 mock 摘要。
  const legacyHint = (p as unknown as { aiHint?: string }).aiHint;
  const insight: HealthInsight | null = legacyHint
    ? {
        summary: legacyHint,
        score: 7.0,
        priority: 'P1',
        signals: [],
        generatedAt: new Date().toISOString(),
        source: 'mock',
      }
    : null;

  const modules = [...p.modules];
  for (const m of NEW_MODULES) {
    if (!modules.some((x) => x.id === m.id)) {
      const exportIdx = modules.findIndex((x) => x.id === 'export');
      if (exportIdx >= 0) modules.splice(exportIdx, 0, { ...m });
      else modules.push({ ...m });
    }
  }

  const records = (p.records ?? []).map(migrateRecord);

  return {
    petId: p.petId,
    insight,
    history: insightHistory(p.petId, insight),
    weightLog: p.weightLog ?? [],
    modules,
    records,
  };
}

/**
 * 把 v3 的 StoreState 升级为 v4：丢掉创作模块的两个键。
 * notifications 不在旧数据里，交由 store.seedState 提供种子
 * （Object.assign 是浅合并，缺失键不会覆盖种子）。
 */
export function migrateV3ToV4(data: Record<string, unknown>): Record<string, unknown> {
  const { artworks: _artworks, materials: _materials, ...rest } = data;
  return rest;
}

/**
 * 把 v2 的 StoreState 升级为 v3。
 * 注意：Object.assign(state, result) 是浅合并，这里必须物化每个新增嵌套键。
 */
export function migrateV2ToV3(data: Record<string, unknown>): Record<string, unknown> {
  const healthIn = (data.healthByPet ?? {}) as Record<string, HealthProfile>;
  const healthOut: Record<string, HealthProfile> = {};
  for (const [petId, profile] of Object.entries(healthIn)) {
    healthOut[petId] = migrateProfile(profile);
  }
  return { ...data, healthByPet: healthOut };
}

/**
 * 把 v4 的 StoreState 升级为 v5：给每个 profile 补上 AI 分析历史 history。
 * 注意：这里**不能**走 migrateProfile —— 它只认 legacy aiHint，会把已有的 insight 置 null。
 * 现有 insight 原样保留，并回填成 history 的首条快照。
 */
export function migrateV4ToV5(data: Record<string, unknown>): Record<string, unknown> {
  const healthIn = (data.healthByPet ?? {}) as Record<string, HealthProfile>;
  const healthOut: Record<string, HealthProfile> = {};
  for (const [petId, profile] of Object.entries(healthIn)) {
    healthOut[petId] = {
      ...profile,
      history: profile.history ?? insightHistory(petId, profile.insight ?? null),
    };
  }
  return { ...data, healthByPet: healthOut };
}
