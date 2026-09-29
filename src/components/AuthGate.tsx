/**
 * 登录引导门：未登录时展示手机激活风格欢迎页（大留白 + 居中品牌 + 底部主按钮）。
 * 顺序：Auth 水合中 → 轻量加载；未登录 → 欢迎页（点按钮弹登录）；已登录 → children。
 * 挂在 AuthProvider 之内、PetProvider 之外（登录后才拉宠物列表，时序正确）。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useAuth } from '../context/AuthContext';
import { colors, radius, shadow } from '../theme';
import { AuthSheet } from './AuthSheet';

const FEATURES = [
  { icon: '🩺', label: 'AI 健康分析' },
  { icon: '📹', label: '实时看护' },
  { icon: '📊', label: '云端档案' },
];

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const insets = useSafeAreaInsets();
  const [sheetOpen, setSheetOpen] = useState(false);

  if (!ready) {
    return (
      <View style={styles.center}>
        <View style={[styles.logoWrap, styles.logoSm]}>
          <Text style={styles.logo}>🐾</Text>
        </View>
        <Text style={styles.loadingText}>PetLog</Text>
      </View>
    );
  }

  if (!user) {
    return (
      <View style={styles.page}>
        {/* 顶部柔光装饰 */}
        <View style={styles.glowTop} />
        <View style={styles.glowBottom} />

        <View style={styles.hero}>
          <View style={styles.logoWrap}>
            <Text style={styles.logoBig}>🐾</Text>
          </View>
          <Text style={styles.brand}>PetLog</Text>
          <Text style={styles.tagline}>AI 原生宠物生态平台</Text>

          <View style={styles.divider} />
          <Text style={styles.slogan}>让爱宠的每一天，都被温柔记录</Text>

          <View style={styles.featureRow}>
            {FEATURES.map((f) => (
              <View key={f.label} style={styles.feature}>
                <View style={styles.featureIcon}>
                  <Text style={styles.featureEm}>{f.icon}</Text>
                </View>
                <Text style={styles.featureLabel}>{f.label}</Text>
              </View>
            ))}
          </View>
        </View>

        {/* 底部操作区（激活页节奏：主按钮 + 次入口） */}
        <View style={[styles.bottom, { paddingBottom: Math.max(insets.bottom, 20) + 10 }]}>
          <TouchableOpacity
            activeOpacity={0.9}
            style={styles.primaryBtn}
            onPress={() => setSheetOpen(true)}
          >
            <Text style={styles.primaryText}>开始使用</Text>
          </TouchableOpacity>
          <TouchableOpacity activeOpacity={0.7} onPress={() => setSheetOpen(true)}>
            <Text style={styles.secondaryText}>已有账号？<Text style={styles.secondaryStrong}>登录</Text></Text>
          </TouchableOpacity>
          <Text style={styles.footer}>邮箱注册 · 数据仅自己可见 · 多端同步</Text>
        </View>

        <AuthSheet visible={sheetOpen} onClose={() => setSheetOpen(false)} />
      </View>
    );
  }

  return <>{children}</>;
}

const styles = StyleSheet.create({
  page: {
    flex: 1,
    backgroundColor: '#FFFBF8',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 32,
  },
  // 柔光装饰：大圆淡色，模拟激活页的朦胧氛围
  glowTop: {
    position: 'absolute',
    top: -120,
    alignSelf: 'center',
    width: 340,
    height: 340,
    borderRadius: 170,
    backgroundColor: '#FFEDE2',
  },
  glowBottom: {
    position: 'absolute',
    bottom: -160,
    alignSelf: 'center',
    width: 420,
    height: 420,
    borderRadius: 210,
    backgroundColor: '#FFF3EA',
  },
  center: {
    flex: 1,
    backgroundColor: '#FFFBF8',
    alignItems: 'center',
    justifyContent: 'center',
  },
  loadingText: { fontSize: 17, fontWeight: '700', color: colors.ink2, marginTop: 18, letterSpacing: 2 },

  hero: { flex: 1, alignItems: 'center', justifyContent: 'center', width: '100%' },
  logoWrap: {
    width: 108,
    height: 108,
    borderRadius: 36,
    backgroundColor: '#fff',
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#E8622A',
    shadowOffset: { width: 0, height: 12 },
    shadowOpacity: 0.18,
    shadowRadius: 28,
    elevation: 6,
  },
  logoSm: { width: 72, height: 72, borderRadius: 24 },
  logo: { fontSize: 34 },
  logoBig: { fontSize: 56 },
  brand: {
    fontSize: 34,
    fontWeight: '800',
    color: colors.ink,
    marginTop: 26,
    letterSpacing: 1,
  },
  tagline: {
    fontSize: 13,
    color: colors.brandDeep,
    fontWeight: '600',
    marginTop: 8,
    letterSpacing: 3,
  },
  divider: {
    width: 36,
    height: 3,
    borderRadius: 2,
    backgroundColor: '#FFD9C7',
    marginTop: 28,
  },
  slogan: { fontSize: 14, color: colors.ink2, marginTop: 20, letterSpacing: 1 },
  featureRow: {
    flexDirection: 'row',
    gap: 18,
    marginTop: 36,
  },
  feature: { alignItems: 'center', width: 82 },
  featureIcon: {
    width: 48,
    height: 48,
    borderRadius: 16,
    backgroundColor: '#fff',
    alignItems: 'center',
    justifyContent: 'center',
    ...shadow,
  },
  featureEm: { fontSize: 22 },
  featureLabel: { fontSize: 11, color: colors.ink2, marginTop: 8, fontWeight: '600' },

  bottom: { width: '100%', alignItems: 'center', gap: 14 },
  primaryBtn: {
    alignSelf: 'stretch',
    backgroundColor: colors.brand,
    borderRadius: radius.lg,
    paddingVertical: 17,
    alignItems: 'center',
    shadowColor: '#E8622A',
    shadowOffset: { width: 0, height: 10 },
    shadowOpacity: 0.28,
    shadowRadius: 18,
    elevation: 5,
  },
  primaryText: { fontSize: 16, fontWeight: '800', color: '#fff', letterSpacing: 2 },
  secondaryText: { fontSize: 13, color: colors.ink3, paddingVertical: 4 },
  secondaryStrong: { color: colors.brandDeep, fontWeight: '700' },
  footer: { fontSize: 10, color: colors.ink3, letterSpacing: 1 },
});
