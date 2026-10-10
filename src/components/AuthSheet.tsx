/**
 * 邮箱登录 / 注册 / 找回密码，装在 Sheet 里。
 * 只依赖 useAuth，不碰 store。视觉与 PetForm 一致（Segmented 切模式 + Field + 底部主按钮）。
 * 注册/找回密码带邮箱验证码（60s 发送冷却倒计时）；mock 模式免验证码。
 */
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { isRemote } from '../api/client';
import { DEMO_ACCOUNT } from '../api/authToken';
import { useAuth } from '../context/AuthContext';
import { colors, radius } from '../theme';
import { Field, PrimaryButton, Segmented } from './Form';
import { Sheet } from './Sheet';
import { useToast } from './Toast';

type Mode = 'login' | 'register' | 'forgot';

/** 宽松校验：含 @ 且两侧非空。后端同样只查「@ in email」。 */
const EMAIL_RE = /^[^\s@]+@[^\s@]+$/;

export function AuthSheet({
  visible,
  onClose,
  onSuccess,
}: {
  visible: boolean;
  onClose: () => void;
  /** 登录/注册/重置成功后回调（AuthGate 借此直接进入主界面）。 */
  onSuccess?: () => void;
}) {
  const { login, register, sendEmailCode, resetPassword } = useAuth();
  const toast = useToast();

  const [mode, setMode] = useState<Mode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [countdown, setCountdown] = useState(0);

  // 重新打开时清掉上次的错误；输入保留，便于只改密码就重试
  useEffect(() => {
    if (visible) setError(null);
  }, [visible]);

  // 发送冷却倒计时
  useEffect(() => {
    if (countdown <= 0) return;
    const t = setTimeout(() => setCountdown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [countdown]);

  function switchMode(next: Mode) {
    setMode(next);
    setError(null);
  }

  async function onSendCode() {
    const mail = email.trim().toLowerCase();
    if (!EMAIL_RE.test(mail)) {
      setError('请先填写正确的邮箱');
      return;
    }
    if (countdown > 0) return;
    setError(null);
    try {
      await sendEmailCode({ email: mail, scene: mode === 'forgot' ? 'reset' : 'register' });
      setCountdown(60);
      toast('验证码已发送，请查收邮箱', 'check');
    } catch (e) {
      setError(e instanceof Error ? e.message : '发送失败，请稍后重试');
    }
  }

  async function onSubmit() {
    setError(null);
    const mail = email.trim().toLowerCase();
    if (!EMAIL_RE.test(mail)) {
      setError('请输入正确的邮箱');
      return;
    }
    if (password.length < 6) {
      setError(mode === 'forgot' ? '新密码至少 6 位' : '密码至少 6 位');
      return;
    }
    if (isRemote() && mode !== 'login' && !code.trim()) {
      setError('请输入邮箱验证码');
      return;
    }
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login({ email: mail, password });
        toast('欢迎回来', 'check');
      } else if (mode === 'register') {
        await register({ email: mail, password, name: name.trim() || undefined, code: code.trim() || undefined });
        toast('注册成功', 'check');
      } else {
        await resetPassword({ email: mail, code: code.trim(), newPassword: password });
        toast('密码已重置', 'check');
      }
      onSuccess?.();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : '操作失败，请重试');
    } finally {
      setSubmitting(false);
    }
  }

  const needCode = isRemote() && mode !== 'login';
  const title = mode === 'login' ? '邮箱登录' : mode === 'register' ? '注册账号' : '找回密码';

  return (
    <Sheet visible={visible} onClose={onClose} title={title}>
      <Segmented<Mode>
        value={mode}
        options={[
          { value: 'login', label: '登录' },
          { value: 'register', label: '注册' },
        ]}
        onChange={switchMode}
      />
      <Field
        label="邮箱"
        value={email}
        onChangeText={setEmail}
        placeholder="you@example.com"
        keyboardType="email-address"
        autoCapitalize="none"
        autoCorrect={false}
        textContentType="emailAddress"
        autoFocus
      />
      <Field
        label={mode === 'forgot' ? '新密码' : '密码'}
        value={password}
        onChangeText={setPassword}
        placeholder="至少 6 位"
        secureTextEntry
        autoCapitalize="none"
        autoCorrect={false}
        textContentType="password"
      />

      {mode === 'register' ? (
        <Field
          label="昵称（选填）"
          value={name}
          onChangeText={setName}
          placeholder="默认取邮箱 @ 前缀"
          textContentType="name"
        />
      ) : null}

      {needCode ? (
        <View style={styles.codeRow}>
          <View style={{ flex: 1 }}>
            <Field
              label="邮箱验证码"
              value={code}
              onChangeText={setCode}
              placeholder="6 位数字"
              keyboardType="number-pad"
            />
          </View>
          <TouchableOpacity
            activeOpacity={0.8}
            style={[styles.sendBtn, countdown > 0 && styles.sendBtnOff]}
            disabled={countdown > 0}
            onPress={onSendCode}
          >
            <Text style={styles.sendBtnText}>{countdown > 0 ? `${countdown}s` : '发送验证码'}</Text>
          </TouchableOpacity>
        </View>
      ) : null}

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <PrimaryButton
        label={mode === 'login' ? '登录' : mode === 'register' ? '注册并登录' : '重置密码'}
        onPress={onSubmit}
        loading={submitting}
      />

      {mode === 'login' ? (
        <TouchableOpacity onPress={() => switchMode('forgot')} hitSlop={8}>
          <Text style={styles.forgot}>忘记密码？</Text>
        </TouchableOpacity>
      ) : (
        <TouchableOpacity onPress={() => switchMode('login')} hitSlop={8}>
          <Text style={styles.forgot}>← 返回登录</Text>
        </TouchableOpacity>
      )}

      {/* 演示模式提示：一键可进，免得现场手输账号 */}
      {!isRemote() ? (
        <View style={styles.demo}>
          <Text style={styles.demoText}>
            演示账号 {DEMO_ACCOUNT.email} / {DEMO_ACCOUNT.password}
          </Text>
        </View>
      ) : null}
    </Sheet>
  );
}

const styles = StyleSheet.create({
  error: { color: colors.danger, fontSize: 12 },
  codeRow: { flexDirection: 'row', gap: 8, alignItems: 'flex-end' },
  sendBtn: {
    backgroundColor: colors.brandSoft,
    borderRadius: radius.pill,
    paddingHorizontal: 14,
    paddingVertical: 13,
  },
  sendBtnOff: { opacity: 0.5 },
  sendBtnText: { fontSize: 12, fontWeight: '700', color: colors.brandDeep },
  forgot: { fontSize: 12, color: colors.brandDeep, textAlign: 'center', paddingVertical: 6, fontWeight: '700' },
  demo: {
    alignItems: 'center',
    paddingTop: 2,
    marginTop: 2,
    backgroundColor: colors.neutralSoft,
    borderRadius: radius.md,
    paddingVertical: 10,
    paddingHorizontal: 12,
  },
  demoText: { fontSize: 11, color: colors.ink2 },
});
