/**
 * AI 健康分析卡片（「健康解读」区块）：替代原静态 aiHint 横幅。
 * 数据随 getHealthProfile 带出；「重新分析」显式调 refreshHealthInsight（mock/DeepSeek）。
 *
 * 折叠：默认只露一行结论摘要，点标题栏展开证据（signals / 来源 / 重新分析）——
 * 整块原本太高，把档案页主视图压没了。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { HealthInsight, InsightLevel } from '../mock/types';
import { api } from '../mock/api';
import { colors, radius } from '../theme';
import { Skeleton } from './ui';
import { Icon } from './Icon';
import { useToast } from './Toast';

const LEVEL_COLOR: Record<InsightLevel, string> = {
  ok: colors.ok,
  warn: colors.brand,
  danger: colors.brandDeep,
};

/** ok 信号用中性墨色（浅陶土压不住 11px 正文），warn/danger 用陶土红。 */
const LEVEL_TEXT: Record<InsightLevel, string> = {
  ok: colors.ink2,
  warn: colors.brandDeep,
  danger: colors.brandDeep,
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
  prevScore,
  onRegenerated,
}: {
  insight: HealthInsight | null | undefined;
  petId: string | null;
  loading?: boolean;
  /** 上一次分析的评分；用于「较上次 ±x.x」。null/缺省则不显示。 */
  prevScore?: number | null;
  onRegenerated: () => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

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
        <Icon name="cpu" size={20} color={colors.brandDeep} strokeWidth={1.8} />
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
  const delta = prevScore == null ? null : insight.score - prevScore;
  const deltaColor =
    delta == null || Math.abs(delta) < 0.05
      ? colors.ink3
      : delta > 0
        ? colors.brandDeep
        : colors.brand;

  return (
    <View style={styles.wrap}>
      {/* 头部常驻：标题 + 评分 + 展开箭头；点整行折叠/展开 */}
      <TouchableOpacity
        style={styles.headRow}
        activeOpacity={0.7}
        onPress={() => setOpen((v) => !v)}
      >
        <Icon name="cpu" size={18} color={colors.brandDeep} strokeWidth={1.8} />
        <Text style={styles.headTitle}>AI 健康分析</Text>
        {delta != null ? (
          <Text style={[styles.delta, { color: deltaColor }]}>
            较上次 {delta > 0 ? '+' : delta < 0 ? '−' : '±'}
            {Math.abs(delta).toFixed(1)}
          </Text>
        ) : null}
        <Icon
          name={open ? 'chevron-up' : 'chevron-down'}
          size={15}
          color={colors.ink3}
          strokeWidth={2}
        />
      </TouchableOpacity>

      {/* 收起时也把结论留一行，不必展开才知道好不好 */}
      <Text style={styles.summary} numberOfLines={open ? undefined : 2}>
        {insight.summary}
      </Text>

      {open ? (
        <>
          {signals.length > 0 ? (
            <View style={styles.signalList}>
              {signals.map((s) => (
                <View key={s.id} style={styles.signalRow}>
                  <View style={[styles.signalDot, { backgroundColor: LEVEL_COLOR[s.level] }]} />
                  <Text style={[styles.signalText, { color: LEVEL_TEXT[s.level] }]}>{s.text}</Text>
                </View>
              ))}
            </View>
          ) : null}

          <View style={styles.footRow}>
            <Text style={styles.footMeta}>{timeAgo(insight.generatedAt)}</Text>
            <TouchableOpacity hitSlop={8} disabled={busy} onPress={regenerate}>
              <Text style={[styles.regenerate, busy && { opacity: 0.5 }]}>
                {busy ? '分析中…' : '重新分析'}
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
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    backgroundColor: colors.brandTint,
    borderWidth: 1,
    borderColor: colors.brandSoft,
    borderRadius: radius.md,
    padding: 12,
    marginBottom: 12,
  },
  headRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  headTitle: { fontSize: 13, fontWeight: '700', color: colors.brandDeep, flex: 1 },
  delta: { fontSize: 10, fontWeight: '700' },
  summary: { fontSize: 12, color: colors.ink2, marginTop: 8, lineHeight: 18 },
  signalList: { marginTop: 10, gap: 4 },
  signalRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-start' },
  signalDot: { width: 7, height: 7, borderRadius: 4, marginTop: 5 },
  signalText: { fontSize: 11, flex: 1, lineHeight: 16 },
  footRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 10,
  },
  footMeta: { fontSize: 10, color: colors.ink3 },
  regenerate: { fontSize: 11, fontWeight: '700', color: colors.brandDeep },
  emptyWrap: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  emptyTitle: { fontSize: 13, fontWeight: '700', color: colors.ink },
  emptyText: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  cta: {
    backgroundColor: colors.brand,
    borderRadius: radius.pill,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  ctaBusy: { opacity: 0.6 },
  ctaText: { fontSize: 12, fontWeight: '700', color: '#FFFFFF' },
  errRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 8,
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    padding: 8,
  },
  errText: { fontSize: 11, color: colors.brandDeep, flex: 1 },
  errRetry: { fontSize: 11, fontWeight: '700', color: colors.brandDeep },
});
