/**
 * AI 告警解读弹层：告警 → 可能原因 / 严重程度 / 处理建议（MiMo）。
 */
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { api } from '../mock/api';
import { AiAlertExplanation, Alert } from '../mock/types';
import { colors, radius } from '../theme';
import { PrimaryButton } from './Form';
import { Sheet } from './Sheet';

const SEV = {
  low: { color: colors.accent, label: '低风险' },
  medium: { color: colors.warn, label: '中风险' },
  high: { color: colors.danger, label: '高风险' },
} as const;

export function AiAlertExplainSheet({
  alert,
  onClose,
}: {
  alert: Alert | null;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AiAlertExplanation | null>(null);

  // 每次打开重新解读（alert 变化即拉取）
  useEffect(() => {
    if (!alert) return;
    let alive = true;
    setBusy(true);
    setError(null);
    setResult(null);
    api
      .aiExplainAlert(alert.id)
      .then((r) => {
        if (alive) setResult(r);
      })
      .catch((e) => {
        if (alive) setError(e instanceof Error ? e.message : '解读失败，请稍后重试');
      })
      .finally(() => {
        if (alive) setBusy(false);
      });
    return () => {
      alive = false;
    };
  }, [alert]);

  const sev = result ? SEV[result.severity] : null;

  return (
    <Sheet visible={!!alert} onClose={onClose} title="AI 告警解读">
      {alert ? (
        <View style={styles.alertBox}>
          <Text style={styles.alertTitle}>
            {alert.icon} {alert.title}
          </Text>
          <Text style={styles.alertDesc}>
            {alert.desc} · {alert.time}
          </Text>
        </View>
      ) : null}

      {busy ? <Text style={styles.busy}>✨ AI 解读中…</Text> : null}
      {error ? <Text style={styles.error}>{error}</Text> : null}

      {result && sev ? (
        <View style={styles.result}>
          <View style={styles.sevRow}>
            <View style={[styles.sevBadge, { backgroundColor: sev.color + '22' }]}>
              <Text style={[styles.sevText, { color: sev.color }]}>{sev.label}</Text>
            </View>
            {result.isUrgent ? <Text style={styles.urgent}>⚡ 需要尽快处理</Text> : null}
          </View>
          <Text style={styles.rowTitle}>🔍 可能原因</Text>
          <Text style={styles.rowText}>{result.cause}</Text>
          <Text style={styles.rowTitle}>💡 建议处理</Text>
          <Text style={styles.rowText}>{result.action}</Text>
          <Text style={styles.warn}>⚠️ AI 分析仅供参考，异常持续请咨询执业兽医</Text>
        </View>
      ) : null}

      <PrimaryButton label="知道了" onPress={onClose} style={{ marginTop: 12 }} />
    </Sheet>
  );
}

const styles = StyleSheet.create({
  alertBox: {
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    padding: 12,
    marginBottom: 12,
  },
  alertTitle: { fontSize: 14, fontWeight: '700', color: colors.ink },
  alertDesc: { fontSize: 11, color: colors.ink3, marginTop: 4 },
  busy: { fontSize: 12, color: colors.indigo, paddingVertical: 16, textAlign: 'center' },
  error: { color: colors.danger, fontSize: 12, paddingVertical: 8 },
  result: {
    backgroundColor: colors.indigoSoft,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: colors.indigoBorder,
  },
  sevRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  sevBadge: { borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3 },
  sevText: { fontSize: 11, fontWeight: '800' },
  urgent: { fontSize: 11, fontWeight: '700', color: colors.danger },
  rowTitle: { fontSize: 12, fontWeight: '700', color: colors.ink2, marginTop: 10 },
  rowText: { fontSize: 13, color: colors.ink, marginTop: 3, lineHeight: 19 },
  warn: { fontSize: 10, color: colors.ink3, marginTop: 10 },
});
