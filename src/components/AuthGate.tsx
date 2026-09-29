/**
 * 登录引导门：未登录时直接展示欢迎 + 登录弹层，避免各页面空转 loading。
 * 顺序：Auth 水合中 → 欢迎/加载；未登录 → 欢迎页 + 自动弹 AuthSheet；已登录 → children。
 * 挂在 AuthProvider 之内、PetProvider 之外（登录后才拉宠物列表，时序正确）。
 */
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { useAuth } from '../context/AuthContext';
import { colors, radius, shadow } from '../theme';
import { AuthSheet } from './AuthSheet';
import { PrimaryButton } from './Form';

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const [sheetOpen, setSheetOpen] = useState(false);

  // 水合完成且未登录 → 自动弹出登录（关闭后留在欢迎页，可再点开）
  useEffect(() => {
    if (ready && !user) setSheetOpen(true);
    if (user) setSheetOpen(false);
  }, [ready, user]);

  if (!ready) {
    return (
      <View style={styles.center}>
        <Text style={styles.logo}>🐾</Text>
        <Text style={styles.loadingText}>PetLog 加载中…</Text>
      </View>
    );
  }

  if (!user) {
    return (
      <View style={styles.center}>
        <View style={styles.logoCard}>
          <Text style={styles.logoBig}>🐾</Text>
        </View>
        <Text style={styles.title}>PetLog</Text>
        <Text style={styles.subtitle}>AI 原生宠物生态平台</Text>
        <Text style={styles.hint}>登录后查看你家毛孩子的健康档案与看护动态</Text>
        <PrimaryButton
          label="登录 / 注册"
          onPress={() => setSheetOpen(true)}
          style={styles.btn}
        />
        <Text style={styles.footer}>邮箱注册 · 验证码直达 · 数据仅自己可见</Text>

        <AuthSheet visible={sheetOpen} onClose={() => setSheetOpen(false)} />
      </View>
    );
  }

  return <>{children}</>;
}

const styles = StyleSheet.create({
  center: {
    flex: 1,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 32,
  },
  logo: { fontSize: 42, marginBottom: 12 },
  loadingText: { fontSize: 13, color: colors.ink3, marginTop: 4 },
  logoCard: {
    width: 88,
    height: 88,
    borderRadius: 28,
    backgroundColor: '#FFE3D2',
    alignItems: 'center',
    justifyContent: 'center',
    ...shadow,
  },
  logoBig: { fontSize: 46 },
  title: { fontSize: 26, fontWeight: '800', color: colors.ink, marginTop: 16 },
  subtitle: { fontSize: 13, color: colors.brandDeep, fontWeight: '600', marginTop: 6 },
  hint: { fontSize: 12, color: colors.ink3, marginTop: 18, textAlign: 'center', lineHeight: 18 },
  btn: { alignSelf: 'stretch', marginTop: 22 },
  footer: { fontSize: 10, color: colors.ink3, marginTop: 14 },
});
