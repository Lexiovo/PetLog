/**
 * 邮箱登录 / 注册，装在 Sheet 里。
 * 只依赖 useAuth，不碰 store。视觉与 PetForm 一致（Segmented 切模式 + Field + 底部主按钮）。
 */
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { isRemote } from '../api/client';
import { DEMO_ACCOUNT } from '../api/authToken';
import { useAuth } from '../context/AuthContext';
import { colors } from '../theme';
import { Field, PrimaryButton, Segmented } from './Form';
import { Sheet } from './Sheet';
import { useToast } from './Toast';

type Mode = 'login' | 'register';

/** 宽松校验：含 @ 且两侧非空。后端同样只查「@ in email」。 */
const EMAIL_RE = /^[^\s@]+@[^\s@]+$/;

export function AuthSheet({ visible, onClose }: { visible: boolean; onClose: () => void }) {
  const { login, register } = useAuth();
  const toast = useToast();

  const [mode, setMode] = useState<Mode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // 重新打开时清掉上次的错误；输入保留，便于只改密码就重试
  useEffect(() => {
    if (visible) setError(null);
  }, [visible]);

  function switchMode(next: Mode) {
    setMode(next);
    setError(null);
  }

  async function onSubmit() {
    setError(null);
    const mail = email.trim().toLowerCase();
    if (!EMAIL_RE.test(mail)) {
      setError('请输入正确的邮箱');
      return;
    }
    if (password.length < 6) {
      setError('密码至少 6 位');
      return;
    }
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login({ email: mail, password });
        toast('欢迎回来', 'check');
      } else {
        await register({ email: mail, password, name: name.trim() || undefined });
        toast('注册成功', 'check');
      }
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : '操作失败，请重试');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Sheet visible={visible} onClose={onClose} title={mode === 'login' ? '邮箱登录' : '注册账号'}>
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
        label="密码"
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

      {error ? <Text style={styles.error}>{error}</Text> : null}

      <PrimaryButton
        label={mode === 'login' ? '登录' : '注册并登录'}
        onPress={onSubmit}
        loading={submitting}
      />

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
  demo: { alignItems: 'center', paddingTop: 2 },
  demoText: { fontSize: 11, color: colors.ink3 },
});
