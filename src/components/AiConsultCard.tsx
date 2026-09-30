/**
 * AI 问诊主体：症状描述 → MiMo 初步判断 / 是否就医 / 居家护理建议。
 * 不带卡片外壳，由 AiHealthAssistantCard 组合。
 * 数据走 api.aiConsult（remote 走 MiMo，mock 本地规则回复）。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { isRemote } from '../api/client';
import { api } from '../mock/api';
import { AiConsultResult } from '../mock/types';
import { colors, radius } from '../theme';
import { Field, PrimaryButton } from './Form';
import { Icon } from './Icon';

/** 紧急度三档：同一陶土红里用深浅区分，不引入别的色相。 */
const URGENCY_STYLE = {
  low: { color: colors.brandLight, label: '低 · 居家观察' },
  medium: { color: colors.brand, label: '中 · 密切关注' },
  high: { color: colors.brandDeep, label: '高 · 尽快就医' },
} as const;

export function AiConsultBody({ petId }: { petId: string | null }) {
  const [symptoms, setSymptoms] = useState('');
  const [duration, setDuration] = useState('');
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
        duration: duration.trim(),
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
    <View>
      <Field
        label="症状描述"
        value={symptoms}
        onChangeText={setSymptoms}
        placeholder="如：两天没吃饭、精神差、呕吐两次"
        multiline
      />
      <View style={{ height: 10 }} />
      <Field
        label="持续时长"
        value={duration}
        onChangeText={setDuration}
        placeholder="自定义，如 2 天 / 一周 / 反复发作"
      />

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <PrimaryButton
        label={busy ? 'AI 分析中…' : '开始问诊'}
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
            {result.seeVet ? (
              <View style={styles.seeVetRow}>
                <Icon name="heart" size={12} color={colors.danger} strokeWidth={2} />
                <Text style={styles.seeVet}>建议就医</Text>
              </View>
            ) : null}
          </View>
          <Text style={styles.resultSummary}>{result.summary}</Text>
          {result.homeCare.length > 0 ? (
            <View style={styles.careList}>
              <View style={styles.careTitleRow}>
                <Icon name="home" size={13} color={colors.ink2} strokeWidth={1.9} />
                <Text style={styles.careTitle}>居家护理</Text>
              </View>
              {result.homeCare.map((c, i) => (
                <Text key={i} style={styles.careItem}>· {c}</Text>
              ))}
            </View>
          ) : null}
          <Text style={styles.warning}>{result.warning}</Text>
          <Text style={styles.srcLine}>{isRemote() ? '由 MiMo 大模型分析' : '本地演示规则（未接 AI 服务）'}</Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  srcLine: { fontSize: 9, color: colors.ink3, marginTop: 6, fontStyle: 'italic' },
  error: { color: colors.danger, fontSize: 12, marginTop: 8 },
  result: {
    marginTop: 12,
    backgroundColor: colors.brandTint,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: colors.brandSoft,
  },
  resultHead: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  urgBadge: { borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3 },
  urgText: { fontSize: 11, fontWeight: '800' },
  seeVetRow: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  seeVet: { fontSize: 11, fontWeight: '700', color: colors.danger },
  resultSummary: { fontSize: 13, fontWeight: '700', color: colors.ink, marginTop: 8, lineHeight: 19 },
  careList: { marginTop: 8, gap: 3 },
  careTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 5 },
  careTitle: { fontSize: 12, fontWeight: '700', color: colors.ink2 },
  careItem: { fontSize: 12, color: colors.ink2, lineHeight: 18 },
  warning: { fontSize: 10, color: colors.ink3, marginTop: 8 },
});
