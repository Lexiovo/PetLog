/**
 * 健康数据信号提取：纯函数，mock 规则与真实 LLM prompt 共用同一份输入与统计。
 * 只依赖 types，不碰 store / api，便于单测。
 */
import { HealthRecord, Pet, WeightEntry } from '../../mock/types';

/** AI 分析的入参快照（由 api 层从 store 组装）。 */
export interface HealthInsightInput {
  pet: Pick<Pet, 'name' | 'species' | 'breed' | 'ageYears' | 'weightKg' | 'neutered'>;
  today: string; // YYYY-MM-DD
  weightLog: WeightEntry[];
  records: HealthRecord[];
}

// ---------------------------------------------------------------- 日期工具
function daysBetween(a: string, b: string): number {
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 86400000);
}

/** 在日志里找不早于基准日的最早一条（用于「约 N 天前」的对比点）。 */
function entryAround(log: WeightEntry[], baseline: string): WeightEntry | undefined {
  const after = log.filter((e) => e.date >= baseline);
  return after[0] ?? log[0];
}

// ---------------------------------------------------------------- 体重
export interface WeightStats {
  latest?: number;
  delta30d?: number;
  delta90dPct?: number;
  trend: 'up' | 'down' | 'flat' | 'none';
}

export function weightStats(input: HealthInsightInput): WeightStats {
  const log = [...input.weightLog].sort((a, b) => a.date.localeCompare(b.date));
  if (log.length === 0) return { trend: 'none' };
  const latest = log[log.length - 1];
  const d30 = new Date(input.today);
  d30.setDate(d30.getDate() - 30);
  const p = (n: number) => n.toString().padStart(2, '0');
  const d30Str = `${d30.getFullYear()}-${p(d30.getMonth() + 1)}-${p(d30.getDate())}`;
  const ref30 = entryAround(log, d30Str);
  const d90 = new Date(input.today);
  d90.setDate(d90.getDate() - 90);
  const d90Str = `${d90.getFullYear()}-${p(d90.getMonth() + 1)}-${p(d90.getDate())}`;
  const ref90 = entryAround(log, d90Str);

  const delta30d = ref30 ? Math.round((latest.kg - ref30.kg) * 100) / 100 : undefined;
  const delta90dPct =
    ref90 && ref90.kg > 0
      ? Math.round(((latest.kg - ref90.kg) / ref90.kg) * 1000) / 10
      : undefined;

  let trend: WeightStats['trend'] = 'flat';
  if (delta90dPct !== undefined) {
    if (delta90dPct >= 2) trend = 'up';
    else if (delta90dPct <= -2) trend = 'down';
  }
  return { latest: latest.kg, delta30d, delta90dPct, trend };
}

// ---------------------------------------------------------------- 体温
export interface TempStats {
  latest?: number;
  latestDate?: string;
  outOfRange: boolean;
  normalRange: [number, number];
}

/** 宠物正常体温范围（℃）。 */
export function normalTempRange(species: 'cat' | 'dog'): [number, number] {
  return species === 'cat' ? [38.0, 39.2] : [37.5, 39.0];
}

export function tempStats(input: HealthInsightInput): TempStats | null {
  const temps = input.records
    .filter((r) => r.kind === 'temp' && typeof r.tempC === 'number')
    .sort((a, b) => a.date.localeCompare(b.date));
  if (temps.length === 0) return null;
  const last = temps[temps.length - 1];
  const range = normalTempRange(input.pet.species);
  return {
    latest: last.tempC,
    latestDate: last.date,
    outOfRange: last.tempC! < range[0] || last.tempC! > range[1],
    normalRange: range,
  };
}

// ---------------------------------------------------------------- 排便
export interface PoopStats {
  count7d: number;
  avg7d?: number;
  softCount7d: number; // score >= 4
}

export function poopStats(input: HealthInsightInput): PoopStats | null {
  const poops = input.records.filter((r) => r.kind === 'poop' && r.stoolScore != null);
  if (poops.length === 0) return null;
  const cutoff = new Date(input.today);
  cutoff.setDate(cutoff.getDate() - 7);
  const p = (n: number) => n.toString().padStart(2, '0');
  const cutoffStr = `${cutoff.getFullYear()}-${p(cutoff.getMonth() + 1)}-${p(cutoff.getDate())}`;
  const recent = poops.filter((r) => r.date >= cutoffStr);
  const scores = recent.map((r) => r.stoolScore!);
  return {
    count7d: recent.length,
    avg7d:
      scores.length > 0
        ? Math.round((scores.reduce((s, v) => s + v, 0) / scores.length) * 10) / 10
        : undefined,
    softCount7d: scores.filter((s) => s >= 4).length,
  };
}

// ---------------------------------------------------------------- 疫苗 / 驱虫到期
export interface DueItem {
  kind: 'vaccine' | 'deworm';
  title: string;
  dueDate: string;
  daysLeft: number; // 负数 = 已过期
}

export interface DewormRecent {
  title: string;
  date: string;
  daysAgo: number;
  scope?: string;
}

export interface DueStats {
  overdue: DueItem[];
  dueSoon: DueItem[]; // 30 天内
  lastDeworm?: DewormRecent;
  dewormStale: boolean; // > 90 天未驱虫
}

export function dueStats(input: HealthInsightInput): DueStats {
  const overdue: DueItem[] = [];
  const dueSoon: DueItem[] = [];
  for (const r of input.records) {
    if ((r.kind !== 'vaccine' && r.kind !== 'deworm') || !r.nextDueDate) continue;
    const daysLeft = daysBetween(input.today, r.nextDueDate);
    const item: DueItem = { kind: r.kind, title: r.title, dueDate: r.nextDueDate, daysLeft };
    if (daysLeft < 0) overdue.push(item);
    else if (daysLeft <= 30) dueSoon.push(item);
  }

  const deworms = input.records
    .filter((r) => r.kind === 'deworm')
    .sort((a, b) => b.date.localeCompare(a.date));
  const last = deworms[0];
  const lastDeworm: DewormRecent | undefined = last
    ? {
        title: last.title,
        date: last.date,
        daysAgo: daysBetween(last.date, input.today),
        scope: last.dewormScope,
      }
    : undefined;

  return {
    overdue,
    dueSoon,
    lastDeworm,
    dewormStale: !lastDeworm || lastDeworm.daysAgo > 90,
  };
}

// ---------------------------------------------------------------- 记录活跃度
export interface ActivityStats {
  daysSinceLastRecord?: number;
  recordCount: number;
}

export function activityStats(input: HealthInsightInput): ActivityStats {
  const dates = input.records.map((r) => r.date).sort();
  const last = dates[dates.length - 1];
  return {
    daysSinceLastRecord: last ? daysBetween(last, input.today) : undefined,
    recordCount: input.records.length,
  };
}
