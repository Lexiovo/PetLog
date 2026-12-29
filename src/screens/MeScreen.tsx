import React, { useEffect, useState } from 'react';
import { Linking, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Card, SectionTitle, Skeleton, Toggle } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { ConfirmSheet } from '../components/ConfirmSheet';
import { PetForm } from '../components/PetForm';
import { AuthSheet } from '../components/AuthSheet';
import { MiAccountSheet } from '../components/MiAccountSheet';
import { Avatar, pickAvatarImage } from '../components/Avatar';
import { Field, PrimaryButton, GhostButton, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { usePet } from '../context/PetContext';
import { useAuth } from '../context/AuthContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius } from '../theme';
import { Pet, Device, MiAccountStatus, PushSettings, SettingGroup, SettingRow } from '../mock/types';
import { Icon } from '../components/Icon';
import { CatMark } from '../components/Deco';

/** 设备类型：摄像头 / 空调（空调伴侣）/ 传感器 / 空气净化器。 */
type DevType = Device['deviceType'];

const DEV_LABEL: Record<DevType, string> = {
  camera: '摄像头',
  ac_partner: '空调',
  sensor: '传感器',
  purifier: '空气净化器',
};

const DEV_ICON: Record<DevType, string> = {
  camera: 'camera',
  ac_partner: 'wind',
  sensor: 'thermometer',
  purifier: 'sparkles',
};

/** 24 小时制 HH:mm。跨零点合法（23:00 → 07:00）。 */
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;

/** 帮助与反馈里的常见问题（静态 mock）。 */
const FAQ = [
  { q: '如何添加多只宠物？', a: '在「我的 · 我的宠物」点「添加」，或看护页顶部切换头里的「添加宠物」。' },
  { q: '抓拍的照片存在哪里？', a: '看护页点「抓拍」后会自动保存到本地相册。' },
  { q: '体重趋势支持多长时间？', a: '健康档案的体重趋势支持近 3 月 / 近 6 月 / 近一年三档折线图。' },
  { q: '告警和通知从哪里来？', a: '基于 AI 行为识别，告警与 Vlog 通过 App 消息主动推送，可在看护页处理告警，点铃铛查看通知中心。' },
];

export function MeScreen() {
  const [feedbackText, setFeedbackText] = useState('');
  // 账号与安全（改密码 / 注销）
  const [oldPwd, setOldPwd] = useState('');
  const [newPwd, setNewPwd] = useState('');
  const [changingPwd, setChangingPwd] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [sendingFeedback, setSendingFeedback] = useState(false);
  const { pets, currentPetId, setCurrentPetId, refresh } = usePet();
  const toast = useToast();
  const { user, ready, logout, updateUser } = useAuth();
  const groups = useAsync(() => api.getSettingGroups(), []);

  // 设备绑定（摄像头 / 空调 / 空气净化器）
  const [deviceVersion, setDeviceVersion] = useState(0);
  const devices = useAsync(() => api.getDevices(), [deviceVersion]);
  const deviceList = devices.data ?? [];
  // 三类设备都绑定了才在「设备管理」右侧显示「已连接」
  const allConnected =
    deviceList.some((d) => d.deviceType === 'camera') &&
    deviceList.some((d) => d.deviceType === 'ac_partner') &&
    deviceList.some((d) => d.deviceType === 'purifier');
  // 设备类型 → 真实绑定状态文案（由 deviceList 驱动，不再写死）
  function deviceRowValue(rowId: string): string | undefined {
    if (rowId === 'miAccount') {
      const s = miAccount.data;
      if (!s) return undefined;
      return s.bound ? (s.miUsername || '已绑定') : '未绑定';
    }
    const type = rowId === 'ac' ? 'ac_partner' : rowId === 'purifier' ? 'purifier' : 'camera';
    const dev = deviceList.find((d) => d.deviceType === type);
    return dev ? '已连接' : undefined;
  }

  // 米家账号绑定（一切设备/环境数据的来源）
  const [miSheet, setMiSheet] = useState(false);
  const [miVersion, setMiVersion] = useState(0);
  const miAccount = useAsync(() => api.getMiAccount(), [miVersion, deviceVersion]);

  const [deviceSheet, setDeviceSheet] = useState<DevType | null>(null);
  const [camFormOpen, setCamFormOpen] = useState(false);
  const [camName, setCamName] = useState('');
  const [camUrl, setCamUrl] = useState('');
  const [devType, setDevType] = useState<DevType>('camera');
  const [addingDevice, setAddingDevice] = useState(false);

  // App 消息推送偏好（总开关 + 免打扰时段 + 飞书 Webhook）
  const [pushSheet, setPushSheet] = useState(false);
  const [push, setPush] = useState<PushSettings | null>(null);
  const [dndStart, setDndStart] = useState('23:00');
  const [dndEnd, setDndEnd] = useState('07:00');
  const [savingPush, setSavingPush] = useState(false);
  const [webhook, setWebhook] = useState('');
  const [webhookEdit, setWebhookEdit] = useState(false);
  const [savingWebhook, setSavingWebhook] = useState(false);
  const [testingPush, setTestingPush] = useState(false);
  /** 是否已配飞书 Webhook —— 决定推送开关能否打开 */
  const pushReady = !!(push?.feishuWebhook ?? '').trim();

  // 进页面就加载推送偏好 —— 行内开关一直可见，不能等开弹窗才拉
  // （否则 push 为 null，onTogglePush 静默 return，开关点了没反应）
  useEffect(() => {
    let alive = true;
    api.getPushSettings()
      .then((p) => {
        if (!alive) return;
        setPush(p);
        setDndStart(p.dndStart);
        setDndEnd(p.dndEnd);
        setWebhook(p.feishuWebhook ?? '');
      })
      .catch(() => {
        // 拉取失败保持 null，行内开关会禁用并提示配置
      });
    return () => {
      alive = false;
    };
  }, []);

  // 打开推送弹窗时再拉一次（可能刚在别处改过）
  useEffect(() => {
    if (!pushSheet) return;
    let alive = true;
    api.getPushSettings().then((p) => {
      if (!alive) return;
      setPush(p);
      setDndStart(p.dndStart);
      setDndEnd(p.dndEnd);
      setWebhook(p.feishuWebhook ?? '');
      setWebhookEdit(!(p.feishuWebhook ?? '').trim());
    });
    return () => {
      alive = false;
    };
  }, [pushSheet]);

  // 弹窗态
  const [detail, setDetail] = useState<'settings' | 'family' | 'help' | 'about' | 'privacy' | 'terms' | 'security' | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [manageOpen, setManageOpen] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [editPet, setEditPet] = useState<Pet | null>(null);
  const [savingPet, setSavingPet] = useState(false);
  const [confirmDel, setConfirmDel] = useState<Pet | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function onAddPet(draft: Omit<Pet, 'id'>) {
    setAdding(true);
    const pet = await api.addPet(draft);
    setAdding(false);
    setAddOpen(false);
    refresh();
    setCurrentPetId(pet.id);
    toast('已添加宠物', 'check');
  }

  async function onSavePet(draft: Omit<Pet, 'id'>) {
    if (!editPet) return;
    setSavingPet(true);
    await api.updatePet(editPet.id, draft);
    setSavingPet(false);
    setEditPet(null);
    refresh();
    toast('资料已保存', 'check');
  }

  async function onDeletePet() {
    if (!confirmDel) return;
    setDeleting(true);
    try {
      await api.deletePet(confirmDel.id);
      setConfirmDel(null);
      setManageOpen(true); // 回到管理列表看删除结果
      refresh();
      toast('已删除宠物', 'trash');
    } catch (e) {
      toast(e instanceof Error ? e.message : '删除失败，请重试');
    } finally {
      setDeleting(false);
    }
  }

  /** 账户头像：相册选一张 → 传到文件存储 → 把取流地址写回当前账号资料。 */
  async function onPickMyAvatar() {
    try {
      const picked = await pickAvatarImage();
      if (!picked) return;
      const { avatar } = await api.uploadAvatar(picked);
      await updateUser({ avatar });
      toast('头像已更新', 'check');
    } catch (e) {
      toast(e instanceof Error ? e.message : '选图失败，请重试');
    }
  }

  async function onAddCamera() {
    if (!camName.trim() || !camUrl.trim()) return;
    setAddingDevice(true);
    try {
      await api.addDevice({
        provider: devType === 'camera' ? 'rtsp' : 'xiaomi',
        providerDeviceId: camUrl.trim(),
        deviceType: devType,
        displayName: camName.trim(),
      });
      setCamFormOpen(false);
      setCamName('');
      setCamUrl('');
      setDeviceVersion((v) => v + 1);
      toast('已添加设备', 'check');
    } catch (e) {
      toast(e instanceof Error ? e.message : '添加失败，请重试');
    } finally {
      setAddingDevice(false);
    }
  }

  async function onDeleteDevice(id: string) {
    try {
      await api.deleteDevice(id);
      setDeviceVersion((v) => v + 1);
      toast('已删除设备', 'trash');
    } catch (e) {
      toast(e instanceof Error ? e.message : '删除失败，请重试');
    }
  }

  /** 推送总开关：即时落库，不关弹窗。 */
  async function onTogglePush(enabled: boolean) {
    // 未配 webhook 时不允许开 —— 否则开了开关飞书那边静默无事，比报错更难查
    if (enabled && !push?.feishuWebhook) {
      toast('请先填写飞书机器人 Webhook');
      setPushSheet(true);
      return;
    }
    const prev = push;
    if (prev) setPush({ ...prev, enabled }); // 乐观更新
    try {
      const next = await api.updatePushSettings({ enabled });
      setPush(next);
    } catch (e) {
      setPush(prev ?? null);
      toast(e instanceof Error ? e.message : '保存失败，请重试');
    }
  }

  /** 保存飞书 Webhook：没配好之前推送开关不给开。 */
  async function onSaveWebhook() {
    const v = webhook.trim();
    if (!v) {
      toast('请填写飞书机器人 Webhook 地址');
      return;
    }
    if (!v.startsWith('https://open.feishu.cn/open-apis/bot/')) {
      toast('地址格式不正确，应以 https://open.feishu.cn/open-apis/bot/ 开头');
      return;
    }
    setSavingWebhook(true);
    try {
      const next = await api.updatePushSettings({ feishuWebhook: v });
      setPush(next);
      setWebhook(next.feishuWebhook ?? '');
      setWebhookEdit(false);
      toast('飞书 Webhook 已保存', 'check');
    } catch (e) {
      toast(e instanceof Error ? e.message : '保存失败，请重试');
    } finally {
      setSavingWebhook(false);
    }
  }

  /** 发一条测试推送：演示兜底，点一下飞书群立刻收卡片。 */
  async function onTestPush() {
    if (testingPush) return;
    setTestingPush(true);
    try {
      const r = await api.sendTestPush();
      if (r.sentToFeishu) {
        toast('测试推送已发送，请查看飞书群', 'check');
      } else {
        // 未外发要如实说原因，不能让用户以为群里有了
        const reason = r.skippedReason ? '：' + r.skippedReason : '';
        toast('App 内已记录，但未发到飞书群' + reason);
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : '发送失败，请重试');
    } finally {
      setTestingPush(false);
    }
  }

  /** 保存免打扰时段（24 小时制 HH:mm，允许跨零点）。 */
  async function onSaveDnd() {
    const s = dndStart.trim();
    const e = dndEnd.trim();
    if (!HHMM.test(s) || !HHMM.test(e)) {
      toast('时段格式应为 24 小时制 HH:mm，如 23:00');
      return;
    }
    if (s === e) {
      toast('开始与结束时间不能相同');
      return;
    }
    setSavingPush(true);
    try {
      const next = await api.updatePushSettings({ dndStart: s, dndEnd: e });
      setPush(next);
      setPushSheet(false);
      toast('免打扰时段已保存', 'check');
    } catch (err) {
      toast(err instanceof Error ? err.message : '保存失败，请重试');
    } finally {
      setSavingPush(false);
    }
  }

  /** 设置行点击：设备 / 推送打开对应弹窗，其余进详情。 */
  function onSettingPress(row: SettingRow) {
    switch (row.id) {
      case 'settings':
        setDetail('settings');
        break;
      case 'camera':
        setDeviceSheet('camera');
        break;
      case 'ac':
        setDeviceSheet('ac_partner');
        break;
      case 'purifier':
        setDeviceSheet('purifier');
        break;
      case 'miAccount':
        setMiSheet(true);
        break;
      case 'appPush':
        // 进推送弹窗：总开关 + 免打扰时段（HH:mm）一并编辑
        setPushSheet(true);
        break;
      default:
        toast(row.label);
    }
  }

  return (
    <>
      <TitleHeader title="我的" mark="bar" deco />
      <ScreenBody>
        {!ready ? (
          <Card style={styles.meHead}>
            <Avatar value="user" size={58} bg={colors.brand} color="#FFFFFF" />
            <View style={{ flex: 1 }}>
              <Skeleton height={28} style={{ width: 140 }} />
            </View>
          </Card>
        ) : user ? (
          <Card style={styles.meHead}>
            {/* 点头像换账户头像 */}
            <TouchableOpacity activeOpacity={0.8} onPress={onPickMyAvatar} style={styles.meAvaTap}>
              <Avatar value={user.avatar} size={58} bg={colors.brandSoft} />
              <View style={styles.meAvaBadge}>
                <Icon name="camera" size={11} color="#FFFFFF" strokeWidth={2.2} />
              </View>
            </TouchableOpacity>
            <View style={{ flex: 1 }}>
              <Text style={styles.meName}>{user.name}</Text>
              <Text style={styles.meSub} numberOfLines={1}>
                {user.email}
              </Text>
              <Text style={styles.meSubMeta}>{pets.length} 只宠物</Text>
            </View>
            <TouchableOpacity
              hitSlop={8}
              activeOpacity={0.7}
              onPress={async () => {
                await logout();
                toast('已退出登录');
              }}
            >
              <Text style={styles.meLogout}>退出</Text>
            </TouchableOpacity>
            <TouchableOpacity hitSlop={8} activeOpacity={0.7} onPress={() => setDetail('security')}>
              <Text style={[styles.meLogout, { color: colors.ink3 }]}>安全</Text>
            </TouchableOpacity>
          </Card>
        ) : (
          // 未登录：整卡即入口，点按打开邮箱登录
          <TouchableOpacity activeOpacity={0.7} onPress={() => setAuthOpen(true)}>
            <Card style={styles.meHead}>
              <Avatar value="user" size={58} bg={colors.brand} color="#FFFFFF" />
              <View style={{ flex: 1 }}>
                <Text style={styles.meName}>未登录</Text>
                <Text style={styles.meSub}>登录后可同步宠物档案与多端数据</Text>
              </View>
              <Text style={styles.meLoginLink}>邮箱登录 ›</Text>
            </Card>
          </TouchableOpacity>
        )}

        <SectionTitle title="我的宠物" more="管理" onMore={() => setManageOpen(true)} />
        <Card style={styles.petsRow}>
          {pets.map((p) => {
            const active = p.id === currentPetId;
            return (
              <TouchableOpacity
                key={p.id}
                style={styles.petItem}
                activeOpacity={0.7}
                onPress={() => {
                  setCurrentPetId(p.id);
                  toast(`已切换到 ${p.name}`);
                }}
              >
                {/* 头像环画在 Avatar 内部：图片 absoluteFill 铺满，不再被外层 border 内缩裁掉 */}
                <Avatar
                  value={p.avatar}
                  size={52}
                  bg={colors.brandSoft}
                  ring={active ? colors.brand : undefined}
                  style={styles.petCircle}
                />
                <Text style={[styles.petItemName, active && styles.petItemNameOn]}>{p.name}</Text>
                {active ? <View style={styles.petUnderline} /> : null}
              </TouchableOpacity>
            );
          })}
          <TouchableOpacity style={styles.petItem} activeOpacity={0.7} onPress={() => setAddOpen(true)}>
            <View style={[styles.petCircle, styles.petCircleAdd]}>
              <Icon name="plus" size={22} color={colors.ink3} />
            </View>
            <Text style={styles.petItemAdd}>添加</Text>
          </TouchableOpacity>
        </Card>

        {groups.loading || !groups.data ? (
          <Skeleton height={120} />
        ) : (
          groups.data.map((g) => (
            <SettingsGroup
              key={g.id}
              group={
                g.id === 'device' || g.id === 'mi'
                  ? {
                      ...g,
                      rows: g.rows.map((r) => ({ ...r, value: deviceRowValue(r.id) })),
                    }
                  : g.id === 'push'
                    ? {
                        ...g,
                        // 未配 Webhook 时给出状态提示，开关同时置灰
                        rows: g.rows.map((r) => ({
                          ...r,
                          value: pushReady ? undefined : '未配置 Webhook',
                        })),
                      }
                    : g
              }
              onRowPress={onSettingPress}
              status={g.id === 'device' ? (allConnected ? '已连接' : undefined) : undefined}
              rowSwitch={g.id === 'push' && push ? push.enabled : undefined}
              onRowSwitch={g.id === 'push' ? onTogglePush : undefined}
              switchDisabled={g.id === 'push' ? !pushReady : undefined}
            />
          ))
        )}
      </ScreenBody>

      {/* 设置 */}
      <Sheet visible={detail === 'settings'} onClose={() => setDetail(null)} title="设置">
        <View style={styles.listCardFlat}>
          <SettingItem
            row={{ id: 'family', icon: 'users', label: '家庭成员共享' }}
            last={false}
            onPress={() => setDetail('family')}
          />
          <SettingItem
            row={{ id: 'help', icon: 'help', label: '帮助与反馈' }}
            last={false}
            onPress={() => setDetail('help')}
          />
          <SettingItem
            row={{ id: 'about', icon: 'info', label: '关于 PetLog', value: 'v0.1' }}
            last
            onPress={() => setDetail('about')}
          />
        </View>
      </Sheet>

      {/* 家庭成员共享 */}
      <Sheet visible={detail === 'family'} onClose={() => setDetail('settings')} title="家庭成员共享">
        <Text style={styles.blockTitle}>邀请家人一起看护</Text>
        <Text style={styles.aboutDesc}>
          生成邀请链接后发给家人，对方加入即可共同查看宠物的看护画面、健康档案与每日 Vlog。
        </Text>
        <View style={styles.soonBadge}>
          <Text style={styles.soonText}>🚀 即将上线</Text>
        </View>
        <Text style={styles.aboutDesc}>
          家庭共享开发中，敬请期待。当前账号数据仅本人可见（服务端按账号隔离）。
        </Text>
      </Sheet>

      {/* 帮助与反馈 */}
      <Sheet visible={detail === 'help'} onClose={() => setDetail('settings')} title="帮助与反馈" tall>
        <Text style={styles.blockTitle}>常见问题</Text>
        <View style={{ gap: 10 }}>
          {FAQ.map((f, i) => (
            <View key={i} style={styles.faq}>
              <Text style={styles.faqQ}>Q · {f.q}</Text>
              <Text style={styles.faqA}>{f.a}</Text>
            </View>
          ))}
        </View>
        <Text style={[styles.blockTitle, { marginTop: 18 }]}>联系我们</Text>
        <View style={styles.contactRow}>
          <View style={styles.contactIcon}>
            <Icon name="message" size={17} color={colors.brandDeep} strokeWidth={1.9} />
          </View>
          <Text style={styles.contactText}>App 内意见反馈</Text>
        </View>
        <TouchableOpacity
          style={styles.contactRow}
          activeOpacity={0.7}
          onPress={() =>
            void Linking.openURL('mailto:3177993573@qq.com?subject=PetLog 反馈').catch(() =>
              toast('请用邮件客户端联系 3177993573@qq.com'),
            )
          }
        >
          <View style={styles.contactIcon}>
            <Icon name="mail" size={17} color={colors.brandDeep} strokeWidth={1.9} />
          </View>
          <Text style={[styles.contactText, { color: colors.brandDeep, fontWeight: '700' }]}>
            3177993573@qq.com ›
          </Text>
        </TouchableOpacity>
        <Field
          label="反馈内容"
          value={feedbackText}
          onChangeText={setFeedbackText}
          placeholder="描述问题或建议，我们会认真看每一条"
          multiline
        />
        <PrimaryButton
          label={sendingFeedback ? '提交中…' : '提交反馈'}
          style={{ marginTop: 16 }}
          loading={sendingFeedback}
          disabled={!feedbackText.trim()}
          onPress={async () => {
            setSendingFeedback(true);
            try {
              await api.submitFeedback(feedbackText.trim());
              setFeedbackText('');
              setDetail(null);
              toast('反馈已提交，感谢支持 🐾', 'check');
            } catch {
              toast('提交失败，请稍后重试');
            } finally {
              setSendingFeedback(false);
            }
          }}
        />
      </Sheet>

      {/* 账号与安全 */}
      <Sheet visible={detail === 'security'} onClose={() => setDetail(null)} title="账号与安全" tall>
        <Text style={styles.blockTitle}>修改密码</Text>
        <Field label="当前密码" value={oldPwd} onChangeText={setOldPwd} placeholder="输入当前密码" secureTextEntry />
        <View style={{ height: 10 }} />
        <Field label="新密码" value={newPwd} onChangeText={setNewPwd} placeholder="至少 6 位" secureTextEntry />
        <PrimaryButton
          label={changingPwd ? '提交中…' : '修改密码'}
          style={{ marginTop: 14 }}
          loading={changingPwd}
          disabled={!oldPwd || newPwd.length < 6}
          onPress={async () => {
            setChangingPwd(true);
            try {
              await api.changePassword({ oldPassword: oldPwd, newPassword: newPwd });
              setOldPwd('');
              setNewPwd('');
              setDetail(null);
              toast('密码已修改，请用新密码重新登录', 'check');
              await logout();
            } catch (e) {
              toast(e instanceof Error ? e.message : '修改失败，请检查当前密码');
            } finally {
              setChangingPwd(false);
            }
          }}
        />

        <Text style={[styles.blockTitle, { marginTop: 26 }]}>危险操作</Text>
        <Text style={styles.aboutDesc}>
          注销账号将删除你的全部数据：宠物档案、健康记录、设备绑定、反馈——此操作不可恢复。
        </Text>
        <GhostButton
          label="注销账号并删除全部数据"
          tone="danger"
          style={{ marginTop: 12 }}
          onPress={() => setConfirmDelete(true)}
        />
      </Sheet>

      {/* 注销二次确认 */}
      <ConfirmSheet
        visible={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        loading={deletingAccount}
        title="注销账号"
        message="确认删除账号及全部数据？此操作不可恢复。"
        onConfirm={async () => {
          setDeletingAccount(true);
          try {
            await api.deleteAccount();
            setConfirmDelete(false);
            setDetail(null);
            await logout();
            toast('账号已注销', 'trash');
          } catch {
            toast('注销失败，请稍后重试');
            setDeletingAccount(false);
          }
        }}
      />

      {/* 隐私政策 / 用户协议 */}
      <Sheet visible={detail === 'privacy' || detail === 'terms'} onClose={() => setDetail('about')} title={detail === 'privacy' ? '隐私政策' : '用户协议'} tall>
        <Text style={styles.aboutDesc}>
          {detail === 'privacy'
            ? `我们重视你和毛孩子的隐私：

· 账号仅需邮箱与密码，密码经加盐哈希存储，任何人（包括我们）无法反推明文
· 宠物资料、健康档案、看护数据按账号隔离存储，其他用户无法访问
· 摄像头画面仅在你的设备与你绑定的账号之间传输
· AI 分析所需的健康数据仅用于生成分析结果，不会用于其他用途
· 你可以随时删除宠物与账号数据

如有隐私相关问题，请联系 3177993573@qq.com`
            : `欢迎使用 PetLog：

· 本应用提供宠物看护、健康记录与 AI 分析辅助功能
· AI 问诊/分析仅供参考，不能替代执业兽医的诊断与治疗
· 请勿将本应用用于任何违法或有害动物福利的用途
· 摄像头、空调等设备的绑定与控制需获得设备所有者授权
· 服务可能因维护而短暂中断，我们会尽量提前通知

继续使用即表示你已阅读并同意本协议。`}
        </Text>
      </Sheet>

      {/* 关于 PetLog */}
      <Sheet visible={detail === 'about'} onClose={() => setDetail('settings')} title="关于 PetLog">
        <View style={styles.aboutWrap}>
          <View style={styles.aboutLogo}>
            <CatMark size={42} color={colors.ink} />
          </View>
          <Text style={styles.aboutName}>PetLog</Text>
          <Text style={styles.aboutVer}>版本 v0.1</Text>
          <Text style={styles.aboutDesc}>
            AI 宠物监护助手：远程看护、行为识别、健康档案与每日 Vlog，把毛孩的一生变成可珍藏的数据资产。
          </Text>
        </View>
        <View style={[styles.listCardFlat, { marginTop: 16 }]}>
          <SettingItem row={{ id: 'privacy', icon: 'lock', label: '隐私政策' }} last={false} onPress={() => setDetail('privacy')} />
          <SettingItem row={{ id: 'terms', icon: 'fileText', label: '用户协议' }} last={false} onPress={() => setDetail('terms')} />
          <SettingItem row={{ id: 'ver', icon: 'info', label: '版本', value: 'v0.1' }} last onPress={() => toast('当前版本 v0.1')} />
        </View>
      </Sheet>

      {/* 管理宠物 */}
      <Sheet visible={manageOpen} onClose={() => setManageOpen(false)} title="管理宠物" tall>
        <View style={{ gap: 10 }}>
          {pets.map((p) => (
            <View key={p.id} style={styles.mgRow}>
              <Avatar value={p.avatar} size={44} bg={colors.brandSoft} />
              <View style={{ flex: 1 }}>
                <Text style={styles.mgName}>{p.name}</Text>
                <Text style={styles.mgMeta}>
                  {p.breed} · {p.ageYears}岁 · {p.weightKg}kg
                </Text>
              </View>
              <TouchableOpacity
                hitSlop={6}
                style={styles.mgBtn}
                onPress={() => {
                  setManageOpen(false);
                  setEditPet(p);
                }}
              >
                <Text style={styles.mgBtnText}>编辑</Text>
              </TouchableOpacity>
              <TouchableOpacity
                hitSlop={6}
                style={styles.mgBtn}
                disabled={pets.length <= 1}
                onPress={() => {
                  // RN 两个 Modal 叠着不可靠：先关管理弹窗，再开确认弹窗
                  setManageOpen(false);
                  setConfirmDel(p);
                }}
              >
                <Text style={[styles.mgBtnText, { color: pets.length <= 1 ? colors.ink3 : colors.danger }]}>
                  删除
                </Text>
              </TouchableOpacity>
            </View>
          ))}
        </View>
        <PrimaryButton
          label="添加宠物"
          style={{ marginTop: 14 }}
          onPress={() => {
            setManageOpen(false);
            setAddOpen(true);
          }}
        />
      </Sheet>

      {/* 设备管理：按入口类型过滤（摄像头 / 空调 / 空气净化器） */}
      <Sheet
        visible={!!deviceSheet}
        onClose={() => {
          setDeviceSheet(null);
          setCamFormOpen(false);
        }}
        title={deviceSheet ? DEV_LABEL[deviceSheet] : '设备'}
        tall
      >
        {deviceList.filter((d) => d.deviceType === deviceSheet).length === 0 ? (
          <Text style={styles.aboutDesc}>
            暂无{deviceSheet ? DEV_LABEL[deviceSheet] : '设备'}，点下方「添加」绑定你的设备
          </Text>
        ) : (
          <View style={{ gap: 10 }}>
            {deviceList
              .filter((d) => d.deviceType === deviceSheet)
              .map((d) => (
                <View key={d.id} style={styles.mgRow}>
                  <View style={styles.mgAva}>
                    <Icon
                      name={DEV_ICON[d.deviceType] ?? 'camera'}
                      size={20}
                      color={colors.brandDeep}
                      strokeWidth={1.9}
                    />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.mgName}>{d.displayName}</Text>
                    <Text style={styles.mgMeta} numberOfLines={1}>{d.providerDeviceId}</Text>
                  </View>
                  <TouchableOpacity hitSlop={6} style={styles.mgBtn} onPress={() => onDeleteDevice(d.id)}>
                    <Text style={[styles.mgBtnText, { color: colors.danger }]}>删除</Text>
                  </TouchableOpacity>
                </View>
              ))}
          </View>
        )}
        {camFormOpen ? (
          <>
            {/* 类型由入口锁定：从「空调管理」进来的只加空调，不会加出列表里看不到的设备 */}
            <Field
              label="名称"
              value={camName}
              onChangeText={setCamName}
              placeholder={
                devType === 'camera'
                  ? '如 客厅摄像头'
                  : devType === 'ac_partner'
                    ? '如 客厅空调'
                    : '如 客厅空气净化器'
              }
            />
            <Field
              label={devType === 'camera' ? '播放地址或流名' : '米家设备 did'}
              value={camUrl}
              onChangeText={setCamUrl}
              placeholder={devType === 'camera' ? '如 test 或 http://IP:8080/live/test.m3u8' : '如 959586686（探针脚本可查）'}
              autoFocus
            />
            <SheetActions>
              <GhostButton label="取消" onPress={() => setCamFormOpen(false)} />
              <PrimaryButton
                label="添加"
                disabled={!camName.trim() || !camUrl.trim()}
                loading={addingDevice}
                onPress={onAddCamera}
              />
            </SheetActions>
          </>
        ) : (
          <PrimaryButton
            label={`添加${deviceSheet ? DEV_LABEL[deviceSheet] : '设备'}`}
            style={{ marginTop: 14 }}
            onPress={() => {
              if (deviceSheet) setDevType(deviceSheet);
              setCamFormOpen(true);
            }}
          />
        )}
      </Sheet>

      {/* 米家账号：登录 / 短信验证码 / 设备列表 */}
      <MiAccountSheet
        visible={miSheet}
        onClose={() => setMiSheet(false)}
        onChanged={() => {
          setMiVersion((v) => v + 1);
          setDeviceVersion((v) => v + 1);
        }}
      />

      {/* App 消息推送：飞书 Webhook + 总开关 + 免打扰时段（24 小时制） */}
      <Sheet visible={pushSheet} onClose={() => setPushSheet(false)} title="App 消息推送" tall>
        <Text style={styles.blockTitle}>飞书机器人 Webhook</Text>
        <Text style={styles.pushHint}>
          推送会以卡片形式发到飞书群。请在飞书群「设置 → 群机器人」添加自定义机器人后，
          把 Webhook 地址填在这里。未配置时无法开启推送。
        </Text>
        {pushReady && !webhookEdit ? (
          <View style={styles.webhookRow}>
            <View style={{ flex: 1 }}>
              <Text style={styles.webhookMasked}>
                {String(push?.feishuWebhook ?? '').replace(/\/hook\/(.{8}).+$/, '/hook/$1…')}
              </Text>
              <Text style={styles.webhookOk}>✓ 已配置</Text>
            </View>
            <GhostButton label="修改" onPress={() => setWebhookEdit(true)} />
          </View>
        ) : (
          <>
            <Field
              label="Webhook 地址"
              value={webhook}
              onChangeText={setWebhook}
              placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..."
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
            />
            <PrimaryButton
              label="保存 Webhook"
              style={{ marginTop: 10 }}
              loading={savingWebhook}
              onPress={onSaveWebhook}
            />
          </>
        )}

        {pushReady ? (
          <View style={{ marginTop: 14 }}>
            <GhostButton label={testingPush ? '发送中…' : '发送测试推送'} onPress={onTestPush} />
          </View>
        ) : null}

        <Text style={[styles.blockTitle, { marginTop: 20 }]}>接收推送</Text>
        <View style={styles.listCardFlat}>
          <View style={[styles.listRow, styles.listRowBorder]}>
            <View style={styles.listIc}>
              <Icon name="bell" size={18} color={colors.brandDeep} />
            </View>
            <Text style={styles.listLabel}>接收推送</Text>
            <Toggle value={!!push?.enabled} onChange={onTogglePush} disabled={!pushReady} />
          </View>
        </View>

        <Text style={[styles.blockTitle, { marginTop: 18 }]}>告警免打扰时段</Text>
        <Text style={styles.pushHint}>
          该时段内不打扰你，告警仍会照常记录。24 小时制，可跨零点（如 23:00 → 07:00）。
        </Text>
        <View style={{ flexDirection: 'row', gap: 10 }}>
          <View style={{ flex: 1 }}>
            <Field
              label="开始"
              value={dndStart}
              onChangeText={setDndStart}
              placeholder="23:00"
              keyboardType="numbers-and-punctuation"
            />
          </View>
          <View style={{ flex: 1 }}>
            <Field
              label="结束"
              value={dndEnd}
              onChangeText={setDndEnd}
              placeholder="07:00"
              keyboardType="numbers-and-punctuation"
            />
          </View>
        </View>
        <PrimaryButton
          label="保存时段"
          style={{ marginTop: 12 }}
          loading={savingPush}
          onPress={onSaveDnd}
        />
      </Sheet>

      {/* 邮箱登录 / 注册 */}
      <AuthSheet visible={authOpen} onClose={() => setAuthOpen(false)} />

      {/* 添加 / 编辑宠物 */}
      <PetForm visible={addOpen} onClose={() => setAddOpen(false)} onSubmit={onAddPet} submitting={adding} />
      <PetForm
        visible={!!editPet}
        pet={editPet}
        onClose={() => setEditPet(null)}
        onSubmit={onSavePet}
        submitting={savingPet}
      />

      <ConfirmSheet
        visible={!!confirmDel}
        onClose={() => {
          setConfirmDel(null);
          setManageOpen(true); // 取消删除后回到管理列表
        }}
        onConfirm={onDeletePet}
        loading={deletingAccount}
        title="删除宠物"
        message={confirmDel ? `删除「${confirmDel.name}」的全部档案与记录？此操作不可撤销。` : undefined}
      />
    </>
  );
}

function SettingsGroup({
  group,
  onRowPress,
  status,
  rowSwitch,
  onRowSwitch,
  switchDisabled,
}: {
  group: SettingGroup;
  onRowPress: (row: SettingRow) => void;
  /** 章节标题右侧的纯文本状态（如「已连接」），不可点。 */
  status?: string;
  /** 行内开关的当前值（只作用于 kind=switch 的行）。 */
  rowSwitch?: boolean;
  onRowSwitch?: (v: boolean) => void;
  /** 行内开关禁用态（如未配飞书 Webhook 时的推送开关）。 */
  switchDisabled?: boolean;
}) {
  return (
    <>
      {group.title ? <SectionTitle title={group.title} more={status} doodle /> : null}
      <Card style={styles.listCard}>
        {group.rows.map((r, i) => (
          <SettingItem
            key={r.id}
            row={r}
            last={i === group.rows.length - 1}
            onPress={() => onRowPress(r)}
            switchOn={r.kind === 'switch' ? rowSwitch : undefined}
            onSwitch={r.kind === 'switch' ? onRowSwitch : undefined}
            switchDisabled={r.kind === 'switch' ? switchDisabled : undefined}
          />
        ))}
      </Card>
    </>
  );
}

function SettingItem({
  row,
  last,
  onPress,
  switchOn,
  onSwitch,
  switchDisabled,
}: {
  row: SettingRow;
  last: boolean;
  onPress: () => void;
  switchOn?: boolean;
  onSwitch?: (v: boolean) => void;
  switchDisabled?: boolean;
}) {
  return (
    <View style={[styles.listRow, !last && styles.listRowBorder]}>
      {/* 行身可点进详情；开关是兄弟节点，不会被行身抢走点击 */}
      <TouchableOpacity style={styles.listRowMain} activeOpacity={0.6} onPress={onPress}>
        <View style={styles.listIc}>
          <Icon name={row.icon} size={18} color={colors.brandDeep} />
        </View>
        <Text style={styles.listLabel}>{row.label}</Text>
        {row.value ? <Text style={styles.listVal}>{row.value}</Text> : null}
      </TouchableOpacity>
      {onSwitch !== undefined ? (
        <Toggle value={!!switchOn} onChange={onSwitch} disabled={!!switchDisabled} />
      ) : (
        <TouchableOpacity style={styles.chev} activeOpacity={0.6} onPress={onPress} hitSlop={8}>
          <Icon name="chevron-right" size={16} color={colors.ink3} strokeWidth={2} />
        </TouchableOpacity>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  meHead: { flexDirection: 'row', gap: 14, alignItems: 'center' },
  meAvaTap: { position: 'relative' },
  meAvaBadge: {
    position: 'absolute',
    right: -2,
    bottom: -2,
    width: 20,
    height: 20,
    borderRadius: 10,
    backgroundColor: colors.brand,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: colors.card,
  },
  meName: { fontSize: 18, fontWeight: '800', color: colors.ink, letterSpacing: -0.2 },
  meSub: { fontSize: 12, color: colors.ink3, marginTop: 3 },
  meSubMeta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  meLoginLink: { fontSize: 13, fontWeight: '700', color: colors.brandDeep },
  meLogout: { fontSize: 13, fontWeight: '700', color: colors.danger },

  petsRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 18 },
  petItem: { alignItems: 'center', minWidth: 56 },
  // 只做外边距定位；头像描边由 Avatar 的 ring 自己画，避免 border 内缩裁掉图片
  petCircle: { marginBottom: 5 },
  petCircleAdd: {
    width: 52,
    height: 52,
    borderRadius: 26,
    marginBottom: 5,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
    borderStyle: 'dashed',
    borderColor: colors.line,
    borderWidth: 1.5,
  },
  petUnderline: {
    width: 16,
    height: 2,
    borderRadius: 1,
    backgroundColor: colors.brand,
    marginTop: 3,
  },
  petItemName: { fontSize: 12, color: colors.ink2 },
  petItemNameOn: { color: colors.brandDeep, fontWeight: '700' },
  petItemAdd: { fontSize: 12, color: colors.ink3 },

  listCard: { paddingVertical: 2, paddingHorizontal: 14 },
  listCardFlat: {
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingHorizontal: 14,
  },
  listRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 12 },
  listRowMain: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 12 },
  listRowBorder: { borderBottomWidth: 1, borderBottomColor: colors.line },
  listIc: {
    width: 34,
    height: 34,
    borderRadius: 10,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  listLabel: { flex: 1, fontSize: 14, fontWeight: '500', color: colors.ink },
  listVal: { fontSize: 12, color: colors.ink3 },
  chev: { marginLeft: 8 },

  blockTitle: { fontSize: 13, fontWeight: '800', color: colors.ink2, marginBottom: 10 },
  faq: { backgroundColor: colors.bg, borderRadius: radius.md, padding: 12 },
  faqQ: { fontSize: 13, fontWeight: '700', color: colors.ink },
  faqA: { fontSize: 12, color: colors.ink2, marginTop: 4, lineHeight: 18 },
  contactRow: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 6 },
  contactIcon: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: colors.brandSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  contactText: { fontSize: 13, color: colors.ink2 },

  aboutWrap: { alignItems: 'center', paddingVertical: 8 },
  aboutLogo: {
    width: 72,
    height: 72,
    borderRadius: 20,
    backgroundColor: colors.brandSoft,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 12,
  },
  aboutName: { fontSize: 20, fontWeight: '800', color: colors.ink },
  aboutVer: { fontSize: 12, color: colors.ink3, marginTop: 2 },
  soonBadge: { alignSelf: 'flex-start', backgroundColor: '#FFF1EA', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 4, marginTop: 12 },
  soonText: { fontSize: 12, fontWeight: '700', color: '#E8622A' },
  aboutDesc: { fontSize: 13, color: colors.ink2, marginTop: 12, lineHeight: 20, textAlign: 'center' },
  pushHint: { fontSize: 12, color: colors.ink3, marginBottom: 12, lineHeight: 18 },
  webhookRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: colors.brandTint,
    borderRadius: radius.md,
    padding: 12,
    marginBottom: 6,
  },
  webhookMasked: { fontSize: 12, fontWeight: '700', color: colors.ink },
  webhookOk: { fontSize: 11, color: colors.brandDeep, marginTop: 3, fontWeight: '600' },

  mgRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingVertical: 10,
    paddingHorizontal: 12,
  },
  mgAva: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: colors.brandSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  mgName: { fontSize: 14, fontWeight: '700', color: colors.ink },
  mgMeta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  mgBtn: { paddingHorizontal: 6, paddingVertical: 3 },
  mgBtnText: { fontSize: 13, fontWeight: '700', color: colors.brandDeep },
});
