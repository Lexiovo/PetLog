/**
 * 健康趋势卡片：体重 / 体温 / 排便 三指标折线，复用零依赖 LineChart。
 * 数据源：weightLog（体重）与 kind='temp'|'poop' 的记录。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { HealthProfile } from '../mock/types';
import { colors } from '../theme';
import { Card } from './ui';
import { Segmented } from './Form';
import { LineChart, LinePoint } from './LineChart';

type Metric = 'weight' | 'temp' | 'poop';
type Range = '3m' | '6m' | '12m';

const METRIC_OPTS: { value: Metric; label: string }[] = [
  { value: 'weight', label: '体重' },
  { value: 'temp', label: '体温' },
  { value: 'poop', label: '排便' },
];

const RANGE_MONTHS: Record<Range, number> = { '3m': 3, '6m': 6, '12m': 12 };
const RANGE_OPTS: { value: Range; label: string }[] = [
  { value: '3m', label: '近3月' },
  { value: '6m', label: '近6月' },
  { value: '12m', label: '近一年' },
];

const METRIC_STYLE: Record<Metric, { unit: string; color: string; empty: string; precision: number }> = {
  weight: { unit: 'kg', color: colors.accent, empty: '还没有体重记录，点「记录体重」添加', precision: 2 },
  temp: { unit: '℃', color: colors.brand, empty: '还没有体温记录，在「体温记录」模块添加', precision: 1 },
  poop: { unit: '分', color: colors.indigo, empty: '还没有排便记录，在「排便记录」模块添加', precision: 1 },
};

/** 按选中区间过滤序列并映射为折线数据点（相对最新记录回溯 N 个月）。 */
function toSeriesPoints(entries: { date: string; value: number }[], range: Range): LinePoint[] {
  if (entries.length === 0) return [];
  const sorted = entries.slice().sort((a, b) => a.date.localeCompare(b.date));
  const latest = new Date(sorted[sorted.length - 1].date);
  const cutoff = new Date(latest);
  cutoff.setMonth(cutoff.getMonth() - RANGE_MONTHS[range]);
  const p = (n: number) => n.toString().padStart(2, '0');
  const cutoffStr = `${cutoff.getFullYear()}-${p(cutoff.getMonth() + 1)}-${p(cutoff.getDate())}`;
  const inRange = sorted.filter((e) => e.date >= cutoffStr);
  const pts = inRange.length >= 2 ? inRange : sorted.slice(-2); // 至少两点才成线
  return pts.map((e) => ({ label: `${parseInt(e.date.slice(5, 7), 10)}月`, value: e.value }));
}

/** 从档案里抽取某个指标的 {date, value} 序列。 */
function metricEntries(profile: HealthProfile | null, metric: Metric): { date: string; value: number }[] {
  if (!profile) return [];
  if (metric === 'weight') return profile.weightLog.map((e) => ({ date: e.date, value: e.kg }));
  const kind = metric === 'temp' ? 'temp' : 'poop';
  return profile.records
    .filter((r) => r.kind === kind && (metric === 'temp' ? r.tempC != null : r.stoolScore != null))
    .map((r) => ({ date: r.date, value: metric === 'temp' ? r.tempC! : r.stoolScore! }));
}

export function HealthTrendCard({
  profile,
  loading,
}: {
  profile: HealthProfile | null;
  loading?: boolean;
}) {
  const [metric, setMetric] = useState<Metric>('weight');
  const [range, setRange] = useState<Range>('12m');

  const style = METRIC_STYLE[metric];
  const entries = metricEntries(profile, metric);
  const points = toSeriesPoints(entries, range);
  const sortedEntries = entries.slice().sort((a, b) => a.date.localeCompare(b.date));
  const latest = sortedEntries.length > 0 ? sortedEntries[sortedEntries.length - 1].value : undefined;
  const delta =
    points.length >= 2
      ? Math.round((points[points.length - 1].value - points[0].value) * 100) / 100
      : 0;

  return (
    <Card>
      <Segmented value={metric} options={METRIC_OPTS} onChange={setMetric} />
      <View style={{ height: 10 }} />
      <Segmented value={range} options={RANGE_OPTS} onChange={setRange} />

      {loading && !profile ? (
        <View style={styles.loading} />
      ) : points.length === 0 ? (
        <Text style={styles.empty}>{style.empty}</Text>
      ) : (
        <View style={{ marginTop: 12 }}>
          <LineChart data={points} unit={style.unit} color={style.color} />
          <View style={styles.foot}>
            <Text style={styles.footText}>
              最新{' '}
              <Text style={styles.footStrong}>
                {latest}
                {style.unit}
              </Text>
            </Text>
            <Text style={styles.footText}>
              区间变化{' '}
              <Text
                style={[
                  styles.footStrong,
                  { color: delta > 0 ? (metric === 'weight' ? colors.warn : colors.brand) : colors.accent },
                ]}
              >
                {delta > 0 ? '+' : ''}
                {delta}
                {style.unit}
              </Text>
            </Text>
          </View>
        </View>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  loading: { height: 150, marginTop: 12, backgroundColor: '#F0F1F4', borderRadius: 10 },
  empty: { fontSize: 13, color: colors.ink3, textAlign: 'center', paddingVertical: 24 },
  foot: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 10 },
  footText: { fontSize: 12, color: colors.ink3 },
  footStrong: { fontWeight: '800', color: colors.ink },
});
