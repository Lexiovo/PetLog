/**
 * AI 健康周报卡：本周档案数据 → MiMo 生成可分享周报文案。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { api } from '../mock/api';
import { AiWeeklyReport } from '../mock/types';
import { colors, radius } from '../theme';
import { PrimaryButton } from './Form';
import { useToast } from './Toast';
import { Card } from './ui';

export function AiWeeklyReportCard({ petId }: { petId: string | null }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<AiWeeklyReport | null>(null);

  async function generate() {
    if (!petId || busy) return;
    setBusy(true);
    setError(null);
    try {
      setReport(await api.aiWeeklyReport(petId));
    } catch (e) {
      setError(e instanceof Error ? e.message : '周报生成失败，请稍后重试');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <View style={styles.headRow}>
        <Text style={styles.headEm}>📊</Text>
        <Text style={styles.headTitle}>AI 健康周报</Text>
        <TouchableOpacity hitSlop={8} disabled={busy} onPress={generate}>
          <Text style={styles.genLink}>{report ? '重新生成 ↻' : '生成周报'}</Text>
        </TouchableOpacity>
      </View>

      {!report && !busy ? (
        <TouchableOpacity activeOpacity={0.8} onPress={generate}>
          <View style={styles.emptyCta}>
            <Text style={styles.emptyText}>一键生成本周健康总结，截图即可分享 ✨</Text>
          </View>
        </TouchableOpacity>
      ) : null}

      {busy ? <Text style={styles.busy}>✨ AI 正在撰写周报…</Text> : null}
      {error ? <Text style={styles.error}>{error}</Text> : null}

      {report ? (
        <View style={styles.report}>
          <View style={styles.titleRow}>
            <Text style={styles.title}>{report.title}</Text>
            <Text style={styles.stars}>{'⭐'.repeat(report.stars)}</Text>
          </View>
          <Text style={styles.body}>{report.body}</Text>
          {report.highlights.length > 0 ? (
            <View style={styles.hlList}>
              {report.highlights.map((h, i) => (
                <View key={i} style={styles.hlChip}>
                  <Text style={styles.hlText}>{h}</Text>
                </View>
              ))}
            </View>
          ) : null}
          <PrimaryButton
            label="📋 复制周报文案"
            onPress={() => {
              // 复制到剪贴板（Web navigator.clipboard；不可用时降级 toast 文案）
              const text = `${report.title}\n${report.body}\n${report.highlights.map((h) => `· ${h}`).join('\n')}`;
              if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
                navigator.clipboard.writeText(text).catch(() => undefined);
              }
              toast('周报已复制，快去分享吧', 'check');
            }}
            style={{ marginTop: 10 }}
          />
        </View>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  headRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 10 },
  headEm: { fontSize: 20 },
  headTitle: { fontSize: 15, fontWeight: '800', color: colors.ink, flex: 1 },
  genLink: { fontSize: 12, fontWeight: '700', color: colors.brandDeep },
  emptyCta: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    paddingVertical: 18,
    alignItems: 'center',
  },
  emptyText: { fontSize: 12, color: colors.brandDeep, fontWeight: '600' },
  busy: { fontSize: 12, color: colors.indigo, paddingVertical: 12, textAlign: 'center' },
  error: { color: colors.danger, fontSize: 12 },
  report: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: '#FFE3D2',
  },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  title: { fontSize: 15, fontWeight: '800', color: colors.ink, flex: 1 },
  stars: { fontSize: 11 },
  body: { fontSize: 12, color: colors.ink2, marginTop: 8, lineHeight: 19 },
  hlList: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 10 },
  hlChip: {
    backgroundColor: '#fff',
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  hlText: { fontSize: 11, color: colors.brandDeep, fontWeight: '600' },
});
