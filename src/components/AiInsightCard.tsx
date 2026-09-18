/**
 * AI 健康分析卡片：替代原静态 aiHint 横幅。
 * 数据随 getHealthProfile 带出；「重新分析」显式调 refreshHealthInsight（mock/DeepSeek）。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { HealthInsight, InsightLevel } from '../mock/types';
import { api } from '../mock/api';
import { colors, radius } from '../theme';
import { PriorityBadge, Skeleton } from './ui';
import { useToast } from './Toast';

const LEVEL_COLOR: Record<InsightLevel, string> = {
  ok: colors.accent,
  warn: colors.warn,
  danger: colors.danger,
};

const LEVEL_DOT: Record<InsightLevel, string> = {
  ok: '🟢',
  warn: '🟡',
  danger: '🔴',
};

/** ISO 时间 → 「刚刚 / N分钟前 / N小时前 / N天前」。 */
function timeAgo(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime();
  if (isNaN(diff) || diff < 0) return '刚刚';
  const min = Math.floor(diff / 60000);
  if (min < 1) return '刚刚';
  if (min < 60) return `${min}分钟前`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}小时前`;
  return `${Math.floor(hr / 24)}天前`;
}

export function AiInsightCard({
  insight,
  petId,
  loading,
  onRegenerated,
}: {
  insight: HealthInsight | null | undefined;
  petId: string | null;
  loading?: boolean;
  onRegenerated: () => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function regenerate() {
    if (!petId || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.refreshHealthInsight(petId);
      onRegenerated();
      toast('分析已更新', 'sparkles');
    } catch (e) {
      setError(e instanceof Error ? e.message : '分析失败，请稍后重试');
    } finally {
      setBusy(false);
    }
  }

  // 首次加载中：骨架
  if (loading && !insight) {
    return (
      <View style={styles.wrap}>
        <Skeleton height={14} style={{ width: '40%' }} />
        <Skeleton height={14} style={{ width: '90%', marginTop: 10 }} />
        <Skeleton height={14} style={{ width: '70%', marginTop: 8 }} />
      </View>
    );
  }

  // 尚未生成：CTA
  if (!insight) {
    return (
      <View style={[styles.wrap, styles.emptyWrap]}>
        <Text style={styles.em}>🤖</Text>
        <View style={{ flex: 1 }}>
          <Text style={styles.emptyTitle}>还没有 AI 健康分析</Text>
          <Text style={styles.emptyText}>基于体重、体温、排便与免疫记录生成专属建议</Text>
        </View>
        <TouchableOpacity
          style={[styles.cta, busy && styles.ctaBusy]}
          activeOpacity={0.8}
          disabled={busy}
          onPress={regenerate}
        >
          <Text style={styles.ctaText}>{busy ? '分析中…' : '生成分析'}</Text>
        </TouchableOpacity>
      </View>
    );
  }

  const signals = insight.signals.slice(0, 3);

  return (
    <View style={styles.wrap}>
      <View style={styles.headRow}>
        <Text style={styles.em}>🤖</Text>
        <Text style={styles.headTitle}>AI 健康分析</Text>
        <PriorityBadge priority={insight.priority} code={insight.score.toFixed(1)} />
      </View>

      <Text style={styles.summary}>{insight.summary}</Text>

      {signals.length > 0 ? (
        <View style={styles.signalList}>
          {signals.map((s) => (
            <View key={s.id} style={styles.signalRow}>
              <Text style={styles.signalDot}>{LEVEL_DOT[s.level]}</Text>
              <Text style={[styles.signalText, { color: LEVEL_COLOR[s.level] === colors.accent ? colors.ink2 : LEVEL_COLOR[s.level] }]}>
                {s.text}
              </Text>
            </View>
          ))}
        </View>
      ) : null}

      <View style={styles.footRow}>
        <Text style={styles.footMeta}>
          {insight.source === 'deepseek' ? 'DeepSeek' : '规则引擎'} · {timeAgo(insight.generatedAt)}
        </Text>
        <TouchableOpacity hitSlop={8} disabled={busy} onPress={regenerate}>
          <Text style={[styles.regenerate, busy && { opacity: 0.5 }]}>
            {busy ? '分析中…' : '重新分析 ↻'}
          </Text>
        </TouchableOpacity>
      </View>

      {error ? (
        <View style={styles.errRow}>
          <Text style={styles.errText}>{error}</Text>
          <TouchableOpacity hitSlop={8} onPress={regenerate}>
            <Text style={styles.errRetry}>重试</Text>
          </TouchableOpacity>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    backgroundColor: colors.indigoSoft,
    borderWidth: 1,
    borderColor: colors.indigoBorder,
    borderRadius: radius.md,
    padding: 12,
    marginBottom: 14,
  },
  em: { fontSize: 20 },
  headRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  headTitle: { fontSize: 13, fontWeight: '700', color: '#4A55C9', flex: 1 },
  summary: { fontSize: 12, color: colors.ink2, marginTop: 8, lineHeight: 18 },
  signalList: { marginTop: 8, gap: 4 },
  signalRow: { flexDirection: 'row', gap: 6, alignItems: 'flex-start' },
  signalDot: { fontSize: 9, marginTop: 3 },
  signalText: { fontSize: 11, flex: 1, lineHeight: 16 },
  footRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 10,
  },
  footMeta: { fontSize: 10, color: colors.ink3 },
  regenerate: { fontSize: 11, fontWeight: '700', color: '#4A55C9' },
  emptyWrap: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  emptyTitle: { fontSize: 13, fontWeight: '700', color: colors.ink },
  emptyText: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  cta: {
    backgroundColor: colors.indigo,
    borderRadius: radius.pill,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  ctaBusy: { opacity: 0.6 },
  ctaText: { fontSize: 12, fontWeight: '700', color: '#fff' },
  errRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 8,
    backgroundColor: colors.dangerSoft,
    borderRadius: radius.md,
    padding: 8,
  },
  errText: { fontSize: 11, color: colors.danger, flex: 1 },
  errRetry: { fontSize: 11, fontWeight: '700', color: colors.danger },
});
