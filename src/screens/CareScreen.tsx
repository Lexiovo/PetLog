import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Modal,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { Card, SectionTitle, Skeleton } from '../components/ui';
import { ScreenBody } from '../components/Screen';
import { PetSwitchHeader } from '../components/PetSwitchHeader';
import { EmptyPetGuide } from '../components/EmptyPetGuide';
import { AiAlertExplainSheet } from '../components/AiAlertExplainSheet';
import { AcSettingSheet } from '../components/AcSettingSheet';
import { CameraStream } from '../components/CameraStream';
import { Sheet } from '../components/Sheet';
import { Field, PrimaryButton, Segmented, SheetActions, GhostButton } from '../components/Form';
import { useToast } from '../components/Toast';
import { Icon, IconName } from '../components/Icon';
import { EmptyHint } from '../components/Deco';
import { usePet } from '../context/PetContext';
import { useAuth } from '../context/AuthContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { Alert, BehaviorAnalysis, BehaviorType, TimelineEvent } from '../mock/types';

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

/** 行为 → 线性图标名（数据层存图标名，UI 用 Icon 渲染）。 */
const BEHAVIOR_ICON: Record<BehaviorType, string> = {
  rest: 'moonSleep',
  play: 'activity',
  eat: 'utensils',
  drink: 'droplet',
  toilet: 'bowl',
  active: 'paw',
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
  const { ready } = useAuth();
  const toast = useToast();

  const status = useAsync(() => api.getStatus(currentPetId!), [currentPetId], !!currentPetId);
  const alerts = useAsync(() => api.getAlerts(currentPetId!), [currentPetId, dataVersion], !!currentPetId);
  const timeline = useAsync(() => api.getTimeline(currentPetId!), [currentPetId, dataVersion], !!currentPetId);
  // ready 后才请求：避免 token 未恢复时 401，导致环境/设备数据加载失败
  const env = useAsync(() => api.getEnvironment(), [dataVersion], ready);
  const miAccount = useAsync(() => api.getMiAccount(), [dataVersion], ready);
  const miBound = miAccount.data?.bound === true;

  // 摄像头设备：兼容完整 HLS 地址、流名和旧版 JPEG 帧地址。
  const devices = useAsync(() => api.getDevices(), [dataVersion], ready);
  const cameraDevice = (devices.data ?? []).find((d) => d.deviceType === 'camera');
  const cameraSource = cameraDevice?.providerDeviceId?.trim();
  const streamBase = process.env.EXPO_PUBLIC_STREAM_BASE_URL ?? 'http://staging-petlog-api.srv';
  const hlsUrl = cameraSource
    ? /\.m3u8(?:$|[?#])/i.test(cameraSource)
      ? cameraSource
      : !/^https?:\/\//i.test(cameraSource)
        ? `${streamBase.replace(/\/$/, '')}/live/${encodeURIComponent(cameraSource)}.m3u8`
        : null
    : null;
  const frameUrl = cameraSource && !hlsUrl ? cameraSource : null;
  const [hlsPlaying, setHlsPlaying] = useState(false);

  // 旧版 JPEG 帧地址继续轮询；HLS 播放器会自行持续拉流。
  const [frameNonce, setFrameNonce] = useState(0);
  useEffect(() => {
    if (!frameUrl) return;
    const t = setInterval(() => setFrameNonce((n) => n + 1), 1500);
    return () => clearInterval(t);
  }, [frameUrl]);

  const [acLocal, setAcLocal] = useState<boolean | null>(null);
  const [purifierLocal, setPurifierLocal] = useState<boolean | null>(null);
  const [climateBusy, setClimateBusy] = useState(false);

  // 摄像头交互态（纯前端）
  const [talking, setTalking] = useState(false);
  const [flash, setFlash] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);

  // AI 行为分析
  const [analysis, setAnalysis] = useState<BehaviorAnalysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  /** 触发 AI 行为分析（后台任务 + 轮询；结果落库，时间线/告警区直接展示） */
  async function onAnalyze() {
    if (analyzing || !currentPetId) return;
    setAnalyzing(true);
    try {
      const result = await api.analyzeBehavior(currentPetId);
      setAnalysis(result);
      // 结果已落库：刷新时间线/告警（api.getTimeline/getAlerts 读到 AI 行）
      refresh();
      if (result.interventions.length > 0) {
        toast(`🤖 检测到 ${result.interventions[0].behavior}`, 'sparkles');
      } else {
        toast('AI 分析完成', 'check');
      }
    } catch {
      toast('分析失败，请检查后端配置');
    } finally {
      setAnalyzing(false);
    }
  }

  // 弹窗
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [noteOpen, setNoteOpen] = useState(false);
  const [explainAlert, setExplainAlert] = useState<Alert | null>(null);
  const [acSettingOpen, setAcSettingOpen] = useState(false);

  const acValue = acLocal ?? env.data?.acOn ?? false;
  const purifierValue = purifierLocal ?? env.data?.purifierOn ?? false;
  // 未绑定米家账号时禁用开关（点了只会 403）
  const controlDisabled = !miBound;

  async function onToggleAc() {
    const next = !acValue;
    setAcLocal(next); // 乐观切换
    try {
      await api.toggleAc(next);
      refresh();
      toast(next ? '已开启空调联动' : '已关闭空调联动');
    } catch (e) {
      setAcLocal(!next); // 失败 → 回滚
      // 后端 detail 是中文 UI 文案（权限不足 / 米家云失败各有具体提示），直接透出
      toast(e instanceof Error ? e.message : '空调控制失败，请重试');
    }
  }

  async function onTogglePurifier() {
    const next = !purifierValue;
    setPurifierLocal(next); // 乐观切换
    try {
      await api.togglePurifier(next);
      refresh();
      toast(next ? '已开启净化器' : '已关闭净化器');
    } catch (e) {
      setPurifierLocal(!next); // 失败 → 回滚
      toast(e instanceof Error ? e.message : '净化器控制失败，请重试');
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
    } catch (e) {
      toast(e instanceof Error ? e.message : 'AI 巡检失败，请重试');
    } finally {
      setClimateBusy(false);
    }
  }

  function onTalk() {
    setTalking((t) => {
      const next = !t;
      toast(next ? '对讲已开启（音频链路即将上线）' : '对讲已关闭', 'mic');
      return next;
    });
  }

  async function onSnapshot() {
    if (!cameraSource) {
      toast('未绑定摄像头，先到「我的 → 摄像头管理」添加设备');
      return;
    }
    setFlash(true);
    setTimeout(() => setFlash(false), 220);
    if (frameUrl && typeof document !== 'undefined') {
      // 旧版 JPEG 帧地址直接下载当前帧。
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
    // 抓拍当前帧：HLS 流无独立快照接口，从 <video> 元素截帧（Web 端）
    if (typeof document === 'undefined') {
      toast('抓拍暂仅支持 Web 端');
      return;
    }
    const video = document.querySelector('video[data-petlog-camera-stream]') as HTMLVideoElement | null;
    if (!video || video.videoWidth === 0) {
      toast('视频尚未开始播放，请稍后再试');
      return;
    }
    try {
      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const context = canvas.getContext('2d');
      if (!context) throw new Error('无法创建截图画布');
      context.drawImage(video, 0, 0);
      const a = document.createElement('a');
      a.href = canvas.toDataURL('image/jpeg', 0.92);
      a.download = `PetLog-抓拍-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.jpg`;
      a.click();
      toast('已抓拍并保存到本地', 'camera');
    } catch (error) {
      toast(error instanceof DOMException && error.name === 'SecurityError'
        ? '抓拍失败：视频服务需要允许跨域读取'
        : '抓拍失败，请稍后再试');
    }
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
        {/* 实时画面：HLS 直播或旧版 JPEG 帧流 */}
        <View style={styles.live}>
          <View style={styles.camLabel}>
            <Icon name="camera" size={13} color="#FFFFFF" strokeWidth={1.9} />
            <Text style={styles.camLabelText}>{cameraDevice?.displayName ?? '客厅摄像头'}</Text>
          </View>
          {(frameUrl || (hlsUrl && hlsPlaying)) ? (
            <View style={styles.liveBadge}>
              <View style={styles.liveDot} />
              <Text style={styles.liveBadgeText}>LIVE</Text>
            </View>
          ) : (
            <View style={styles.liveBadge}>
              <Text style={styles.liveBadgeText}>{cameraSource ? '连接中' : '未连接'}</Text>
            </View>
          )}
          {hlsUrl && !fullscreen ? (
            <CameraStream key={hlsUrl} uri={hlsUrl} style={styles.liveImg} fit="cover" onPlayingChange={setHlsPlaying} />
          ) : frameUrl ? (
            <Image
              source={{ uri: `${frameUrl}${frameUrl.includes('?') ? '&' : '?'}_t=${frameNonce}` }}
              style={styles.liveImg}
              resizeMode="cover"
            />
          ) : !cameraSource ? (
            <View style={styles.liveCenter}>
              <Icon
                name={talking ? 'mic' : 'camera'}
                size={40}
                color="#FFFFFF"
                strokeWidth={1.5}
              />
              <Text style={styles.liveHint}>
                {talking ? '对讲中…' : '暂无摄像头，请在「我的」绑定'}
              </Text>
            </View>
          ) : null}
          {flash ? <View style={styles.flash} /> : null}
          <View style={styles.liveCtrl}>
            <CamBtn icon="volume" label="对讲" active={talking} onPress={onTalk} />
            <CamBtn icon="camera" label="抓拍" onPress={onSnapshot} />
            <CamBtn icon="maximize" label="全屏" onPress={() => setFullscreen(true)} />
          </View>
        </View>

        {/* AI 行为分析 */}
        <TouchableOpacity
          activeOpacity={0.8}
          onPress={onAnalyze}
          disabled={analyzing}
          style={styles.aiBtn}
        >
          <Text style={styles.aiBtnText}>
            {analyzing ? '🤖 AI 分析中…' : '🤖 AI 行为分析'}
          </Text>
          {analysis ? (
            <Text style={styles.aiBtnSub}>
              {analysis.stats.llmCalls} 次分析 · {analysis.stats.motionPct}% 运动 · {analysis.alerts.length} 告警
            </Text>
          ) : (
            <Text style={styles.aiBtnSub}>点击分析监控画面中的猫咪行为</Text>
          )}
        </TouchableOpacity>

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
                <View style={styles.statusEmWrap}>
                  <Icon name={status.data.emoji} size={26} color={colors.brandDeep} strokeWidth={1.8} />
                </View>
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
          more={alertList.length ? '全部' : undefined}
          onMore={() => setAlertsOpen(true)}
          doodle
        />
        <Card tone="peach" style={styles.alertCard}>
          {alerts.loading && !alerts.data ? (
            <Skeleton height={54} />
          ) : alertList.length === 0 ? (
            <EmptyHint text="暂无告警，一切安好" />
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

        {/* 设备联动 */}
        <SectionTitle title="设备联动" doodle />
        <View style={styles.env}>
          <View style={styles.envIcon}>
            <Icon name="thermometer" size={19} color={colors.brandDeep} strokeWidth={1.9} />
          </View>
          <View style={{ flex: 1 }}>
            {env.data ? (
              <>
                {!miBound ? (
                  <Text style={styles.envTitle}>未绑定米家账号</Text>
                ) : env.data.tempC != null || env.data.humidity != null ? (
                  <Text style={styles.envTitle}>
                    {env.data.tempC != null ? `客厅 ${env.data.tempC}℃` : '客厅 —'}
                    {env.data.humidity != null ? ` · 湿度 ${env.data.humidity}%` : ''}
                  </Text>
                ) : (
                  <Text style={styles.envTitle}>未连接温湿度设备</Text>
                )}
                {!miBound ? (
                  <Text style={styles.envSub}>请到「我的 → 米家账号」登录你的小米账号</Text>
                ) : null}
                {env.data.airQuality ? (
                  <View style={styles.airRow}>
                    <Icon name="wind" size={12} color={colors.brandDeep} strokeWidth={2} />
                    <Text style={styles.airLine}>
                      PM2.5 {env.data.airQuality.pm25 ?? '—'} · CO₂ {env.data.airQuality.co2 ?? '—'}ppm
                      {env.data.airQuality.hcho != null ? ` · 甲醛 ${env.data.airQuality.hcho}` : ''}
                      {env.data.airQuality.filterLife != null ? ` · 滤芯 ${env.data.airQuality.filterLife}%` : ''}
                    </Text>
                  </View>
                ) : null}
              </>
            ) : (
              <Skeleton height={30} />
            )}
            <View style={styles.envBtnRow}>
              <TouchableOpacity
                activeOpacity={0.7}
                onPress={onClimateAuto}
                disabled={climateBusy}
                style={styles.climateBtn}
              >
                <Icon name="sparkles" size={13} color={colors.brandDeep} strokeWidth={2} />
                <Text style={styles.climateBtnText}>{climateBusy ? 'AI 巡检中…' : 'AI 联动巡检'}</Text>
              </TouchableOpacity>
              <TouchableOpacity
                activeOpacity={0.7}
                onPress={() => setAcSettingOpen(true)}
                style={styles.climateBtn}
              >
                <Icon name="settings" size={13} color={colors.brandDeep} strokeWidth={2} />
                <Text style={styles.climateBtnText}>空调设定</Text>
              </TouchableOpacity>
            </View>
          </View>
          <TouchableOpacity activeOpacity={0.8} onPress={onToggleAc} disabled={controlDisabled}>
            <View style={[styles.switch, acValue ? styles.switchOn : styles.switchOff]}>
              <View style={[styles.knob, acValue ? styles.knobOn : styles.knobOff]} />
            </View>
          </TouchableOpacity>
        </View>

        {/* 空气净化器 */}
        <View style={styles.env}>
          <View style={styles.envIcon}>
            <Icon name="wind" size={19} color={colors.brandDeep} strokeWidth={1.9} />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.envTitle}>空气净化器</Text>
            <Text style={styles.envSub}>
              {!miBound ? '未绑定米家账号' : purifierValue ? '运行中' : '已关闭'}
            </Text>
          </View>
          <TouchableOpacity activeOpacity={0.8} onPress={onTogglePurifier} disabled={controlDisabled}>
            <View style={[styles.switch, purifierValue ? styles.switchOn : styles.switchOff]}>
              <View style={[styles.knob, purifierValue ? styles.knobOn : styles.knobOff]} />
            </View>
          </TouchableOpacity>
        </View>

        {/* 今日行为时间线：主路径是 AI 行为识别自动写入，「记一笔」只作手动补充 */}
        <SectionTitle
          title="今日行为时间线"
          more="记一笔"
          onMore={() => setNoteOpen(true)}
          style={{ marginTop: 8 }}
          doodle
        />
        <Text style={styles.tlCaption}>AI 行为识别自动记录 · 可手动补记</Text>
        <Card>
          {timeline.loading && !timeline.data ? (
            <Skeleton height={80} />
          ) : (timeline.data ?? []).length === 0 ? (
            <EmptyHint text="今天还没有识别到行为，可点「记一笔」补记" />
          ) : (
            <Timeline events={timeline.data ?? []} />
          )}
        </Card>
      </ScreenBody>

      {/* 全屏播放 */}
      <Modal visible={fullscreen} animationType="fade" onRequestClose={() => setFullscreen(false)}>
        <View style={styles.fullscreen}>
          {hlsUrl ? (
            <CameraStream key={hlsUrl} uri={hlsUrl} style={styles.fullscreenImg} fit="contain" controls onPlayingChange={setHlsPlaying} />
          ) : frameUrl ? (
            <Image
              source={{ uri: `${frameUrl}${frameUrl.includes('?') ? '&' : '?'}_t=${frameNonce}` }}
              style={styles.fullscreenImg}
              resizeMode="contain"
            />
          ) : (
            <>
              <Icon name="camera" size={64} color="#FFFFFF" strokeWidth={1.4} />
              <Text style={styles.fullscreenHint}>未绑定摄像头</Text>
            </>
          )}
          <TouchableOpacity style={styles.fullscreenClose} onPress={() => setFullscreen(false)}>
            <Text style={styles.fullscreenCloseText}>退出全屏</Text>
          </TouchableOpacity>
        </View>
      </Modal>

      {/* 全部告警 */}
      <Sheet visible={alertsOpen} onClose={() => setAlertsOpen(false)} title="全部告警" tall>
        {alertList.length === 0 ? (
          <EmptyHint text="暂无告警" width={96} />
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
          await api.addTimelineEvent(currentPetId, { ...evt, source: 'manual' });
          setNoteOpen(false);
          refresh();
          toast('已补记一笔', 'check');
        }}
      />
    </>
  );
}

function CamBtn({
  icon,
  label,
  onPress,
  active,
}: {
  icon: IconName;
  label: string;
  onPress: () => void;
  active?: boolean;
}) {
  return (
    <TouchableOpacity
      style={[styles.camBtn, active && styles.camBtnOn]}
      activeOpacity={0.7}
      onPress={onPress}
    >
      <Icon name={icon} size={16} color="#FFFFFF" strokeWidth={1.9} />
      <Text style={styles.camBtnText}>{label}</Text>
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
      <View style={styles.alertIcWrap}>
        <Icon name={alert.icon} size={19} color={colors.brandDeep} strokeWidth={1.9} />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={styles.alertTitle}>
          {alert.time} {alert.title}
        </Text>
        <Text style={styles.alertDesc}>{alert.desc}</Text>
        <View style={styles.alertBtnRow}>
          <TouchableOpacity activeOpacity={0.7} onPress={onExplain} style={styles.alertExplainBtn}>
            <Icon name="sparkles" size={11} color="#FFFFFF" strokeWidth={2} />
            <Text style={styles.alertExplainText}>AI 解读</Text>
          </TouchableOpacity>
          <TouchableOpacity activeOpacity={0.7} onPress={onDismiss} style={styles.alertDismiss}>
            <Text style={styles.alertDismissText}>已处理</Text>
          </TouchableOpacity>
        </View>
      </View>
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
            onSubmit({ time: time.trim(), type, icon: BEHAVIOR_ICON[type], act: act.trim() })
          }
        />
      </SheetActions>
    </Sheet>
  );
}

const NODE_COLOR: Record<string, string> = {
  rest: colors.brandLight,
  play: colors.brand,
};

function Timeline({ events }: { events: TimelineEvent[] }) {
  return (
    <View style={styles.timeline}>
      <View style={styles.timelineLine} />
      {events.map((e, i) => (
        <View key={e.id} style={[styles.tlItem, i === events.length - 1 && { paddingBottom: 0 }]}>
          <View style={[styles.node, { borderColor: NODE_COLOR[e.type] ?? colors.brand }]} />
          <View style={styles.tlTimeRow}>
            <Text style={styles.tlTime}>{e.time}</Text>
            <Text style={e.source === 'manual' ? styles.tlSrcManual : styles.tlSrcAi}>
              {e.source === 'manual' ? '手动' : 'AI 识别'}
            </Text>
          </View>
          <View style={styles.tlActRow}>
            <Icon name={e.icon} size={15} color={colors.brandDeep} strokeWidth={1.9} />
            <Text style={styles.tlAct}>{e.act}</Text>
          </View>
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
    backgroundColor: '#2D2822',
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
    ...shadow,
  },
  camLabel: {
    position: 'absolute',
    top: 12,
    left: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(45,40,34,.5)',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radius.pill,
  },
  camLabelText: { color: '#FFFFFF', fontSize: 11 },
  liveBadge: {
    position: 'absolute',
    top: 12,
    right: 12,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: 'rgba(45,40,34,.55)',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: 'rgba(255,255,255,.16)',
  },
  liveDot: {
    width: 7,
    height: 7,
    borderRadius: 4,
    backgroundColor: colors.brandLight,
  },
  liveBadgeText: { color: '#FFFFFF', fontSize: 11, fontWeight: '700', letterSpacing: 1 },
  liveCenter: { alignItems: 'center', opacity: 0.75, gap: 8 },
  liveHint: { color: '#FFFFFF', fontSize: 13 },
  liveImg: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, width: '100%', height: '100%' },
  flash: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: '#FFFFFF', opacity: 0.85 },
  liveCtrl: {
    position: 'absolute',
    bottom: 12,
    left: 0,
    right: 0,
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 16,
  },
  camBtn: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: 'rgba(45,40,34,.55)',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 1,
  },
  camBtnOn: { backgroundColor: colors.brand },
  camBtnText: { color: '#FFFFFF', fontSize: 9, fontWeight: '600' },

  aiBtn: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.md,
    paddingVertical: 14,
    paddingHorizontal: 16,
    marginBottom: 14,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: colors.brand,
  },
  aiBtnText: { fontSize: 15, fontWeight: '700', color: colors.brandDeep },
  aiBtnSub: { fontSize: 11, color: colors.ink3, marginTop: 3 },

  // 深色媒体区：与 colors.media 同色（摄像头 / 全屏播放）
  fullscreen: {
    flex: 1,
    backgroundColor: '#2D2822',
    alignItems: 'center',
    justifyContent: 'center',
  },
  fullscreenImg: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, width: '100%', height: '100%' },
  fullscreenHint: { color: '#FFFFFF', fontSize: 13, marginTop: 12, opacity: 0.7 },
  fullscreenClose: { position: 'absolute', top: 40, right: 16, padding: 10, backgroundColor: 'rgba(0,0,0,.6)', borderRadius: 8 },
  fullscreenCloseText: { color: '#FFFFFF', fontSize: 14, fontWeight: '700' },

  statusStrip: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  statusEmWrap: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: colors.neutralSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  statusLabel: { fontSize: 16, fontWeight: '700', color: colors.ink },
  statusSub: { fontSize: 12, color: colors.ink3, marginTop: 2 },

  alertCard: { padding: 12, gap: 10 },
  alert: {
    flexDirection: 'row',
    gap: 12,
    alignItems: 'flex-start',
    borderRadius: radius.md,
    padding: 12,
    borderWidth: 1,
  },
  alertWarn: { backgroundColor: colors.brandTint, borderColor: colors.brandLine },
  alertDanger: { backgroundColor: colors.brandSoft, borderColor: colors.brandLine },
  alertIcWrap: {
    width: 40,
    height: 40,
    borderRadius: 20,
    backgroundColor: colors.brandSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  alertTitle: { fontSize: 13, fontWeight: '700', color: colors.ink },
  alertDesc: { fontSize: 12, color: colors.ink2, marginTop: 2 },
  alertBtnRow: { flexDirection: 'row', gap: 8, marginTop: 9 },
  alertExplainBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: colors.brand,
    borderRadius: radius.pill,
    paddingHorizontal: 11,
    paddingVertical: 6,
  },
  alertExplainText: { fontSize: 11, fontWeight: '700', color: '#FFFFFF' },
  alertDismiss: {
    backgroundColor: 'rgba(255,255,255,.8)',
    borderRadius: radius.pill,
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderWidth: 1,
    borderColor: colors.line,
  },
  alertDismissText: { fontSize: 11, fontWeight: '700', color: colors.ink2 },

  env: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: colors.neutralSoft,
    borderWidth: 1,
    borderColor: colors.line,
    borderRadius: radius.md,
    paddingVertical: 11,
    paddingHorizontal: 14,
    marginBottom: 10,
  },
  envIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  envTitle: { fontSize: 14, fontWeight: '700', color: colors.ink },
  envSub: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  airRow: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 4 },
  airLine: { fontSize: 11, color: colors.brandDeep, fontWeight: '600' },
  envBtnRow: { flexDirection: 'row', gap: 16 },
  climateBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    marginTop: 6,
  },
  climateBtnText: {
    fontSize: 11,
    fontWeight: '700',
    color: colors.brandDeep,
  },
  switch: { width: 42, height: 24, borderRadius: 12, justifyContent: 'center', paddingHorizontal: 2 },
  switchOn: { backgroundColor: colors.brand },
  switchOff: { backgroundColor: colors.ink3 },
  knob: { width: 20, height: 20, borderRadius: 10, backgroundColor: colors.card },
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
    backgroundColor: colors.card,
    borderWidth: 3,
    borderColor: colors.brand,
  },
  tlCaption: {
    fontSize: 11,
    color: colors.ink3,
    marginTop: -6,
    marginBottom: 8,
    marginHorizontal: 2,
  },
  tlTimeRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  tlTime: { fontSize: 11, color: colors.ink3 },
  tlSrcAi: {
    fontSize: 9,
    fontWeight: '700',
    color: colors.brandDeep,
    backgroundColor: colors.brandSoft,
    borderRadius: radius.pill,
    paddingHorizontal: 6,
    paddingVertical: 1,
    overflow: 'hidden',
  },
  tlSrcManual: {
    fontSize: 9,
    fontWeight: '700',
    color: colors.ink3,
    backgroundColor: colors.neutralSoft,
    borderRadius: radius.pill,
    paddingHorizontal: 6,
    paddingVertical: 1,
    overflow: 'hidden',
  },
  tlActRow: { flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 2 },
  tlAct: { fontSize: 13, fontWeight: '600', color: colors.ink },
});
