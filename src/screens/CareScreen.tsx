import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Modal,
  Pressable,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { Card, SectionTitle, Skeleton } from '../components/ui';
import { ScreenBody } from '../components/Screen';
import { PetSwitchHeader } from '../components/PetSwitchHeader';
import { EmptyPetGuide } from '../components/EmptyPetGuide';
import { AiConsultCard } from '../components/AiConsultCard';
import { AiVisionCard } from '../components/AiVisionCard';
import { AiAlertExplainSheet } from '../components/AiAlertExplainSheet';
import { AcSettingSheet } from '../components/AcSettingSheet';
import { Sheet } from '../components/Sheet';
import { Field, PrimaryButton, Segmented, SheetActions, GhostButton } from '../components/Form';
import { useToast } from '../components/Toast';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { Alert, BehaviorType, TimelineEvent } from '../mock/types';

function timeAgo(iso: string): string {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return '刚刚';
  if (mins < 60) return `${mins} 分钟前`;
  return `${Math.round(mins / 60)} 小时前`;
}

/** 当前 HH:mm。 */
function nowHM(): string {
  const d = new Date();
  const p = (n: number) => n.toString().padStart(2, '0');
  return `${p(d.getHours())}:${p(d.getMinutes())}`;
}

const BEHAVIOR_EMOJI: Record<BehaviorType, string> = {
  rest: '😴',
  play: '🧶',
  eat: '🍽️',
  drink: '💧',
  toilet: '🚽',
  active: '🐾',
};

const BEHAVIOR_OPTS: { value: BehaviorType; label: string }[] = [
  { value: 'rest', label: '休息' },
  { value: 'play', label: '玩耍' },
  { value: 'eat', label: '进食' },
  { value: 'drink', label: '饮水' },
  { value: 'toilet', label: '如厕' },
  { value: 'active', label: '活动' },
];

export function CareScreen() {
  const { currentPetId, dataVersion, refresh, pets, petsLoaded } = usePet();
  const toast = useToast();

  const status = useAsync(() => api.getStatus(currentPetId!), [currentPetId], !!currentPetId);
  const alerts = useAsync(() => api.getAlerts(currentPetId!), [currentPetId, dataVersion], !!currentPetId);
  const timeline = useAsync(() => api.getTimeline(currentPetId!), [currentPetId, dataVersion], !!currentPetId);
  const env = useAsync(() => api.getEnvironment(), [dataVersion]);
  const soothe = useAsync(() => api.getSootheOptions(currentPetId!), [currentPetId, dataVersion], !!currentPetId);

  // 摄像头设备（账号绑定的 camera 类型设备，providerDeviceId 存播放地址）
  const devices = useAsync(() => api.getDevices(), [dataVersion]);
  const cameraDevice = (devices.data ?? []).find((d) => d.deviceType === 'camera');
  const frameUrl = cameraDevice?.providerDeviceId;

  // 实时帧轮询：go2rtc 持续出 MJPEG，前端定时刷新取最新帧。
  const [frameNonce, setFrameNonce] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setFrameNonce((n) => n + 1), 1500);
    return () => clearInterval(t);
  }, []);

  const [busyId, setBusyId] = useState<string | null>(null);
  const [acLocal, setAcLocal] = useState<boolean | null>(null);
  const [purifierLocal, setPurifierLocal] = useState<boolean | null>(null);
  const [climateBusy, setClimateBusy] = useState(false);

  // 摄像头交互态（纯前端）
  const [talking, setTalking] = useState(false);
  const [flash, setFlash] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);

  // 弹窗
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [noteOpen, setNoteOpen] = useState(false);
  const [explainAlert, setExplainAlert] = useState<Alert | null>(null);
  const [acSettingOpen, setAcSettingOpen] = useState(false);

  const acValue = acLocal ?? env.data?.acOn ?? false;
  const purifierValue = purifierLocal ?? env.data?.purifierOn ?? false;

  async function onSoothe(id: string) {
    if (!currentPetId) return;
    setBusyId(id);
    await api.triggerSoothe(currentPetId, id);
    setBusyId(null);
    refresh();
    toast('已开始安抚', 'sparkles');
  }

  async function onToggleAc() {
    const next = !acValue;
    setAcLocal(next); // 乐观切换
    try {
      await api.toggleAc(next);
      refresh();
      toast(next ? '已开启空调联动' : '已关闭空调联动');
    } catch {
      setAcLocal(!next); // 米家云控制失败 → 回滚
      toast('空调控制失败，请检查米家云配置');
    }
  }

  async function onTogglePurifier() {
    const next = !purifierValue;
    setPurifierLocal(next); // 乐观切换
    try {
      await api.togglePurifier(next);
      refresh();
      toast(next ? '已开启净化器' : '已关闭净化器');
    } catch {
      setPurifierLocal(!next); // 米家云控制失败 → 回滚
      toast('净化器控制失败，请检查米家云配置');
    }
  }

  /** AI 体感巡检：室温 → AI 判断 → 真实开关空调（米家 App 可同步验证）。 */
  async function onClimateAuto() {
    if (climateBusy) return;
    setClimateBusy(true);
    try {
      const res = await api.climateAuto();
      const mode = res.control === 'xiaomi-cloud' ? '米家云真实控制' : '本地 mock';
      toast(`${res.detail} → 空调${res.acOn ? '开启' : '关闭'} · ${mode}`, 'sparkles');
      refresh();
    } catch {
      toast('AI 巡检失败，请检查后端配置');
    } finally {
      setClimateBusy(false);
    }
  }

  function onTalk() {
    setTalking((t) => {
      const next = !t;
      toast(next ? '对讲已开启' : '对讲已结束', 'mic');
      return next;
    });
  }

  async function onSnapshot() {
    setFlash(true);
    setTimeout(() => setFlash(false), 220);
    if (!frameUrl) {
      toast('未绑定摄像头，先到「我的 → 摄像头管理」添加设备');
      return;
    }
    // 抓拍当前帧：Web 端下载 jpg（绑定的是 go2rtc 帧地址）
    if (typeof document !== 'undefined') {
      try {
        const res = await fetch(`${frameUrl}${frameUrl.includes('?') ? '&' : '?'}_t=${Date.now()}`);
        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = `PetLog-抓拍-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.jpg`;
        a.click();
        URL.revokeObjectURL(a.href);
        toast('已抓拍并保存到本地', 'camera');
      } catch {
        toast('抓拍失败，请检查摄像头流地址');
      }
      return;
    }
    toast('已抓拍，已保存到本地相册', 'camera');
  }

  async function onDismiss(id: string) {
    if (!currentPetId) return;
    await api.dismissAlert(currentPetId, id);
    refresh();
    toast('告警已处理');
  }

  if (!currentPetId) {
    return (
      <>
        <PetSwitchHeader />
        {petsLoaded && pets.length === 0 ? (
          <EmptyPetGuide onAdded={refresh} />
        ) : (
          <View style={styles.loadingFull}>
            <ActivityIndicator color={colors.brand} />
          </View>
        )}
      </>
    );
  }

  const alertList = alerts.data ?? [];

  return (
    <>
      <PetSwitchHeader />
      <ScreenBody>
        {/* 实时画面 */}
        <View style={styles.live}>
          <View style={styles.camLabel}>
            <Text style={styles.camLabelText}>📷 {cameraDevice?.displayName ?? '客厅摄像头'}</Text>
          </View>
          <View style={styles.liveBadge}>
            <View style={styles.liveDot} />
            <Text style={styles.liveBadgeText}>LIVE</Text>
          </View>
          {frameUrl ? (
            <Image
              source={{ uri: `${frameUrl}${frameUrl.includes('?') ? '&' : '?'}_t=${frameNonce}` }}
              style={styles.liveImg}
              resizeMode="cover"
            />
          ) : (
            <View style={styles.liveCenter}>
              <Text style={styles.liveEm}>{talking ? '🎙️' : '🎥'}</Text>
              <Text style={styles.liveHint}>
                {talking ? '对讲中…' : '暂无摄像头，请在「我的」绑定'}
              </Text>
            </View>
          )}
          {flash ? <View style={styles.flash} /> : null}
          <View style={styles.liveCtrl}>
            <CamBtn label="🔊 对讲" active={talking} onPress={onTalk} />
            <CamBtn label="📸 抓拍" onPress={onSnapshot} />
            <CamBtn label="⛶ 全屏" onPress={() => setFullscreen(true)} />
          </View>
        </View>

        {/* 当前状态 */}
        <Card>
          <View style={styles.statusStrip}>
            {status.loading || !status.data ? (
              <>
                <Skeleton height={36} style={{ width: 40 }} />
                <View style={{ flex: 1, gap: 6 }}>
                  <Skeleton height={16} style={{ width: '55%' }} />
                  <Skeleton height={12} style={{ width: '75%' }} />
                </View>
              </>
            ) : (
              <>
                <Text style={styles.statusBig}>{status.data.emoji}</Text>
                <View style={{ flex: 1 }}>
                  <Text style={styles.statusLabel}>当前状态：{status.data.label}</Text>
                  <Text style={styles.statusSub}>
                    {status.data.source} · 更新于 {timeAgo(status.data.updatedAt)}
                  </Text>
                </View>
              </>
            )}
          </View>
        </Card>

        {/* 异常告警 */}
        <SectionTitle
          title="异常告警"
          priority="P0"
          more={alertList.length ? '全部' : undefined}
          onMore={() => setAlertsOpen(true)}
        />
        <Card style={styles.alertCard}>
          {alerts.loading && !alerts.data ? (
            <Skeleton height={54} />
          ) : alertList.length === 0 ? (
            <Text style={styles.emptyText}>暂无告警，一切安好 🐾</Text>
          ) : (
            alertList.map((a) => (
              <AlertItem
                key={a.id}
                alert={a}
                onDismiss={() => onDismiss(a.id)}
                onExplain={() => setExplainAlert(a)}
              />
            ))
          )}
        </Card>

        {/* AI 问诊 + 视觉识别 */}
        <AiConsultCard petId={currentPetId} />
        <AiVisionCard
          petId={currentPetId}
          onRecordPoop={(score) => {
            if (!currentPetId) return;
            void api
              .addHealthRecord(currentPetId, {
                moduleId: 'poop',
                kind: 'poop',
                title: 'AI 识别排便',
                date: new Date().toISOString().slice(0, 10),
                stoolScore: score as 1 | 2 | 3 | 4 | 5,
              })
              .then(refresh);
          }}
        />

        {/* 远程安抚 */}
        <SectionTitle title="远程安抚" priority="P0" code="6.3" />
        <Card>
          <View style={styles.soothe}>
            {(soothe.data ?? []).map((o) => (
              <TouchableOpacity
                key={o.id}
                activeOpacity={0.75}
                style={[styles.sootheBtn, o.active && styles.sootheBtnOn]}
                onPress={() => onSoothe(o.id)}
              >
                {busyId === o.id ? (
                  <ActivityIndicator color={colors.brandDeep} style={styles.sootheEm} />
                ) : (
                  <Text style={styles.sootheEm}>{o.emoji}</Text>
                )}
                <Text style={[styles.sootheLabel, o.active && styles.sootheLabelOn]}>{o.label}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </Card>

        {/* 环境联动 */}
        <SectionTitle title="环境联动" priority="P1" />
        <View style={styles.env}>
          <Text style={styles.envEm}>🌡️</Text>
          <View style={{ flex: 1 }}>
            {env.data ? (
              <>
                <Text style={styles.envTitle}>
                  客厅 {env.data.tempC}℃ · 湿度 {env.data.humidity}%
                </Text>
                <Text style={styles.envSub}>{env.data.note}</Text>
                {env.data.airQuality ? (
                  <Text style={styles.airLine}>
                    🌬️ PM2.5 {env.data.airQuality.pm25 ?? '—'} · CO₂ {env.data.airQuality.co2 ?? '—'}ppm
                    {env.data.airQuality.hcho != null ? ` · 甲醛 ${env.data.airQuality.hcho}` : ''}
                    {env.data.airQuality.filterLife != null ? ` · 滤芯 ${env.data.airQuality.filterLife}%` : ''}
                  </Text>
                ) : null}
              </>
            ) : (
              <Skeleton height={30} />
            )}
            <View style={styles.envBtnRow}>
              <TouchableOpacity activeOpacity={0.7} onPress={onClimateAuto} disabled={climateBusy}>
                <Text style={styles.climateBtn}>{climateBusy ? '🤖 AI 巡检中…' : '🤖 AI 联动巡检'}</Text>
              </TouchableOpacity>
              <TouchableOpacity activeOpacity={0.7} onPress={() => setAcSettingOpen(true)}>
                <Text style={styles.climateBtn}>⚙️ 空调设定</Text>
              </TouchableOpacity>
            </View>
          </View>
          <TouchableOpacity activeOpacity={0.8} onPress={onToggleAc}>
            <View style={[styles.switch, acValue ? styles.switchOn : styles.switchOff]}>
              <View style={[styles.knob, acValue ? styles.knobOn : styles.knobOff]} />
            </View>
          </TouchableOpacity>
        </View>

        {/* 空气净化器 */}
        <View style={styles.env}>
          <Text style={styles.envEm}>🌬️</Text>
          <View style={{ flex: 1 }}>
            <Text style={styles.envTitle}>空气净化器</Text>
            <Text style={styles.envSub}>{purifierValue ? '运行中' : '已关闭'}</Text>
          </View>
          <TouchableOpacity activeOpacity={0.8} onPress={onTogglePurifier}>
            <View style={[styles.switch, purifierValue ? styles.switchOn : styles.switchOff]}>
              <View style={[styles.knob, purifierValue ? styles.knobOn : styles.knobOff]} />
            </View>
          </TouchableOpacity>
        </View>

        {/* 今日行为时间线 */}
        <SectionTitle
          title="今日行为时间线"
          priority="P0"
          code="6.1"
          more="记一笔"
          onMore={() => setNoteOpen(true)}
          style={{ marginTop: 16 }}
        />
        <Card>
          {timeline.loading && !timeline.data ? (
            <Skeleton height={80} />
          ) : (timeline.data ?? []).length === 0 ? (
            <Text style={styles.emptyText}>今天还没有记录，点「记一笔」添加</Text>
          ) : (
            <Timeline events={timeline.data ?? []} />
          )}
        </Card>
      </ScreenBody>

      {/* 全屏播放 */}
      <Modal visible={fullscreen} animationType="fade" onRequestClose={() => setFullscreen(false)}>
        <Pressable style={styles.fullscreen} onPress={() => setFullscreen(false)}>
          {frameUrl ? (
            <Image
              source={{ uri: `${frameUrl}${frameUrl.includes('?') ? '&' : '?'}_t=${frameNonce}` }}
              style={styles.fullscreenImg}
              resizeMode="contain"
            />
          ) : (
            <>
              <Text style={styles.fullscreenEm}>🎥</Text>
              <Text style={styles.fullscreenHint}>未绑定摄像头 · 点击任意处退出</Text>
            </>
          )}
          <Text style={styles.fullscreenHint}>点击任意处退出全屏</Text>
        </Pressable>
      </Modal>

      {/* 全部告警 */}
      <Sheet visible={alertsOpen} onClose={() => setAlertsOpen(false)} title="全部告警" tall>
        {alertList.length === 0 ? (
          <Text style={styles.emptyText}>暂无告警 🐾</Text>
        ) : (
          alertList.map((a) => (
            <AlertItem
              key={a.id}
              alert={a}
              onDismiss={() => onDismiss(a.id)}
              onExplain={() => setExplainAlert(a)}
            />
          ))
        )}
      </Sheet>

      {/* 空调设定 */}
      <AcSettingSheet
        visible={acSettingOpen}
        acOn={acValue}
        defaultTemp={26}
        onClose={() => setAcSettingOpen(false)}
        onApplied={refresh}
      />

      {/* AI 告警解读 */}
      <AiAlertExplainSheet alert={explainAlert} onClose={() => setExplainAlert(null)} />

      {/* 记一笔 */}
      <NoteSheet
        visible={noteOpen}
        onClose={() => setNoteOpen(false)}
        onSubmit={async (evt) => {
          await api.addTimelineEvent(currentPetId, evt);
          setNoteOpen(false);
          refresh();
          toast('已记录一笔', 'check');
        }}
      />
    </>
  );
}

function CamBtn({ label, onPress, active }: { label: string; onPress: () => void; active?: boolean }) {
  return (
    <TouchableOpacity
      style={[styles.liveCtrlBtn, active && styles.liveCtrlBtnOn]}
      activeOpacity={0.7}
      onPress={onPress}
    >
      <Text style={styles.liveCtrlText}>{label}</Text>
    </TouchableOpacity>
  );
}

function AlertItem({
  alert,
  onDismiss,
  onExplain,
}: {
  alert: Alert;
  onDismiss: () => void;
  onExplain: () => void;
}) {
  const danger = alert.level === 'danger';
  return (
    <View style={[styles.alert, danger ? styles.alertDanger : styles.alertWarn]}>
      <Text style={styles.alertIc}>{alert.icon}</Text>
      <View style={{ flex: 1 }}>
        <Text style={styles.alertTitle}>
          {alert.time} {alert.title}
        </Text>
        <Text style={styles.alertDesc}>{alert.desc}</Text>
        <TouchableOpacity activeOpacity={0.7} onPress={onExplain} hitSlop={6}>
          <Text style={styles.alertExplain}>🤖 AI 解读</Text>
        </TouchableOpacity>
      </View>
      <TouchableOpacity style={styles.alertDismiss} activeOpacity={0.7} onPress={onDismiss} hitSlop={6}>
        <Text style={styles.alertDismissText}>已处理</Text>
      </TouchableOpacity>
    </View>
  );
}

function NoteSheet({
  visible,
  onClose,
  onSubmit,
}: {
  visible: boolean;
  onClose: () => void;
  onSubmit: (evt: Omit<TimelineEvent, 'id'>) => void;
}) {
  const [time, setTime] = useState(nowHM());
  const [type, setType] = useState<BehaviorType>('play');
  const [act, setAct] = useState('');
  const [seeded, setSeeded] = useState(false);

  if (visible && !seeded) {
    setTime(nowHM());
    setType('play');
    setAct('');
    setSeeded(true);
  }
  if (!visible && seeded) setSeeded(false);

  const valid = time.trim().length > 0 && act.trim().length > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="记一笔">
      <Field label="时间" value={time} onChangeText={setTime} placeholder="HH:mm" />
      <Segmented label="行为" value={type} options={BEHAVIOR_OPTS} onChange={setType} />
      <Field
        label="描述"
        value={act}
        onChangeText={setAct}
        placeholder="如 玩耍 · 逗猫棒"
        autoFocus
      />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label="记录"
          disabled={!valid}
          onPress={() =>
            onSubmit({ time: time.trim(), type, icon: BEHAVIOR_EMOJI[type], act: act.trim() })
          }
        />
      </SheetActions>
    </Sheet>
  );
}

const NODE_COLOR: Record<string, string> = {
  rest: colors.accent,
  play: colors.warn,
};

function Timeline({ events }: { events: TimelineEvent[] }) {
  return (
    <View style={styles.timeline}>
      <View style={styles.timelineLine} />
      {events.map((e, i) => (
        <View key={e.id} style={[styles.tlItem, i === events.length - 1 && { paddingBottom: 0 }]}>
          <View style={[styles.node, { borderColor: NODE_COLOR[e.type] ?? colors.brand }]} />
          <Text style={styles.tlTime}>{e.time}</Text>
          <Text style={styles.tlAct}>
            {e.icon} {e.act}
          </Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  loadingFull: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.bg },

  live: {
    height: 210,
    borderRadius: radius.lg,
    overflow: 'hidden',
    backgroundColor: '#333B4A',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 14,
    ...shadow,
  },
  camLabel: {
    position: 'absolute',
    top: 12,
    left: 12,
    backgroundColor: 'rgba(0,0,0,.35)',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radius.pill,
  },
  camLabelText: { color: '#fff', fontSize: 11 },
  liveBadge: {
    position: 'absolute',
    top: 12,
    right: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    backgroundColor: colors.danger,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radius.pill,
  },
  liveDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: '#fff' },
  liveBadgeText: { color: '#fff', fontSize: 11, fontWeight: '700' },
  liveCenter: { alignItems: 'center', opacity: 0.7 },
  liveEm: { fontSize: 40 },
  liveHint: { color: '#fff', fontSize: 13, marginTop: 4 },
  liveImg: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, width: '100%', height: '100%' },
  flash: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: '#fff', opacity: 0.85 },
  liveCtrl: { position: 'absolute', bottom: 12, left: 12, right: 12, flexDirection: 'row', gap: 8 },
  liveCtrlBtn: {
    flex: 1,
    backgroundColor: 'rgba(255,255,255,.16)',
    borderRadius: 10,
    paddingVertical: 8,
    alignItems: 'center',
  },
  liveCtrlBtnOn: { backgroundColor: colors.brand },
  liveCtrlText: { color: '#fff', fontSize: 12 },

  fullscreen: { flex: 1, backgroundColor: '#12151C', alignItems: 'center', justifyContent: 'center' },
  fullscreenEm: { fontSize: 72, opacity: 0.85 },
  fullscreenImg: { width: '96%', height: '88%' },
  fullscreenHint: { color: '#fff', fontSize: 13, marginTop: 12, opacity: 0.7 },

  statusStrip: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  statusBig: { fontSize: 30 },
  statusLabel: { fontSize: 16, fontWeight: '700', color: colors.ink },
  statusSub: { fontSize: 12, color: colors.ink3, marginTop: 2 },

  alertCard: { padding: 12, gap: 10 },
  alert: { flexDirection: 'row', gap: 12, alignItems: 'flex-start', borderRadius: radius.md, padding: 12, borderWidth: 1 },
  alertWarn: { backgroundColor: colors.warnSoft, borderColor: colors.warnBorder },
  alertDanger: { backgroundColor: colors.dangerSoft, borderColor: colors.dangerBorder },
  alertIc: { fontSize: 20 },
  alertTitle: { fontSize: 13, fontWeight: '700', color: colors.ink },
  alertExplain: { fontSize: 11, fontWeight: '700', color: '#4A55C9', marginTop: 4 },
  alertDesc: { fontSize: 12, color: colors.ink2, marginTop: 2 },
  alertDismiss: {
    alignSelf: 'center',
    backgroundColor: 'rgba(255,255,255,.7)',
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 5,
  },
  alertDismissText: { fontSize: 11, fontWeight: '700', color: colors.ink2 },
  emptyText: { fontSize: 13, color: colors.ink3, textAlign: 'center', paddingVertical: 8 },

  soothe: { flexDirection: 'row', gap: 10 },
  sootheBtn: {
    flex: 1,
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingVertical: 14,
    paddingHorizontal: 8,
    alignItems: 'center',
  },
  sootheBtnOn: { backgroundColor: colors.brandSoft },
  sootheEm: { fontSize: 24, marginBottom: 6, height: 28 },
  sootheLabel: { fontSize: 12, fontWeight: '600', color: colors.ink2 },
  sootheLabelOn: { color: colors.brandDeep },

  env: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: colors.accentSoft,
    borderWidth: 1,
    borderColor: '#CFEEE8',
    borderRadius: radius.md,
    paddingVertical: 12,
    paddingHorizontal: 14,
  },
  envEm: { fontSize: 22 },
  envTitle: { fontSize: 14, fontWeight: '700', color: colors.ink },
  envSub: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  airLine: { fontSize: 11, color: colors.accent, marginTop: 4, fontWeight: '600' },
  envBtnRow: { flexDirection: 'row', gap: 16 },
  climateBtn: {
    fontSize: 11,
    fontWeight: '700',
    color: colors.brandDeep,
    marginTop: 6,
  },
  switch: { width: 42, height: 24, borderRadius: 12, justifyContent: 'center', paddingHorizontal: 2 },
  switchOn: { backgroundColor: colors.accent },
  switchOff: { backgroundColor: colors.ink3 },
  knob: { width: 20, height: 20, borderRadius: 10, backgroundColor: '#fff' },
  knobOn: { alignSelf: 'flex-end' },
  knobOff: { alignSelf: 'flex-start' },

  timeline: { paddingLeft: 26 },
  timelineLine: { position: 'absolute', left: 8, top: 6, bottom: 6, width: 2, backgroundColor: colors.line },
  tlItem: { paddingBottom: 16 },
  node: {
    position: 'absolute',
    left: -22,
    top: 2,
    width: 16,
    height: 16,
    borderRadius: 8,
    backgroundColor: '#fff',
    borderWidth: 3,
    borderColor: colors.brand,
  },
  tlTime: { fontSize: 11, color: colors.ink3 },
  tlAct: { fontSize: 13, fontWeight: '600', color: colors.ink, marginTop: 1 },
});
