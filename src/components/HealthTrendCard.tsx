/**
 * 体重趋势卡片：单指标（体重）折线，复用零依赖 LineChart。
 * 数据源：weightLog。只保留体重 + 时间区间两档切换。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { HealthProfile } from '../mock/types';
import { colors, radius } from '../theme';
import { Card } from './ui';
import { Segmented } from './Form';
import { LineChart, LinePoint } from './LineChart';

type Range = '3m' | '6m' | '12m';

const RANGE_MONTHS: Record<Range, number> = { '3m': 3, '6m': 6, '12m': 12 };
const RANGE_OPTS: { value: Range; label: string }[] = [
  { value: '3m', label: '近3月' },
  { value: '6m', label: '近6月' },
  { value: '12m', label: '近一年' },
];

const STYLE = { unit: 'kg', empty: '还没有体重记录，点「记录体重」添加' };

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

export function HealthTrendCard({
  profile,
  loading,
}: {
  profile: HealthProfile | null;
  loading?: boolean;
}) {
  const [range, setRange] = useState<Range>('12m');

  const entries = (profile?.weightLog ?? []).map((e) => ({ date: e.date, value: e.kg }));
  const points = toSeriesPoints(entries, range);
  const sortedEntries = entries.slice().sort((a, b) => a.date.localeCompare(b.date));
  const latest = sortedEntries.length > 0 ? sortedEntries[sortedEntries.length - 1].value : undefined;
  const delta =
    points.length >= 2
      ? Math.round((points[points.length - 1].value - points[0].value) * 100) / 100
      : 0;

  return (
    <Card>
      <Segmented value={range} options={RANGE_OPTS} onChange={setRange} />

      {loading && !profile ? (
        <View style={styles.loading} />
      ) : points.length === 0 ? (
        <Text style={styles.empty}>{STYLE.empty}</Text>
      ) : (
        <View style={{ marginTop: 14 }}>
          <View style={styles.bigRow}>
            <Text style={styles.bigNum}>{latest}</Text>
            <Text style={styles.bigUnit}>{STYLE.unit}</Text>
            <View style={[styles.deltaChip, { backgroundColor: delta === 0 ? colors.neutralSoft : colors.brandSoft }]}>
              <Text
                style={[
                  styles.deltaText,
                  { color: delta === 0 ? colors.ink3 : colors.brandDeep },
                ]}
              >
                {delta > 0 ? '↗ +' : delta < 0 ? '↘ ' : '→ '}
                {delta}
                {STYLE.unit}
              </Text>
            </View>
            <Text style={styles.deltaLabel}>{RANGE_OPTS.find((r) => r.value === range)?.label}</Text>
          </View>
          <LineChart data={points} unit={STYLE.unit} color={colors.brand} />
        </View>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  loading: { height: 150, marginTop: 12, backgroundColor: colors.neutralSoft, borderRadius: 10 },
  empty: { fontSize: 13, color: colors.ink3, textAlign: 'center', paddingVertical: 24 },
  bigRow: { flexDirection: 'row', alignItems: 'baseline', gap: 6, marginBottom: 4, flexWrap: 'wrap' },
  bigNum: { fontSize: 34, fontWeight: '800', color: colors.ink, letterSpacing: -1 },
  bigUnit: { fontSize: 15, fontWeight: '700', color: colors.ink2 },
  deltaChip: {
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
    marginLeft: 4,
    alignSelf: 'center',
  },
  deltaText: { fontSize: 11, fontWeight: '800' },
  deltaLabel: { fontSize: 11, color: colors.ink3, marginLeft: 2, alignSelf: 'center' },
});
