import React, { useState, useEffect } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Card, SectionTitle, Skeleton } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { ConfirmSheet } from '../components/ConfirmSheet';
import { PetForm } from '../components/PetForm';
import { AuthSheet } from '../components/AuthSheet';
import { Field, PrimaryButton, Segmented, GhostButton, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { usePet } from '../context/PetContext';
import { useAuth } from '../context/AuthContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { Pet, Device, SettingGroup, SettingRow } from '../mock/types';
import { Icon } from '../components/Icon';

/** 帮助与反馈里的常见问题（静态 mock）。 */
const FAQ = [
  { q: '如何添加多只宠物？', a: '在「我的 · 我的宠物」点「添加」，或看护页顶部切换头里的「添加宠物」。' },
  { q: '抓拍的照片存在哪里？', a: '看护页点「📸 抓拍」后会自动保存到本地相册。' },
  { q: '体重趋势支持多长时间？', a: '健康档案的体重趋势支持近 3 月 / 近 6 月 / 近一年三档折线图。' },
  { q: '告警和通知从哪里来？', a: '基于 AI 行为识别，告警与 Vlog 通过 App 消息主动推送，可在看护页处理告警，点铃铛查看通知中心。' },
];

export function MeScreen() {
  const { pets, currentPetId, setCurrentPetId, refresh } = usePet();
  const toast = useToast();
  const { user, ready, logout } = useAuth();
  const groups = useAsync(() => api.getSettingGroups(), []);

  // 设备绑定（摄像头等）
  const [deviceVersion, setDeviceVersion] = useState(0);
  const devices = useAsync(() => api.getDevices(), [deviceVersion]);
  const [deviceSheet, setDeviceSheet] = useState(false);
  const [camFormOpen, setCamFormOpen] = useState(false);
  const [camName, setCamName] = useState('');
  const [camUrl, setCamUrl] = useState('');
  const [devType, setDevType] = useState<'camera' | 'sensor' | 'ac_partner'>('camera');
  const [addingDevice, setAddingDevice] = useState(false);
  const [mySettings, setMySettings] = useState<{ appPush: boolean; dnd: boolean; dndRange: string } | null>(null);

  // 用户设置（推送/免打扰）从后端恢复
  useEffect(() => {
    api.getMySettings().then(setMySettings).catch(() => undefined);
  }, []);

  // 弹窗态
  const [detail, setDetail] = useState<'settings' | 'family' | 'help' | 'about' | 'privacy' | 'terms' | null>(null);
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
    await api.deletePet(confirmDel.id);
    setDeleting(false);
    setConfirmDel(null);
    refresh();
    toast('已删除宠物', 'trash');
  }

  async function onAddCamera() {
    if (!camName.trim() || !camUrl.trim()) return;
    setAddingDevice(true);
    await api.addDevice({
      provider: devType === 'camera' ? 'rtsp' : 'xiaomi',
      providerDeviceId: camUrl.trim(),
      deviceType: devType,
      displayName: camName.trim(),
    });
    setAddingDevice(false);
    setCamFormOpen(false);
    setCamName('');
    setCamUrl('');
    setDevType('camera');
    setDeviceVersion((v) => v + 1);
    toast('已添加设备', 'check');
  }

  async function onDeleteDevice(id: string) {
    await api.deleteDevice(id);
    setDeviceVersion((v) => v + 1);
    toast('已删除设备', 'trash');
  }

  /** 设置行点击：设置 / 帮助 / 关于打开详情，其余给出即时反馈。 */
  function onSettingPress(row: SettingRow) {
    switch (row.id) {
      case 'settings':
        setDetail('settings');
        break;
      case 'camera':
        setDeviceSheet(true);
        break;
      case 'climate':
        toast('米家设备联动已连接（真实控制）');
        break;
      case 'appPush':
        void api.updateMySettings({ appPush: !(mySettings?.appPush ?? true) }).then((s) => {
          setMySettings(s);
          toast(`App 消息推送已${s.appPush ? '开启' : '关闭'}`, 'bell');
        });
        break;
      case 'dnd':
        void api.updateMySettings({ dnd: !(mySettings?.dnd ?? true) }).then((s) => {
          setMySettings(s);
          toast(`免打扰（${s.dndRange}）已${s.dnd ? '开启' : '关闭'}`);
        });
        break;
      default:
        toast(row.label);
    }
  }

  return (
    <>
      <TitleHeader title="我的" />
      <ScreenBody>
        {!ready ? (
          <Card style={styles.meHead}>
            <View style={styles.meAva}>
              <Icon name="user" size={26} color="#fff" strokeWidth={2} />
            </View>
            <View style={{ flex: 1 }}>
              <Skeleton height={30} style={{ width: 140 }} />
            </View>
          </Card>
        ) : user ? (
          <Card style={styles.meHead}>
            <View style={styles.meAva}>
              <Icon name="user" size={26} color="#fff" strokeWidth={2} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.meName}>{user.name}</Text>
              <Text style={styles.meSub}>
                {user.email} · {pets.length} 只宠物
              </Text>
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
          </Card>
        ) : (
          // 未登录：整卡即入口，点按打开邮箱登录
          <TouchableOpacity activeOpacity={0.7} onPress={() => setAuthOpen(true)}>
            <Card style={styles.meHead}>
              <View style={styles.meAva}>
                <Icon name="user" size={26} color="#fff" strokeWidth={2} />
              </View>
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
                <View style={[styles.petCircle, active && styles.petCircleOn]}>
                  <Text style={styles.petAva}>{p.avatar}</Text>
                </View>
                <Text style={[styles.petItemName, active && styles.petItemNameOn]}>{p.name}</Text>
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

        {groups.loading || !groups.data
          ? <Skeleton height={120} />
          : groups.data.map((g) => <SettingsGroup key={g.id} group={g} onRowPress={onSettingPress} />)}
      </ScreenBody>

      {/* 设置 */}
      <Sheet visible={detail === 'settings'} onClose={() => setDetail(null)} title="设置">
        <View style={styles.listCardFlat}>
          <SettingItem
            row={{ id: 'family', icon: '👥', label: '家庭成员共享' }}
            last={false}
            onPress={() => setDetail('family')}
          />
          <SettingItem
            row={{ id: 'help', icon: '❓', label: '帮助与反馈' }}
            last={false}
            onPress={() => setDetail('help')}
          />
          <SettingItem
            row={{ id: 'about', icon: 'ℹ️', label: '关于 PetLog', value: 'v0.1' }}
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
          <Text style={styles.contactEm}>💬</Text>
          <Text style={styles.contactText}>App 内意见反馈</Text>
        </View>
        <View style={styles.contactRow}>
          <Text style={styles.contactEm}>📮</Text>
          <Text style={styles.contactText}>support@petlog.app</Text>
        </View>
        <PrimaryButton
          label="提交反馈"
          style={{ marginTop: 16 }}
          onPress={() => {
            setDetail(null);
            toast('反馈已提交，感谢支持 🐾', 'check');
          }}
        />
      </Sheet>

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

如有隐私相关问题，请联系 support@petlog.app`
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
            <Text style={styles.aboutLogoEm}>🐾</Text>
          </View>
          <Text style={styles.aboutName}>PetLog</Text>
          <Text style={styles.aboutVer}>版本 v0.1</Text>
          <Text style={styles.aboutDesc}>
            AI 宠物监护助手：远程看护、行为识别、健康档案与每日 Vlog，把毛孩的一生变成可珍藏的数据资产。
          </Text>
        </View>
        <View style={[styles.listCardFlat, { marginTop: 16 }]}>
          <SettingItem row={{ id: 'privacy', icon: '🔒', label: '隐私政策' }} last={false} onPress={() => setDetail('privacy')} />
          <SettingItem row={{ id: 'terms', icon: '📄', label: '用户协议' }} last={false} onPress={() => setDetail('terms')} />
          <SettingItem row={{ id: 'ver', icon: 'ℹ️', label: '检查更新', value: '已是最新' }} last onPress={() => toast('已是最新版本', 'check')} />
        </View>
      </Sheet>

      {/* 管理宠物 */}
      <Sheet visible={manageOpen} onClose={() => setManageOpen(false)} title="管理宠物" tall>
        <View style={{ gap: 10 }}>
          {pets.map((p) => (
            <View key={p.id} style={styles.mgRow}>
              <View style={styles.mgAva}>
                <Text style={styles.mgAvaEm}>{p.avatar}</Text>
              </View>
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
                onPress={() => setConfirmDel(p)}
              >
                <Text style={[styles.mgBtnText, { color: pets.length <= 1 ? colors.ink3 : colors.danger }]}>
                  删除
                </Text>
              </TouchableOpacity>
            </View>
          ))}
        </View>
        <PrimaryButton
          label="＋ 添加宠物"
          style={{ marginTop: 14 }}
          onPress={() => {
            setManageOpen(false);
            setAddOpen(true);
          }}
        />
      </Sheet>

      {/* 设备管理（摄像头） */}
      <Sheet visible={deviceSheet} onClose={() => { setDeviceSheet(false); setCamFormOpen(false); }} title="设备管理" tall>
        {(devices.data ?? []).filter((d) => d.deviceType === 'camera').length === 0 ? (
          <Text style={styles.aboutDesc}>暂无摄像头，点下方「添加摄像头」绑定你的设备</Text>
        ) : (
          <View style={{ gap: 10 }}>
            {(devices.data ?? [])
              .filter((d) => d.deviceType === 'camera')
              .map((d) => (
                <View key={d.id} style={styles.mgRow}>
                  <Text style={styles.mgAvaEm}>📷</Text>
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
            <Segmented
              label="设备类型"
              value={devType}
              options={[
                { value: 'camera', label: '📷 摄像头' },
                { value: 'sensor', label: '🌡️ 传感器' },
                { value: 'ac_partner', label: '❄️ 空调' },
              ]}
              onChange={setDevType}
            />
            <Field label="名称" value={camName} onChangeText={setCamName} placeholder={devType === 'camera' ? '如 客厅摄像头' : devType === 'sensor' ? '如 客厅温湿度计' : '如 客厅空调'} />
            <Field
              label={devType === 'camera' ? '播放地址' : '米家设备 did'}
              value={camUrl}
              onChangeText={setCamUrl}
              placeholder={devType === 'camera' ? 'http://IP:1984/api/frame.jpeg?src=流名' : '如 959586686（探针脚本可查）'}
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
          <PrimaryButton label="＋ 添加设备" style={{ marginTop: 14 }} onPress={() => setCamFormOpen(true)} />
        )}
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
        onClose={() => setConfirmDel(null)}
        onConfirm={onDeletePet}
        loading={deleting}
        title="删除宠物"
        message={confirmDel ? `删除「${confirmDel.name}」的全部档案与记录？此操作不可撤销。` : undefined}
      />
    </>
  );
}

function SettingsGroup({
  group,
  onRowPress,
}: {
  group: SettingGroup;
  onRowPress: (row: SettingRow) => void;
}) {
  return (
    <>
      {group.title ? <SectionTitle title={group.title} priority={group.priority} /> : null}
      <Card style={styles.listCard}>
        {group.rows.map((r, i) => (
          <SettingItem key={r.id} row={r} last={i === group.rows.length - 1} onPress={() => onRowPress(r)} />
        ))}
      </Card>
    </>
  );
}

function SettingItem({
  row,
  last,
  onPress,
}: {
  row: SettingRow;
  last: boolean;
  onPress: () => void;
}) {
  return (
    <TouchableOpacity
      style={[styles.listRow, !last && styles.listRowBorder]}
      activeOpacity={0.6}
      onPress={onPress}
    >
      <View style={styles.listIc}>
        <Icon name={row.icon} size={18} color={colors.brandDeep} />
      </View>
      <Text style={styles.listLabel}>{row.label}</Text>
      {row.value ? <Text style={styles.listVal}>{row.value}</Text> : null}
      <View style={styles.chev}>
        <Icon name="chevron-right" size={16} color={colors.ink3} strokeWidth={2} />
      </View>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  meHead: { flexDirection: 'row', gap: 14, alignItems: 'center' },
  meAva: {
    width: 54,
    height: 54,
    borderRadius: 27,
    backgroundColor: colors.brand,
    alignItems: 'center',
    justifyContent: 'center',
  },
  meName: { fontSize: 17, fontWeight: '800', color: colors.ink },
  meSub: { fontSize: 12, color: colors.ink3, marginTop: 4 },
  meLoginLink: { fontSize: 13, fontWeight: '700', color: colors.brandDeep },
  meLogout: { fontSize: 13, fontWeight: '700', color: colors.danger },

  petsRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 18 },
  petItem: { alignItems: 'center' },
  petCircle: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: colors.brandSoft,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 5,
    borderWidth: 2,
    borderColor: 'transparent',
  },
  petCircleOn: { borderColor: colors.brand },
  petCircleAdd: { backgroundColor: colors.bg },
  petAva: { fontSize: 26 },
  petItemName: { fontSize: 12, color: colors.ink2 },
  petItemNameOn: { color: colors.brandDeep, fontWeight: '700' },
  petItemAdd: { fontSize: 12, color: colors.ink3 },

  listCard: { paddingVertical: 4, paddingHorizontal: 14 },
  listCardFlat: {
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingHorizontal: 14,
  },
  listRow: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 13 },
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
  contactEm: { fontSize: 18 },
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
  aboutLogoEm: { fontSize: 40 },
  aboutName: { fontSize: 20, fontWeight: '800', color: colors.ink },
  aboutVer: { fontSize: 12, color: colors.ink3, marginTop: 2 },
  soonBadge: { alignSelf: 'flex-start', backgroundColor: '#FFF1EA', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 4, marginTop: 12 },
  soonText: { fontSize: 12, fontWeight: '700', color: '#E8622A' },
  aboutDesc: { fontSize: 13, color: colors.ink2, marginTop: 12, lineHeight: 20, textAlign: 'center' },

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
  mgAvaEm: { fontSize: 24 },
  mgName: { fontSize: 14, fontWeight: '700', color: colors.ink },
  mgMeta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  mgBtn: { paddingHorizontal: 6, paddingVertical: 3 },
  mgBtnText: { fontSize: 13, fontWeight: '700', color: colors.brandDeep },
});
