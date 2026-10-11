/**
 * 米家账号绑定弹窗（按用户隔离）。
 *
 * 三态：未绑定（账号+密码）→ 触发短信风控时显示验证码输入框 → 已绑定（设备列表/解绑）。
 * 密码只在提交时用，不落库；token 过期后走「重新登录」（可能再次触发短信）。
 */
import React, { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Sheet } from './Sheet';
import { Field, GhostButton, PrimaryButton, SheetActions } from './Form';
import { Icon } from './Icon';
import { useToast } from './Toast';
import { api } from '../mock/api';
import { MiAccountStatus, MiBindResult, MiDevice } from '../mock/types';
import { colors, radius } from '../theme';

const TYPE_LABEL: Record<string, string> = {
  camera: '摄像头',
  ac_partner: '空调',
  sensor: '传感器',
  purifier: '空气净化器',
};

const TYPE_ICON: Record<string, string> = {
  camera: 'camera',
  ac_partner: 'wind',
  sensor: 'thermometer',
  purifier: 'sparkles',
};

export function MiAccountSheet({
  visible,
  onClose,
  onChanged,
}: {
  visible: boolean;
  onClose: () => void;
  /** 绑定/解绑成功后回调（让外层刷新设备列表与设置行状态） */
  onChanged?: () => void;
}) {
  const toast = useToast();
  const [status, setStatus] = useState<MiAccountStatus | null>(null);
  const [loading, setLoading] = useState(false);

  // 表单态
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  // 待验证（触发短信风控）
  const [challengeId, setChallengeId] = useState<string | null>(null);
  const [otpMethod, setOtpMethod] = useState<string>('手机短信');
  const [relogin, setRelogin] = useState(false);

  const load = useCallback(async () => {
    try {
      const s = await api.getMiAccount();
      setStatus(s);
    } catch (e) {
      // 拉取失败按未绑定处理，避免弹窗空白
      setStatus({ bound: false, status: 'unbound', miUsername: '', devices: [] });
    }
  }, []);

  useEffect(() => {
    if (visible) {
      void load();
      setChallengeId(null);
      setCode('');
      setPassword('');
      setRelogin(false);
    }
  }, [visible, load]);

  function resetToForm() {
    setChallengeId(null);
    setCode('');
    setPassword('');
    setRelogin(false);
  }

  function handleBindResult(r: MiBindResult) {
    if (r.status === 'need_otp') {
      setChallengeId(r.challengeId ?? null);
      setOtpMethod(r.method ?? '手机短信');
      toast(`已触发小米风控：验证码已发送至${r.method ?? '手机短信'}`, 'bell');
      return;
    }
    if (r.status === 'ok') {
      setChallengeId(null);
      setPassword('');
      setCode('');
      setRelogin(false);
      toast('米家账号绑定成功', 'check');
      void load();
      onChanged?.();
      return;
    }
    toast(r.error || '操作失败，请重试');
  }

  async function onBind() {
    if (!username.trim() || !password) {
      toast('请填写小米账号和密码');
      return;
    }
    setLoading(true);
    try {
      handleBindResult(await api.bindMiAccount(username.trim(), password));
    } catch (e) {
      toast(e instanceof Error ? e.message : '登录失败，请重试');
    } finally {
      setLoading(false);
    }
  }

  async function onVerify() {
    if (!challengeId || !code.trim()) {
      toast('请填写验证码');
      return;
    }
    setLoading(true);
    try {
      handleBindResult(await api.verifyMiOtp(challengeId, code.trim()));
    } catch (e) {
      toast(e instanceof Error ? e.message : '验证失败，请重试');
    } finally {
      setLoading(false);
    }
  }

  async function onRelogin() {
    if (!password) {
      toast('请填写密码');
      return;
    }
    setLoading(true);
    try {
      const r = await api.reloginMiAccount(password);
      // 重新登录也可能触发风控
      if (r.status === 'need_otp') {
        setChallengeId(r.challengeId ?? null);
        setOtpMethod(r.method ?? '手机短信');
        toast(`已触发小米风控：验证码已发送至${r.method ?? '手机短信'}`, 'bell');
      } else {
        handleBindResult(r);
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : '登录失败，请重试');
    } finally {
      setLoading(false);
    }
  }

  async function onUnbind() {
    setLoading(true);
    try {
      await api.unbindMiAccount();
      toast('已解绑米家账号', 'check');
      resetToForm();
      await load();
      onChanged?.();
    } catch (e) {
      toast(e instanceof Error ? e.message : '解绑失败，请重试');
    } finally {
      setLoading(false);
    }
  }

  const bound = status?.bound === true;

  return (
    <Sheet visible={visible} onClose={onClose} title="米家账号" tall scroll>
      {/* 顶部说明 */}
      <Text style={styles.hint}>
        绑定你的小米账号后，PetLog 才能读取并控制你家的空调 / 空气净化器等米家设备。
        {'\n'}密码仅用于本次登录，不会保存在服务器。
      </Text>

      {/* ---- 待验证：填写短信验证码 ---- */}
      {challengeId ? (
        <View style={styles.block}>
          <View style={styles.otpHead}>
            <Icon name="bell" size={18} color={colors.brandDeep} strokeWidth={1.9} />
            <Text style={styles.otpTitle}>需要{otpMethod}验证</Text>
          </View>
          <Text style={styles.otpDesc}>
            小米风控已向你的{otpMethod}发送验证码，请查收后填在下方。
          </Text>
          <Field
            label="验证码"
            value={code}
            onChangeText={setCode}
            placeholder="6 位数字验证码"
            keyboardType="number-pad"
            autoFocus
          />
          <SheetActions>
            <GhostButton label="重新登录" onPress={resetToForm} />
            <PrimaryButton label="提交验证码" onPress={onVerify} loading={loading} />
          </SheetActions>
        </View>
      ) : bound ? (
        /* ---- 已绑定 ---- */
        <View style={styles.block}>
          <View style={styles.boundRow}>
            <View style={styles.boundIcon}>
              <Icon name="home" size={18} color={colors.brandDeep} strokeWidth={1.9} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.boundName}>{status?.miUsername || '已绑定'}</Text>
              <Text style={styles.boundMeta}>
                {status?.boundAt ? `绑定于 ${String(status.boundAt).slice(0, 10)}` : '状态正常'}
              </Text>
            </View>
          </View>

          <Text style={styles.sectionTitle}>已识别设备</Text>
          {(status?.devices ?? []).length === 0 ? (
            <Text style={styles.empty}>账号下暂无可识别的米家设备</Text>
          ) : (
            (status?.devices ?? []).map((d) => (
              <DeviceRow key={d.did} device={d} />
            ))
          )}

          <SheetActions>
            <GhostButton
              label="重新登录"
              onPress={() => {
                setRelogin(true);
                setPassword('');
              }}
            />
            <GhostButton label="解绑" tone="danger" onPress={onUnbind} />
          </SheetActions>

          {relogin ? (
            <View style={styles.reloginBox}>
              <Text style={styles.sectionTitle}>重新登录</Text>
              <Field
                label="密码"
                value={password}
                onChangeText={setPassword}
                placeholder="小米账号密码"
                secureTextEntry
                autoCapitalize="none"
                autoCorrect={false}
              />
              <PrimaryButton
                label={loading ? '处理中…' : '确认登录'}
                onPress={onRelogin}
                loading={loading}
                style={{ marginTop: 10 }}
              />
            </View>
          ) : null}
        </View>
      ) : (
        /* ---- 未绑定 / 已过期：登录表单 ---- */
        <View style={styles.block}>
          {status?.status === 'expired' ? (
            <Text style={styles.warn}>登录已过期，请重新输入密码</Text>
          ) : null}
          <Field
            label="小米账号"
            value={username}
            onChangeText={setUsername}
            placeholder="手机号 / 邮箱"
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="email-address"
          />
          <Field
            label="密码"
            value={password}
            onChangeText={setPassword}
            placeholder="小米账号密码"
            secureTextEntry
            autoCapitalize="none"
            autoCorrect={false}
          />
          <PrimaryButton
            label={loading ? '登录中…' : '登录米家账号'}
            onPress={onBind}
            loading={loading}
            style={{ marginTop: 12 }}
          />
          <Text style={styles.footNote}>
            登录时若触发小米风控，我们会给你一个验证码输入框；密码不会保存在服务器。
          </Text>
        </View>
      )}
    </Sheet>
  );
}

function DeviceRow({ device }: { device: MiDevice }) {
  return (
    <View style={styles.devRow}>
      <View style={styles.devIcon}>
        <Icon
          name={(device.deviceType && TYPE_ICON[device.deviceType]) || 'settings'}
          size={16}
          color={colors.brandDeep}
          strokeWidth={1.9}
        />
      </View>
      <View style={{ flex: 1 }}>
        <Text style={styles.devName}>{device.name || device.did}</Text>
        <Text style={styles.devMeta}>
          {device.deviceType ? TYPE_LABEL[device.deviceType] : '未识别'} · {device.model || '—'}
        </Text>
      </View>
      {device.bound ? (
        <View style={styles.badge}>
          <Text style={styles.badgeText}>已绑定</Text>
        </View>
      ) : (
        <Text style={styles.devMeta}>未绑定</Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  hint: { fontSize: 12, color: colors.ink3, lineHeight: 18, marginBottom: 14 },
  block: { gap: 10 },
  otpHead: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  otpTitle: { fontSize: 15, fontWeight: '800', color: colors.ink },
  otpDesc: { fontSize: 12, color: colors.ink3, lineHeight: 18 },
  boundRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: colors.brandTint,
    borderRadius: radius.md,
    padding: 12,
  },
  boundIcon: {
    width: 34,
    height: 34,
    borderRadius: 17,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  boundName: { fontSize: 14, fontWeight: '800', color: colors.ink },
  boundMeta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  sectionTitle: { fontSize: 13, fontWeight: '800', color: colors.ink, marginTop: 6 },
  empty: { fontSize: 12, color: colors.ink3, paddingVertical: 8 },
  devRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingVertical: 9,
    borderBottomWidth: 1,
    borderBottomColor: colors.line,
  },
  devIcon: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: colors.brandSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  devName: { fontSize: 13, fontWeight: '700', color: colors.ink },
  devMeta: { fontSize: 11, color: colors.ink3 },
  badge: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.pill,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  badgeText: { fontSize: 10, fontWeight: '700', color: colors.brandDeep },
  reloginBox: { marginTop: 12, gap: 10 },
  warn: {
    fontSize: 12,
    color: colors.brandDeep,
    backgroundColor: colors.brandSoft,
    borderRadius: radius.sm,
    paddingHorizontal: 10,
    paddingVertical: 8,
    lineHeight: 18,
  },
  footNote: { fontSize: 11, color: colors.ink3, lineHeight: 17, marginTop: 10 },
});
