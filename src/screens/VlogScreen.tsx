import React, { useEffect, useRef, useState } from 'react';
import { Image, Modal, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useVideoPlayer, VideoView } from 'expo-video';
import { Card, SectionTitle, Skeleton } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { ConfirmSheet } from '../components/ConfirmSheet';
import { Field, PrimaryButton, GhostButton, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { Icon, IconName, PlayGlyph } from '../components/Icon';
import { EmptyHint } from '../components/Deco';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { generateVlog, prepareVlogVideo } from '../services/vlogAnalyzer';
import { colors, radius, shadow } from '../theme';
import { Vlog, VlogClip } from '../mock/types';

function fmtDur(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

export function VlogScreen() {
  const { currentPetId, dataVersion, refresh } = usePet();
  const toast = useToast();

  const featured = useAsync(() => api.getFeaturedVlog(), [dataVersion]);
  const history = useAsync(() => api.getVlogHistory(), [dataVersion]);

  const [actionOn, setActionOn] = useState<Vlog | null>(null);
  const [renaming, setRenaming] = useState<Vlog | null>(null);
  const [confirmDel, setConfirmDel] = useState<Vlog | null>(null);
  const [busy, setBusy] = useState(false);
  const [calendarOpen, setCalendarOpen] = useState(false);

  // AI 精彩集锦生成
  const [generating, setGenerating] = useState(false);
  const [generatedVlog, setGeneratedVlog] = useState<Vlog | null>(null);
  const [generatedVideoUrl, setGeneratedVideoUrl] = useState<string | null>(null);
  const [playing, setPlaying] = useState<Vlog | null>(null);
  const playbackRequest = useRef(0);
  const playbackDispose = useRef<(() => void) | null>(null);

  // 集锦播放器（生成前为空，生成后加载剪辑好的视频）
  const player = useVideoPlayer(null, (p) => {
    p.loop = false;
    p.muted = false;
  });

  // Web 的 VideoView 在弹窗打开后才挂载；等它接入 player 再开始播放。
  useEffect(() => {
    if (!playing) return;
    const frame = requestAnimationFrame(() => player.play());
    return () => cancelAnimationFrame(frame);
  }, [playing, player]);

  // hero 封面：有集锦视频时铺真视频（静音循环预览），替代原来的样式占位封面
  const heroData = generatedVlog ?? featured.data ?? null;
  const heroVideoUrl = generatedVideoUrl ?? heroData?.videoUrl ?? null;
  const heroPlayer = useVideoPlayer(null, (p) => {
    p.loop = true;
    p.muted = true;
  });
  useEffect(() => {
    if (!heroVideoUrl) return;
    let active = true;
    let dispose: (() => void) | null = null;
    prepareVlogVideo(heroVideoUrl).then((video) => {
      if (!active) {
        video.dispose();
        return;
      }
      dispose = video.dispose;
      heroPlayer.replace(video.source);
      heroPlayer.play();
    }).catch(() => {
      // 封面预览失败时保留卡片；点击播放会显示具体错误。
    });
    return () => {
      active = false;
      heroPlayer.pause();
      heroPlayer.replace(null);
      dispose?.();
    };
  }, [heroVideoUrl, heroPlayer]);

  async function openVideo(vlog: Vlog, url?: string) {
    if (!url) {
      toast('这条集锦没有可播放的视频');
      return;
    }
    const request = ++playbackRequest.current;
    try {
      const video = await prepareVlogVideo(url);
      if (request !== playbackRequest.current) {
        video.dispose();
        return;
      }
      player.pause();
      player.replace(video.source);
      playbackDispose.current?.();
      playbackDispose.current = video.dispose;
      setPlaying(vlog);
    } catch (error) {
      toast(error instanceof Error ? error.message : '视频加载失败，请稍后重试');
    }
  }

  function closeVideo() {
    playbackRequest.current += 1;
    setPlaying(null);
    player.pause();
    player.replace(null);
    playbackDispose.current?.();
    playbackDispose.current = null;
  }

  useEffect(() => () => {
    playbackRequest.current += 1;
    playbackDispose.current?.();
  }, []);

  /**
   * 生成每日精彩集锦（调后端，读行为分析快照 + ffmpeg 剪辑）
   * 不限生成次数；未分析时后端 409 → 提示先做 AI 分析
   */
  async function onGenerate() {
    if (generating || !currentPetId) return;
    setGenerating(true);
    try {
      const result = await generateVlog(currentPetId);

      const vlog: Vlog = {
        id: 'generated',
        title: `今日精彩集锦 · ${result.clips.length} 个片段`,
        date: `${new Date().getMonth() + 1}月${new Date().getDate()}日`,
        durationSec: Math.round(result.totalSec),
        desc: result.desc,
        pushed: false,
        cover: '🎬',
        featured: true,
        clips: result.clips,
      };
      setGeneratedVlog(vlog);
      setGeneratedVideoUrl(result.videoUrl);

      // 加载剪辑好的集锦视频并播放
      void openVideo(vlog, result.videoUrl);

      toast(`🎬 已生成 ${result.clips.length} 个精彩片段`, 'sparkles');
      refresh();
    } catch (e: any) {
      const msg = e?.message ?? '未知错误';
      // 后端 409：还没有行为分析快照
      toast(msg.includes('分析') ? msg : `生成失败: ${msg}`);
    } finally {
      setGenerating(false);
    }
  }

  const list = history.data ?? [];

  async function onTogglePush(v: Vlog) {
    await api.toggleVlogPushed(v.id, !v.pushed);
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
      <TitleHeader
        title="每日 Vlog"
        sub="9月8日 · 星期一"
        mark="squiggle"
        note={'和你在一起，\n就是好日子。'}
      />
      <ScreenBody>
        <SectionTitle title="今日精选" doodle />
        {(() => {
          const hasGenerated = !!generatedVlog;
          if (featured.loading && !heroData) {
            return <Skeleton height={200} style={{ borderRadius: radius.lg, marginBottom: 14 }} />;
          }
          if (!heroData) return null;
          return (
            <TouchableOpacity
              activeOpacity={0.9}
              onPress={() => {
                if (!heroVideoUrl) {
                  toast('请先生成精彩集锦', 'sparkles');
                  return;
                }
                void openVideo(heroData, heroVideoUrl);
              }}
            >
              <View style={styles.hero}>
                {/* 封面：有集锦视频铺真视频（静音循环），没有则用样式占位 */}
                {heroVideoUrl ? (
                  <VideoView
                    style={styles.videoFill}
                    player={heroPlayer}
                    contentFit="cover"
                    nativeControls={false}
                  />
                ) : null}
                <View style={styles.autoBadge}>
                  <Icon name="sparkles" size={12} color="#FFFFFF" strokeWidth={2} />
                  <Text style={styles.autoBadgeText}>{hasGenerated ? 'AI 生成集锦' : '今日自动整理'}</Text>
                </View>
                {heroData.durationSec > 0 && (
                  <View style={styles.dur}>
                    <Text style={styles.durText}>{fmtDur(heroData.durationSec)}</Text>
                  </View>
                )}
                <View style={styles.play}>
                  <PlayGlyph size={22} color={colors.brandDeep} />
                </View>
                <Text style={styles.heroTitle}>{heroData.title}</Text>
                {heroData.desc ? <Text style={styles.heroDesc}>{heroData.desc}</Text> : null}
              </View>
            </TouchableOpacity>
          );
        })()}

        {/* AI 生成精彩集锦 */}
        <TouchableOpacity
          activeOpacity={0.8}
          onPress={onGenerate}
          disabled={generating}
          style={[styles.genBtn, generating && { opacity: 0.6 }]}
        >
          <Text style={styles.genBtnText}>
            {generating ? '🎬 生成中…' : '🎬 生成精彩集锦'}
          </Text>
          <Text style={styles.genBtnSub}>
            {generating ? 'AI 分析中，请稍候…' : 'AI 筛选精彩片段 · 5-10s/段 × 最多5段'}
          </Text>
        </TouchableOpacity>

        {/* 推送状态：真实反映已推送条数（不再写死文案） */}
        {(() => {
          const pushedCount = list.filter((v) => v.pushed).length;
          if (pushedCount === 0) return null;
          return (
            <View style={styles.pushNote}>
              <Icon name="check" size={14} color={colors.brandDeep} strokeWidth={2.4} />
              <Text style={styles.pushNoteText}>
                已通过 App 消息推送 · {pushedCount} 条
              </Text>
            </View>
          );
        })()}

        <SectionTitle title="往期日记" more="日历视图" onMore={() => setCalendarOpen(true)} doodle />
        <Card style={{ gap: 14 }}>
          {history.loading && !history.data ? (
            <Skeleton height={56} />
          ) : list.length === 0 ? (
            <EmptyHint text="还没有往期日记" />
          ) : (
            list.map((v) => (
              <VlogRow
                key={v.id}
                vlog={v}
                onPlay={() => void openVideo(v, v.videoUrl)}
                onMore={() => setActionOn(v)}
              />
            ))
          )}
        </Card>
      </ScreenBody>

      {/* 播放器（集锦视频 + 原生控制条，触控直达视频） */}
      <Modal visible={!!playing} animationType="fade" transparent onRequestClose={closeVideo}>
        <View style={styles.playerBackdrop}>
          {/* 点击背景关闭（在播放器下层） */}
          <TouchableOpacity
            style={styles.backdropClose}
            activeOpacity={1}
            onPress={closeVideo}
          />
          {/* 播放器（在上层，触控直达视频控件） */}
          <View style={[styles.player, { zIndex: 1 }]}>
            <View style={styles.playerStage}>
              <VideoView
                style={styles.videoFill}
                player={player}
                contentFit="contain"
                nativeControls
              />
            </View>
            <Text style={styles.playerTitle}>{playing?.title ?? '精彩集锦'}</Text>
            <Text style={styles.playerMeta}>
              {playing ? `${playing.date} · ${fmtDur(playing.durationSec)}` : ''}
            </Text>
            <TouchableOpacity
              style={styles.closeBtn}
              activeOpacity={0.7}
              onPress={closeVideo}
            >
              <Text style={styles.closeBtnText}>关闭</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* 行操作 */}
      <Sheet visible={!!actionOn} onClose={() => setActionOn(null)} title={actionOn?.title ?? ''} scroll={false}>
        <View style={{ gap: 10 }}>
          <ActionRow
            icon="play"
            label="播放"
            onPress={() => {
              const v = actionOn;
              setActionOn(null);
              if (v) void openVideo(v, v.videoUrl);
            }}
          />
          <ActionRow icon="edit" label="重命名" onPress={() => setRenaming(actionOn)} />
          <ActionRow
            icon={actionOn?.pushed ? 'logOut' : 'upload'}
            label={actionOn?.pushed ? '取消推送' : '推送到 App 消息'}
            onPress={() => actionOn && onTogglePush(actionOn)}
          />
          <ActionRow icon="trash" label="删除" danger onPress={() => setConfirmDel(actionOn)} />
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
          <Icon name={vlog.cover} size={22} color={colors.ink2} strokeWidth={1.8} />
        </View>
        <View style={{ flex: 1 }}>
          <Text style={styles.itemTitle}>{vlog.title}</Text>
          <Text style={styles.itemMeta}>
            {vlog.date} · {fmtDur(vlog.durationSec)} · {vlog.pushed ? '已推送' : '未推送'}
          </Text>
        </View>
      </TouchableOpacity>
      <TouchableOpacity style={styles.moreBtn} activeOpacity={0.6} onPress={onMore} hitSlop={8}>
        <Icon name="more" size={18} color={colors.ink3} strokeWidth={2} />
      </TouchableOpacity>
    </View>
  );
}

function ActionRow({
  icon,
  label,
  onPress,
  danger,
}: {
  icon: IconName;
  label: string;
  onPress: () => void;
  danger?: boolean;
}) {
  return (
    <TouchableOpacity style={styles.actionRow} activeOpacity={0.7} onPress={onPress}>
      <Icon
        name={icon}
        size={18}
        color={danger ? colors.danger : colors.ink2}
        strokeWidth={1.9}
      />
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
      <Text style={styles.calHint}>共 {marked.size} 天有 Vlog 记录</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  hero: {
    height: 200,
    borderRadius: radius.lg,
    overflow: 'hidden',
    backgroundColor: colors.brandDeep,
    justifyContent: 'flex-end',
    padding: 16,
    marginBottom: 12,
    ...shadow,
  },
  autoBadge: {
    position: 'absolute',
    top: 12,
    left: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: 'rgba(45,40,34,.42)',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radius.pill,
  },
  autoBadgeText: { color: '#FFFFFF', fontSize: 11, fontWeight: '600' },
  dur: {
    position: 'absolute',
    top: 12,
    right: 12,
    backgroundColor: 'rgba(45,40,34,.42)',
    paddingHorizontal: 9,
    paddingVertical: 4,
    borderRadius: radius.pill,
  },
  durText: { color: '#FFFFFF', fontSize: 11 },
  play: {
    position: 'absolute',
    top: '50%',
    left: '50%',
    width: 56,
    height: 56,
    marginLeft: -28,
    marginTop: -28,
    borderRadius: 28,
    backgroundColor: 'rgba(255,255,255,.92)',
    alignItems: 'center',
    justifyContent: 'center',
    ...shadow,
  },
  heroTitle: { color: '#FFFFFF', fontSize: 16, fontWeight: '700' },
  heroDesc: { color: '#FFFFFF', fontSize: 12, marginTop: 4, opacity: 0.92 },

  pushNote: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 7,
    backgroundColor: colors.brandTint,
    borderRadius: radius.md,
    paddingVertical: 10,
    paddingHorizontal: 12,
    marginBottom: 12,
  },
  pushNoteText: { fontSize: 12, color: colors.brandDeep, fontWeight: '600', flex: 1 },

  genBtn: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    paddingVertical: 14,
    paddingHorizontal: 16,
    marginBottom: 14,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: colors.brand,
  },
  genBtnText: { fontSize: 15, fontWeight: '700', color: colors.brandDeep },
  genBtnSub: { fontSize: 11, color: colors.ink3, marginTop: 3 },

  genStatus: { fontSize: 14, color: colors.ink, fontWeight: '600', textAlign: 'center' },
  genStatusSub: { fontSize: 11, color: colors.ink3, textAlign: 'center', marginTop: 6 },

  item: { flexDirection: 'row', gap: 8, alignItems: 'center' },
  itemMain: { flex: 1, flexDirection: 'row', gap: 12, alignItems: 'center' },
  thumb: {
    width: 78,
    height: 56,
    borderRadius: 12,
    backgroundColor: colors.neutralSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  itemTitle: { fontSize: 13, fontWeight: '700', color: colors.ink },
  itemMeta: { fontSize: 11, color: colors.ink3, marginTop: 3 },
  moreBtn: { width: 32, height: 32, alignItems: 'center', justifyContent: 'center' },

  playerBackdrop: {
    flex: 1,
    backgroundColor: 'rgba(45,40,34,.55)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 20,
  },
  backdropClose: {
    position: 'absolute',
    top: 0, left: 0, right: 0, bottom: 0,
  },
  player: {
    width: '100%',
    maxWidth: 420,
    backgroundColor: colors.card,
    borderRadius: radius.lg,
    padding: 16,
  },
  playerStage: {
    height: 240,
    borderRadius: radius.md,
    backgroundColor: '#2D2822',
    overflow: 'hidden',
    marginBottom: 12,
  },
  videoFill: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    width: '100%',
    height: '100%',
  },
  playerTitle: { fontSize: 16, fontWeight: '800', color: colors.ink },
  playerMeta: { fontSize: 12, color: colors.ink3, marginTop: 3 },
  closeBtn: {
    marginTop: 14,
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingVertical: 12,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: colors.line,
  },
  closeBtnText: { fontSize: 15, fontWeight: '600', color: colors.ink2 },

  actionRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: colors.neutralSoft,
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
    backgroundColor: colors.neutralSoft,
  },
  calCellOn: { backgroundColor: colors.brandSoft },
  calDay: { fontSize: 12, color: colors.ink2 },
  calDayOn: { color: colors.brandDeep, fontWeight: '700' },
  calDot: { width: 4, height: 4, borderRadius: 2, backgroundColor: colors.brand, marginTop: 2 },
  calHint: { fontSize: 12, color: colors.ink3, marginTop: 14, textAlign: 'center' },
});
