/**
 * AI 问诊卡：症状描述 → MiMo 初步判断 / 是否就医 / 居家护理建议。
 * 数据走 api.aiConsult（remote 走 MiMo，mock 本地规则回复）。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { api } from '../mock/api';
import { AiConsultResult } from '../mock/types';
import { colors, radius } from '../theme';
import { Field, PrimaryButton, Segmented } from './Form';
import { Card } from './ui';

const URGENCY_STYLE = {
  low: { color: colors.accent, label: '低 · 居家观察' },
  medium: { color: colors.warn, label: '中 · 密切关注' },
  high: { color: colors.danger, label: '高 · 尽快就医' },
} as const;

type Duration = 'today' | 'days' | 'week';

const DURATION_OPTS: { value: Duration; label: string }[] = [
  { value: 'today', label: '今天' },
  { value: 'days', label: '2-3天' },
  { value: 'week', label: '一周+' },
];

export function AiConsultCard({ petId }: { petId: string | null }) {
  const [symptoms, setSymptoms] = useState('');
  const [duration, setDuration] = useState<Duration>('today');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AiConsultResult | null>(null);

  async function onSubmit() {
    if (!petId || busy) return;
    if (symptoms.trim().length < 2) {
      setError('请先描述一下症状');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await api.aiConsult(petId, {
        symptoms,
        duration: DURATION_OPTS.find((o) => o.value === duration)?.label ?? '',
      });
      setResult(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : '问诊失败，请稍后重试');
    } finally {
      setBusy(false);
    }
  }

  const urg = result ? URGENCY_STYLE[result.urgency] : null;

  return (
    <Card>
      <View style={styles.headRow}>
        <Text style={styles.headEm}>🩺</Text>
        <Text style={styles.headTitle}>AI 问诊</Text>
        <Text style={styles.headSub}>描述症状，AI 初步分析</Text>
      </View>

      <Field
        label="症状描述"
        value={symptoms}
        onChangeText={setSymptoms}
        placeholder="如：两天没吃饭、精神差、呕吐两次"
        multiline
      />
      <View style={{ height: 10 }} />
      <Segmented label="持续时长" value={duration} options={DURATION_OPTS} onChange={setDuration} />

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <PrimaryButton
        label={busy ? 'AI 分析中…' : '🩺 开始问诊'}
        onPress={onSubmit}
        loading={busy}
        style={{ marginTop: 12 }}
      />

      {result && urg ? (
        <View style={styles.result}>
          <View style={styles.resultHead}>
            <View style={[styles.urgBadge, { backgroundColor: urg.color + '22' }]}>
              <Text style={[styles.urgText, { color: urg.color }]}>{urg.label}</Text>
            </View>
            {result.seeVet ? <Text style={styles.seeVet}>🏥 建议就医</Text> : null}
          </View>
          <Text style={styles.resultSummary}>{result.summary}</Text>
          {result.homeCare.length > 0 ? (
            <View style={styles.careList}>
              <Text style={styles.careTitle}>🏠 居家护理</Text>
              {result.homeCare.map((c, i) => (
                <Text key={i} style={styles.careItem}>· {c}</Text>
              ))}
            </View>
          ) : null}
          <Text style={styles.warning}>⚠️ {result.warning}</Text>
        </View>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  headRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 12 },
  headEm: { fontSize: 20 },
  headTitle: { fontSize: 15, fontWeight: '800', color: colors.ink },
  headSub: { fontSize: 11, color: colors.ink3, marginLeft: 'auto' },
  error: { color: colors.danger, fontSize: 12, marginTop: 8 },
  result: {
    marginTop: 12,
    backgroundColor: colors.indigoSoft,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: colors.indigoBorder,
  },
  resultHead: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  urgBadge: { borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3 },
  urgText: { fontSize: 11, fontWeight: '800' },
  seeVet: { fontSize: 11, fontWeight: '700', color: colors.danger },
  resultSummary: { fontSize: 13, fontWeight: '700', color: colors.ink, marginTop: 8, lineHeight: 19 },
  careList: { marginTop: 8, gap: 3 },
  careTitle: { fontSize: 12, fontWeight: '700', color: colors.ink2 },
  careItem: { fontSize: 12, color: colors.ink2, lineHeight: 18 },
  warning: { fontSize: 10, color: colors.ink3, marginTop: 8 },
});
