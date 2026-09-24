import React, { useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Card, SectionTitle, Skeleton } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { ConfirmSheet } from '../components/ConfirmSheet';
import { Field, PrimaryButton, GhostButton, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { Vlog } from '../mock/types';

function fmtDur(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

export function VlogScreen() {
  const { dataVersion, refresh } = usePet();
  const toast = useToast();

  const featured = useAsync(() => api.getFeaturedVlog(), [dataVersion]);
  const history = useAsync(() => api.getVlogHistory(), [dataVersion]);

  const [playing, setPlaying] = useState<Vlog | null>(null);
  const [actionOn, setActionOn] = useState<Vlog | null>(null);
  const [renaming, setRenaming] = useState<Vlog | null>(null);
  const [confirmDel, setConfirmDel] = useState<Vlog | null>(null);
  const [busy, setBusy] = useState(false);
  const [calendarOpen, setCalendarOpen] = useState(false);

  const list = history.data ?? [];

  async function onTogglePush(v: Vlog) {
    await api.toggleVlogPushed(v.id);
    setActionOn(null);
    refresh();
    toast(v.pushed ? '已取消推送' : '已推送到 App 消息', 'share');
  }

  async function onDelete() {
    if (!confirmDel) return;
    setBusy(true);
    await api.deleteVlog(confirmDel.id);
    setBusy(false);
    setConfirmDel(null);
    setActionOn(null);
    refresh();
    toast('已删除', 'trash');
  }

  async function onRename(title: string) {
    if (!renaming) return;
    await api.renameVlog(renaming.id, title);
    setRenaming(null);
    setActionOn(null);
    refresh();
    toast('已重命名', 'check');
  }

  return (
    <>
      <TitleHeader title="每日 Vlog" sub="9月8日 · 星期一" action="📅" onAction={() => setCalendarOpen(true)} />
      <ScreenBody>
        <SectionTitle title="今日精选" priority="P0" code="6.2" />
        {featured.loading || !featured.data ? (
          <Skeleton height={200} style={{ borderRadius: radius.lg, marginBottom: 14 }} />
        ) : (
          <TouchableOpacity activeOpacity={0.9} onPress={() => setPlaying(featured.data)}>
            <View style={styles.hero}>
              <View style={styles.dur}>
                <Text style={styles.durText}>{fmtDur(featured.data.durationSec)}</Text>
              </View>
              <View style={styles.play}>
                <Text style={styles.playIcon}>▶</Text>
              </View>
              <Text style={styles.heroTitle}>{featured.data.title}</Text>
              {featured.data.desc ? <Text style={styles.heroDesc}>{featured.data.desc}</Text> : null}
            </View>
          </TouchableOpacity>
        )}

        <View style={styles.pushNote}>
          <Text style={styles.pushNoteText}>✅ 已通过 App 消息推送 · 今日 09:30（1/2 条）</Text>
        </View>

        <SectionTitle title="往期日记" more="日历视图" onMore={() => setCalendarOpen(true)} />
        <Card style={{ gap: 14 }}>
          {history.loading && !history.data ? (
            <Skeleton height={56} />
          ) : list.length === 0 ? (
            <Text style={styles.empty}>还没有往期日记</Text>
          ) : (
            list.map((v) => (
              <VlogRow
                key={v.id}
                vlog={v}
                onPlay={() => setPlaying(v)}
                onMore={() => setActionOn(v)}
              />
            ))
          )}
        </Card>
      </ScreenBody>

      {/* 播放器 */}
      <Modal visible={!!playing} animationType="fade" transparent onRequestClose={() => setPlaying(null)}>
        <Pressable style={styles.playerBackdrop} onPress={() => setPlaying(null)}>
          <Pressable style={styles.player} onPress={() => {}}>
            <View style={styles.playerStage}>
              <Text style={styles.playerCover}>{playing?.cover ?? '🎬'}</Text>
              <View style={styles.playerPlay}>
                <Text style={styles.playerPlayIcon}>▶</Text>
              </View>
            </View>
            <Text style={styles.playerTitle}>{playing?.title}</Text>
            <Text style={styles.playerMeta}>
              {playing?.date} · {playing ? fmtDur(playing.durationSec) : ''}
            </Text>
            <PrimaryButton label="关闭" onPress={() => setPlaying(null)} style={{ marginTop: 12 }} />
          </Pressable>
        </Pressable>
      </Modal>

      {/* 行操作 */}
      <Sheet visible={!!actionOn} onClose={() => setActionOn(null)} title={actionOn?.title ?? ''} scroll={false}>
        <View style={{ gap: 10 }}>
          <ActionRow label="▶  播放" onPress={() => { const v = actionOn; setActionOn(null); setPlaying(v); }} />
          <ActionRow label="✏️  重命名" onPress={() => setRenaming(actionOn)} />
          <ActionRow
            label={actionOn?.pushed ? '↩️  取消推送' : '📤  推送到 App 消息'}
            onPress={() => actionOn && onTogglePush(actionOn)}
          />
          <ActionRow label="🗑️  删除" danger onPress={() => setConfirmDel(actionOn)} />
        </View>
      </Sheet>

      {/* 重命名 */}
      <RenameSheet
        vlog={renaming}
        onClose={() => setRenaming(null)}
        onSubmit={onRename}
      />

      {/* 删除确认 */}
      <ConfirmSheet
        visible={!!confirmDel}
        onClose={() => setConfirmDel(null)}
        onConfirm={onDelete}
        loading={busy}
        title="删除 Vlog"
        message={confirmDel ? `确定删除「${confirmDel.title}」吗？` : undefined}
      />

      {/* 日历视图 */}
      <Sheet visible={calendarOpen} onClose={() => setCalendarOpen(false)} title="日历视图" tall>
        <CalendarView vlogs={[...(featured.data ? [featured.data] : []), ...list]} />
      </Sheet>
    </>
  );
}

function VlogRow({ vlog, onPlay, onMore }: { vlog: Vlog; onPlay: () => void; onMore: () => void }) {
  return (
    <View style={styles.item}>
      <TouchableOpacity style={styles.itemMain} activeOpacity={0.7} onPress={onPlay}>
        <View style={styles.thumb}>
          <Text style={styles.thumbIcon}>{vlog.cover}</Text>
        </View>
        <View style={{ flex: 1 }}>
          <Text style={styles.itemTitle}>{vlog.title}</Text>
          <Text style={styles.itemMeta}>
            {vlog.date} · {fmtDur(vlog.durationSec)} · {vlog.pushed ? '已推送' : '未推送'}
          </Text>
        </View>
      </TouchableOpacity>
      <TouchableOpacity style={styles.moreBtn} activeOpacity={0.6} onPress={onMore} hitSlop={8}>
        <Text style={styles.moreDots}>⋯</Text>
      </TouchableOpacity>
    </View>
  );
}

function ActionRow({ label, onPress, danger }: { label: string; onPress: () => void; danger?: boolean }) {
  return (
    <TouchableOpacity style={styles.actionRow} activeOpacity={0.7} onPress={onPress}>
      <Text style={[styles.actionText, danger && { color: colors.danger }]}>{label}</Text>
    </TouchableOpacity>
  );
}

function RenameSheet({
  vlog,
  onClose,
  onSubmit,
}: {
  vlog: Vlog | null;
  onClose: () => void;
  onSubmit: (title: string) => void;
}) {
  const [title, setTitle] = useState('');
  const [seededId, setSeededId] = useState<string | null>(null);

  const visible = vlog !== null;
  if (visible && seededId !== vlog!.id) {
    setTitle(vlog!.title);
    setSeededId(vlog!.id);
  }
  if (!visible && seededId !== null) setSeededId(null);

  const valid = title.trim().length > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="重命名">
      <Field label="标题" value={title} onChangeText={setTitle} autoFocus />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton label="保存" disabled={!valid} onPress={() => onSubmit(title.trim())} />
      </SheetActions>
    </Sheet>
  );
}

/** 信息性月历：标注有 Vlog 的日子（解析 "M月D日" 里的日）。 */
function CalendarView({ vlogs }: { vlogs: Vlog[] }) {
  const marked = new Set<number>();
  vlogs.forEach((v) => {
    const m = v.date.match(/(\d+)月(\d+)日/);
    if (m) marked.add(parseInt(m[2], 10));
  });
  const days = Array.from({ length: 30 }, (_, i) => i + 1);

  return (
    <View>
      <Text style={styles.calTitle}>9 月</Text>
      <View style={styles.calGrid}>
        {days.map((d) => {
          const on = marked.has(d);
          return (
            <View key={d} style={[styles.calCell, on && styles.calCellOn]}>
              <Text style={[styles.calDay, on && styles.calDayOn]}>{d}</Text>
              {on ? <View style={styles.calDot} /> : null}
            </View>
          );
        })}
      </View>
      <Text style={styles.calHint}>共 {marked.size} 天有 Vlog 记录 🎬</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  hero: {
    height: 200,
    borderRadius: radius.lg,
    overflow: 'hidden',
    backgroundColor: colors.brand,
    justifyContent: 'flex-end',
    padding: 16,
    marginBottom: 14,
    ...shadow,
  },
  dur: {
    position: 'absolute',
    top: 12,
    right: 12,
    backgroundColor: 'rgba(0,0,0,.3)',
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: radius.pill,
  },
  durText: { color: '#fff', fontSize: 11 },
  play: {
    position: 'absolute',
    top: '50%',
    left: '50%',
    width: 56,
    height: 56,
    marginLeft: -28,
    marginTop: -28,
    borderRadius: 28,
    backgroundColor: 'rgba(255,255,255,.9)',
    alignItems: 'center',
    justifyContent: 'center',
    ...shadow,
  },
  playIcon: { fontSize: 22, color: colors.brandDeep, marginLeft: 3 },
  heroTitle: { color: '#fff', fontSize: 16, fontWeight: '700' },
  heroDesc: { color: '#fff', fontSize: 12, marginTop: 4, opacity: 0.92 },

  pushNote: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.accentSoft,
    borderRadius: radius.md,
    paddingVertical: 10,
    paddingHorizontal: 12,
    marginBottom: 14,
  },
  pushNoteText: { fontSize: 12, color: '#1B7D70', fontWeight: '600' },

  item: { flexDirection: 'row', gap: 8, alignItems: 'center' },
  itemMain: { flex: 1, flexDirection: 'row', gap: 12, alignItems: 'center' },
  thumb: {
    width: 78,
    height: 56,
    borderRadius: 12,
    backgroundColor: '#EEF0F4',
    alignItems: 'center',
    justifyContent: 'center',
  },
  thumbIcon: { fontSize: 22 },
  itemTitle: { fontSize: 13, fontWeight: '700', color: colors.ink },
  itemMeta: { fontSize: 11, color: colors.ink3, marginTop: 3 },
  moreBtn: { width: 32, height: 32, alignItems: 'center', justifyContent: 'center' },
  moreDots: { fontSize: 20, color: colors.ink3, fontWeight: '700' },
  empty: { fontSize: 13, color: colors.ink3, textAlign: 'center', paddingVertical: 8 },

  playerBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(16,19,26,.6)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
  },
  player: {
    width: '100%',
    maxWidth: 420,
    backgroundColor: colors.card,
    borderRadius: radius.lg,
    padding: 16,
  },
  playerStage: {
    height: 200,
    borderRadius: radius.md,
    backgroundColor: '#2A3040',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  playerCover: { fontSize: 64, opacity: 0.85 },
  playerPlay: {
    position: 'absolute',
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: 'rgba(255,255,255,.9)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  playerPlayIcon: { fontSize: 22, color: colors.brandDeep, marginLeft: 3 },
  playerTitle: { fontSize: 16, fontWeight: '800', color: colors.ink },
  playerMeta: { fontSize: 12, color: colors.ink3, marginTop: 3 },

  actionRow: {
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingVertical: 14,
    paddingHorizontal: 16,
  },
  actionText: { fontSize: 15, fontWeight: '600', color: colors.ink },

  calTitle: { fontSize: 15, fontWeight: '800', color: colors.ink, marginBottom: 10 },
  calGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  calCell: {
    width: '12.5%',
    aspectRatio: 1,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 8,
    backgroundColor: colors.bg,
  },
  calCellOn: { backgroundColor: colors.brandSoft },
  calDay: { fontSize: 12, color: colors.ink2 },
  calDayOn: { color: colors.brandDeep, fontWeight: '700' },
  calDot: { width: 4, height: 4, borderRadius: 2, backgroundColor: colors.brand, marginTop: 2 },
  calHint: { fontSize: 12, color: colors.ink3, marginTop: 14, textAlign: 'center' },
});
