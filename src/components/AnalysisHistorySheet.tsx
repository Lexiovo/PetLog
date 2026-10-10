/**
 * 分析历史 Sheet：AI 健康分析 / AI 健康周报的统一时间线。
 * 三个内部视图共用一个 Sheet（list → compare / detail），避免嵌套 Sheet 的显隐抖动。
 * - list：时间线 + 勾选两条 analysis 做对比 + 「生成周报」入口
 * - compare：两条 analysis 并排看评分变化与信号增减
 * - detail：某条周报的完整内容
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { api } from '../mock/api';
import { AiHistoryItem, InsightLevel } from '../mock/types';
import { colors, radius } from '../theme';
import { AiWeeklyReportView } from './AiWeeklyReportCard';
import { PrimaryButton } from './Form';
import { Icon } from './Icon';
import { Sheet } from './Sheet';
import { useToast } from './Toast';

const LEVEL_COLOR: Record<InsightLevel, string> = {
  ok: colors.ok,
  warn: colors.brand,
  danger: colors.brandDeep,
};

/** 线性星形图标按数量排一行（替代 emoji 星）。 */
function Stars({ count, size = 11 }: { count: number; size?: number }) {
  return (
    <View style={styles.stars}>
      {Array.from({ length: count }, (_, i) => (
        <Icon key={i} name="star" size={size} color={colors.brandDeep} strokeWidth={1.8} />
      ))}
    </View>
  );
}

/** ISO → 「09月08日」（历史列表要看绝对日期，不是相对时间）。 */
function formatDate(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  const p = (n: number) => n.toString().padStart(2, '0');
  return `${p(d.getMonth() + 1)}月${p(d.getDate())}日`;
}

/** ISO → 「09月08日 10:24」。 */
function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return '—';
  const p = (n: number) => n.toString().padStart(2, '0');
  return `${p(d.getMonth() + 1)}月${p(d.getDate())}日 ${p(d.getHours())}:${p(d.getMinutes())}`;
}

type SheetView = 'list' | 'compare' | 'detail';
type InsightItem = Extract<AiHistoryItem, { kind: 'insight' }>;
type ReportItem = Extract<AiHistoryItem, { kind: 'weeklyReport' }>;

export function AnalysisHistorySheet({
  visible,
  petId,
  history,
  onClose,
  onChanged,
}: {
  visible: boolean;
  petId: string | null;
  /** 来自 getHealthProfile，最新在前。 */
  history: AiHistoryItem[];
  onClose: () => void;
  /** 生成周报后让父级刷新（bump dataVersion）。 */
  onChanged: () => void;
}) {
  const toast = useToast();
  const [view, setView] = useState<SheetView>('list');
  const [selected, setSelected] = useState<string[]>([]);
  const [detail, setDetail] = useState<ReportItem | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 关闭时复位，避免下次打开残留上次的勾选/视图
  if (!visible && (view !== 'list' || selected.length > 0 || detail)) {
    setView('list');
    setSelected([]);
    setDetail(null);
    setError(null);
  }

  async function generateReport() {
    if (!petId || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.aiWeeklyReport(petId);
      onChanged();
      toast('周报已生成并存入历史', 'check');
    } catch (e) {
      setError(e instanceof Error ? e.message : '周报生成失败，请稍后重试');
    } finally {
      setBusy(false);
    }
  }

  /** 勾选 analysis 做对比：最多 2 条，选第 3 条时替换掉最早勾的那条。 */
  function toggleSelect(item: AiHistoryItem) {
    if (item.kind !== 'insight') return;
    setSelected((prev) => {
      if (prev.includes(item.id)) return prev.filter((id) => id !== item.id);
      return prev.length < 2 ? [...prev, item.id] : [prev[1], item.id];
    });
  }

  function openDetail(item: AiHistoryItem) {
    if (item.kind !== 'weeklyReport') return;
    setDetail(item as ReportItem);
    setView('detail');
  }

  function goCompare() {
    if (selected.length !== 2) return;
    setView('compare');
  }

  const insightItems: InsightItem[] = history.filter(
    (h): h is InsightItem => h.kind === 'insight',
  );
  // 对比用的两条：按时间升序（旧 → 新）
  const pair: InsightItem[] = selected
    .map((id) => insightItems.find((h) => h.id === id))
    .filter((x): x is InsightItem => x !== undefined)
    .sort((a, b) => a.generatedAt.localeCompare(b.generatedAt));
  const [olderItem, newerItem] = pair;

  return (
    <Sheet
      visible={visible}
      onClose={onClose}
      title={view === 'compare' ? '分析对比' : view === 'detail' ? '健康周报' : '分析历史'}
      tall
    >
      {view === 'list' ? (
        <>
          <TouchableOpacity
            activeOpacity={0.8}
            style={[styles.genBtn, busy && { opacity: 0.5 }]}
            disabled={busy}
            onPress={generateReport}
          >
            <Text style={styles.genText}>{busy ? 'AI 正在撰写周报…' : '生成本周健康周报'}</Text>
          </TouchableOpacity>
          {error ? <Text style={styles.error}>{error}</Text> : null}

          {history.length === 0 ? (
            <Text style={styles.empty}>还没有分析记录，点上方按钮生成一份周报吧</Text>
          ) : (
            <View style={styles.list}>
              {history.map((item) => {
                const isInsight = item.kind === 'insight';
                const checked = selected.includes(item.id);
                return (
                  <TouchableOpacity
                    key={item.id}
                    activeOpacity={0.8}
                    style={[styles.row, checked && styles.rowOn]}
                    onPress={() => (isInsight ? toggleSelect(item) : openDetail(item))}
                  >
                    {isInsight ? (
                      <View style={[styles.check, checked && styles.checkOn]}>
                        {checked ? (
                          <Icon name="check" size={11} color="#FFFFFF" strokeWidth={3} />
                        ) : null}
                      </View>
                    ) : (
                      <View style={styles.rowIconBox}>
                        <Icon name="trendingUp" size={14} color={colors.brandDeep} strokeWidth={1.8} />
                      </View>
                    )}
                    <View style={{ flex: 1 }}>
                      <Text style={styles.rowTitle} numberOfLines={2}>
                        {isInsight ? item.payload.summary : item.payload.title}
                      </Text>
                      <View style={styles.rowMeta}>
                        <Text style={styles.rowDate}>{formatDate(item.generatedAt)}</Text>
                        {isInsight ? (
                          <View style={styles.scoreChip}>
                            <Text style={styles.scoreChipText}>{item.payload.score.toFixed(1)}</Text>
                          </View>
                        ) : (
                          <Stars count={item.payload.stars} />
                        )}
                        {!isInsight ? <Text style={styles.rowHint}>查看 ›</Text> : null}
                      </View>
                    </View>
                  </TouchableOpacity>
                );
              })}
            </View>
          )}

          {selected.length === 2 ? (
            <PrimaryButton label="对比所选 2 条分析" onPress={goCompare} style={{ marginTop: 8 }} />
          ) : selected.length === 1 ? (
            <Text style={styles.tip}>再勾选一条分析即可对比</Text>
          ) : (
            <Text style={styles.tip}>勾选两条分析可并排对比</Text>
          )}
        </>
      ) : null}

      {view === 'compare' && olderItem && newerItem ? (
        <CompareView older={olderItem} newer={newerItem} onBack={() => setView('list')} />
      ) : null}

      {view === 'detail' && detail ? (
        <View>
          <TouchableOpacity hitSlop={8} onPress={() => setView('list')}>
            <Text style={styles.back}>‹ 返回列表</Text>
          </TouchableOpacity>
          <Text style={styles.detailDate}>{formatDateTime(detail.generatedAt)}</Text>
          <AiWeeklyReportView report={detail.payload} />
        </View>
      ) : null}
    </Sheet>
  );
}

/** 两条 analysis 并排：评分变化 + 信号按 id 配对增减。 */
function CompareView({
  older,
  newer,
  onBack,
}: {
  older: InsightItem;
  newer: InsightItem;
  onBack: () => void;
}) {
  const a = older.payload;
  const b = newer.payload;
  const delta = b.score - a.score;
  const deltaColor =
    Math.abs(delta) < 0.05 ? colors.ink3 : delta > 0 ? colors.brandDeep : colors.brand;

  // 信号按 id 配对：先旧后新，未配对的各占一行
  const ids: string[] = [];
  for (const s of a.signals) if (!ids.includes(s.id)) ids.push(s.id);
  for (const s of b.signals) if (!ids.includes(s.id)) ids.push(s.id);
  const rows = ids.map((id) => ({
    id,
    left: a.signals.find((s) => s.id === id) ?? null,
    right: b.signals.find((s) => s.id === id) ?? null,
  }));

  return (
    <View>
      <TouchableOpacity hitSlop={8} onPress={onBack}>
        <Text style={styles.back}>‹ 返回列表</Text>
      </TouchableOpacity>

      <View style={styles.scoreBox}>
        <View style={styles.scoreCol}>
          <Text style={styles.scoreLabel}>{formatDate(a.generatedAt)}</Text>
          <Text style={styles.scoreNum}>{a.score.toFixed(1)}</Text>
        </View>
        <Text style={styles.scoreArrow}>→</Text>
        <View style={styles.scoreCol}>
          <Text style={styles.scoreLabel}>{formatDate(b.generatedAt)}</Text>
          <Text style={styles.scoreNum}>{b.score.toFixed(1)}</Text>
        </View>
        <View style={[styles.deltaBadge, { backgroundColor: deltaColor + '22' }]}>
          <Text style={[styles.deltaText, { color: deltaColor }]}>
            {delta > 0 ? '+' : delta < 0 ? '−' : '±'}
            {Math.abs(delta).toFixed(1)}
          </Text>
        </View>
      </View>

      <Text style={styles.cmpTitle}>信号对照</Text>
      <View style={styles.cmpHead}>
        <Text style={styles.cmpHeadText}>{formatDate(a.generatedAt)}</Text>
        <Text style={styles.cmpHeadText}>{formatDate(b.generatedAt)}</Text>
      </View>
      {rows.map((r) => {
        const levelChanged = r.left && r.right && r.left.level !== r.right.level;
        return (
          <View key={r.id} style={[styles.cmpRow, levelChanged && styles.cmpRowChanged]}>
            <View style={styles.cmpCell}>
              {r.left ? (
                <>
                  <View style={[styles.cmpDot, { backgroundColor: LEVEL_COLOR[r.left.level] }]} />
                  <Text style={styles.cmpText}>{r.left.text}</Text>
                </>
              ) : (
                <Text style={styles.cmpEmpty}>—</Text>
              )}
            </View>
            <View style={styles.cmpDivider} />
            <View style={styles.cmpCell}>
              {r.right ? (
                <>
                  <View style={[styles.cmpDot, { backgroundColor: LEVEL_COLOR[r.right.level] }]} />
                  <Text style={styles.cmpText}>{r.right.text}</Text>
                </>
              ) : (
                <Text style={styles.cmpEmpty}>—</Text>
              )}
            </View>
          </View>
        );
      })}
      <View style={styles.cmpFoot}>
        <Text style={styles.cmpFootText}>{a.summary}</Text>
        <Text style={styles.cmpFootText}>{b.summary}</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  genBtn: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    paddingVertical: 14,
    alignItems: 'center',
  },
  genText: { fontSize: 13, fontWeight: '700', color: colors.brandDeep },
  error: { color: colors.danger, fontSize: 12, marginTop: 8 },
  empty: { fontSize: 12, color: colors.ink3, textAlign: 'center', paddingVertical: 28 },
  list: { gap: 8, marginTop: 12 },
  row: {
    flexDirection: 'row',
    gap: 10,
    alignItems: 'flex-start',
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
    borderColor: 'transparent',
  },
  rowOn: { borderColor: colors.brandSoft, backgroundColor: colors.brandTint },
  check: {
    width: 18,
    height: 18,
    borderRadius: 5,
    borderWidth: 1.5,
    borderColor: colors.line,
    marginTop: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkOn: { backgroundColor: colors.brand, borderColor: colors.brand },
  rowIconBox: { width: 18, alignItems: 'center', marginTop: 1 },
  rowTitle: { fontSize: 13, fontWeight: '700', color: colors.ink, lineHeight: 18 },
  rowMeta: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 5 },
  rowDate: { fontSize: 10, color: colors.ink3 },
  scoreChip: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.pill,
    paddingHorizontal: 7,
    paddingVertical: 1,
  },
  scoreChipText: { fontSize: 10, fontWeight: '800', color: colors.brandDeep },
  stars: { flexDirection: 'row', gap: 1 },
  rowHint: { fontSize: 10, color: colors.brandDeep, fontWeight: '700', marginLeft: 'auto' },
  tip: { fontSize: 11, color: colors.ink3, textAlign: 'center', marginTop: 10 },
  back: { fontSize: 13, fontWeight: '700', color: colors.brandDeep, marginBottom: 10 },
  detailDate: { fontSize: 10, color: colors.ink3, marginBottom: 8 },

  scoreBox: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 12,
    backgroundColor: colors.brandTint,
    borderRadius: radius.md,
    padding: 14,
    borderWidth: 1,
    borderColor: colors.brandSoft,
  },
  scoreCol: { alignItems: 'center', minWidth: 64 },
  scoreLabel: { fontSize: 10, color: colors.ink3 },
  scoreNum: { fontSize: 22, fontWeight: '800', color: colors.ink, marginTop: 2 },
  scoreArrow: { fontSize: 16, color: colors.ink3 },
  deltaBadge: { borderRadius: 6, paddingHorizontal: 8, paddingVertical: 3 },
  deltaText: { fontSize: 12, fontWeight: '800' },

  cmpTitle: { fontSize: 13, fontWeight: '800', color: colors.ink, marginTop: 16, marginBottom: 8 },
  cmpHead: { flexDirection: 'row', marginBottom: 4 },
  cmpHeadText: { flex: 1, fontSize: 10, color: colors.ink3, fontWeight: '700' },
  cmpRow: {
    flexDirection: 'row',
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    padding: 10,
    marginBottom: 6,
    alignItems: 'flex-start',
  },
  cmpRowChanged: { backgroundColor: colors.brandTint },
  cmpCell: { flex: 1, flexDirection: 'row', gap: 7, alignItems: 'flex-start' },
  cmpDivider: { width: 1, backgroundColor: colors.line, marginHorizontal: 8, alignSelf: 'stretch' },
  cmpDot: { width: 7, height: 7, borderRadius: 4, marginTop: 5 },
  cmpText: { fontSize: 11, color: colors.ink2, flex: 1, lineHeight: 16 },
  cmpEmpty: { fontSize: 11, color: colors.ink3 },
  cmpFoot: {
    flexDirection: 'row',
    gap: 16,
    marginTop: 10,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: colors.line,
  },
  cmpFootText: { flex: 1, fontSize: 11, color: colors.ink3, lineHeight: 16 },
});
