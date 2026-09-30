/**
 * AI 健康周报展示块：只渲染已生成的周报 + 复制按钮。
 * 生成动作在 AnalysisHistorySheet 里（周报已降级为历史快照，不再占主屏）。
 */
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { isRemote } from '../api/client';
import { AiWeeklyReport } from '../mock/types';
import { colors, radius } from '../theme';
import { PrimaryButton } from './Form';
import { Icon } from './Icon';
import { useToast } from './Toast';

/** 星级评分：线性星形图标按数量排一行。 */
function Stars({ count, size = 12 }: { count: number; size?: number }) {
  return (
    <View style={styles.stars}>
      {Array.from({ length: count }, (_, i) => (
        <Icon key={i} name="star" size={size} color={colors.brandDeep} strokeWidth={1.8} />
      ))}
    </View>
  );
}

export function AiWeeklyReportView({ report }: { report: AiWeeklyReport }) {
  const toast = useToast();

  return (
    <View style={styles.report}>
      <View style={styles.titleRow}>
        <Text style={styles.title}>{report.title}</Text>
        <Stars count={report.stars} />
      </View>
      <Text style={styles.body}>{report.body}</Text>
      <Text style={styles.srcLine}>{isRemote() ? '由 MiMo 生成' : '本地演示文案（未接 AI 服务）'}</Text>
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
        label="复制周报文案"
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
  );
}

const styles = StyleSheet.create({
  srcLine: { fontSize: 9, color: colors.ink3, marginTop: 6, fontStyle: 'italic' },
  report: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: colors.brandSoft,
  },
  titleRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  title: { fontSize: 15, fontWeight: '800', color: colors.ink, flex: 1 },
  stars: { flexDirection: 'row', gap: 2 },
  body: { fontSize: 12, color: colors.ink2, marginTop: 8, lineHeight: 19 },
  hlList: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 10 },
  hlChip: {
    backgroundColor: colors.card,
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  hlText: { fontSize: 11, color: colors.brandDeep, fontWeight: '600' },
});
