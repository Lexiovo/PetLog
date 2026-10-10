/**
 * 登录引导门：冷启动永远先展示欢迎页（大留白 + 居中品牌 + 柔光 + 底部主按钮）。
 * 顺序：Auth 水合中 → 轻量加载；欢迎页（有会话一键进入 / 无会话弹登录）→ children。
 * 挂在 AuthProvider 之内、PetProvider 之外（登录后才拉宠物列表，时序正确）。
 */
import React, { useEffect, useState } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useAuth } from '../context/AuthContext';
import { colors, radius, shadow } from '../theme';
import { AuthSheet } from './AuthSheet';
import { Icon, IconName } from './Icon';
import { CatMark, DoodleCat, HandNote, Squiggle } from './Deco';

/** 三大卖点 = 三个业务子模块：看护（看·懂·控）/ 每日 Vlog（AI 生成）/ 健康档案（分析 + 云端一体）。 */
const FEATURES: { icon: IconName; label: string }[] = [
  { icon: 'camera', label: '智能看护' },
  { icon: 'playCircle', label: '每日 Vlog' },
  { icon: 'stethoscope', label: '健康档案' },
];

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth();
  const insets = useSafeAreaInsets();
  /** 冷启动先过欢迎页才进主界面；中途登出（user 变空）同样回落欢迎页。 */
  const [entered, setEntered] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  // 首启隐私确认：同意后本地记住，下次直接欢迎页
  const [privacyOk, setPrivacyOk] = useState<boolean | null>(null);
  const [showPolicy, setShowPolicy] = useState<'privacy' | 'terms' | null>(null);

  useEffect(() => {
    AsyncStorage.getItem('petlog:privacyOk')
      .then((v) => setPrivacyOk(v === '1'))
      .catch(() => setPrivacyOk(true)); // 读取失败不阻塞进入
  }, []);

  function agreePrivacy() {
    setPrivacyOk(true);
    AsyncStorage.setItem('petlog:privacyOk', '1').catch(() => undefined);
  }

  if (!ready) {
    return (
      <View style={styles.center}>
        <View style={[styles.logoWrap, styles.logoSm]}>
          <CatMark size={38} color={colors.ink} />
        </View>
        <Text style={styles.loadingText}>PetLog</Text>
        <Squiggle width={52} height={8} variant="swoosh" color={colors.ink3} strokeWidth={1.8} />
      </View>
    );
  }

  if (!entered || !user) {
    return (
      <View style={styles.page}>
        {/* 顶部柔光装饰 */}
        <View style={styles.glowTop} />
        <View style={styles.glowBottom} />

        <View style={styles.hero}>
          <View style={styles.logoWrap}>
            <CatMark size={58} color={colors.ink} />
          </View>
          <Text style={styles.brand}>PetLog</Text>

          <View style={styles.divider} />
          <Text style={styles.slogan}>爪迹</Text>
          <Text style={styles.subSlogan}>
            {'AI 驱动宠物全生命周期管理，\n一站式连接看护、健康与设备。'}
          </Text>

          <View style={styles.featureRow}>
            {FEATURES.map((f) => (
              <View key={f.label} style={styles.feature}>
                <View style={styles.featureIcon}>
                  <Icon name={f.icon} size={23} color={colors.brandDeep} strokeWidth={1.8} />
                </View>
                <Text style={styles.featureLabel}>{f.label}</Text>
              </View>
            ))}
          </View>

          <View style={styles.heroDeco}>
            <HandNote text={'让每份爱意，\n都有迹可循。'} size={17} color={colors.ink2} underline />
            <DoodleCat variant="sit" width={78} height={62} color={colors.ink} />
          </View>
        </View>

        {/* 底部操作区（激活页节奏：主按钮 + 次入口） */}
        <View style={[styles.bottom, { paddingBottom: Math.max(insets.bottom, 20) + 10 }]}>
          <TouchableOpacity
            activeOpacity={0.9}
            style={styles.primaryBtn}
            onPress={() => (user ? setEntered(true) : setSheetOpen(true))}
          >
            <Text style={styles.primaryText}>{user ? '进入 PetLog' : '开始使用'}</Text>
          </TouchableOpacity>
          <TouchableOpacity activeOpacity={0.7} onPress={() => setSheetOpen(true)}>
            <Text style={styles.secondaryText}>
              {user ? (
                '切换账号'
              ) : (
                <>
                  已有账号？
                  <Text style={styles.secondaryStrong}>登录</Text>
                </>
              )}
            </Text>
          </TouchableOpacity>
          <Text style={styles.footer}>
            {user ? '数据仅自己可见 · 多端同步' : '邮箱注册 · 数据仅自己可见 · 多端同步'}
          </Text>
        </View>

        <AuthSheet
          visible={sheetOpen}
          onClose={() => setSheetOpen(false)}
          onSuccess={() => setEntered(true)}
        />
      </View>
    );
  }

  return <>{children}</>;
}

const styles = StyleSheet.create({
  page: {
    flex: 1,
    backgroundColor: colors.bg,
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
    backgroundColor: colors.brandSoft,
  },
  glowBottom: {
    position: 'absolute',
    bottom: -160,
    alignSelf: 'center',
    width: 420,
    height: 420,
    borderRadius: 210,
    backgroundColor: colors.brandTint,
  },
  center: {
    flex: 1,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  loadingText: { fontSize: 17, fontWeight: '700', color: colors.ink2, marginTop: 18, letterSpacing: 2, marginBottom: 10 },

  hero: { flex: 1, alignItems: 'center', justifyContent: 'center', width: '100%' },
  logoWrap: {
    width: 108,
    height: 108,
    borderRadius: 36,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: colors.line,
    shadowColor: '#5B4636',
    shadowOffset: { width: 0, height: 12 },
    shadowOpacity: 0.1,
    shadowRadius: 28,
    elevation: 6,
  },
  logoSm: { width: 72, height: 72, borderRadius: 24 },
  brand: {
    fontSize: 32,
    fontWeight: '800',
    color: colors.ink,
    marginTop: 22,
    letterSpacing: 1,
  },
  divider: {
    width: 34,
    height: 4,
    borderRadius: 2,
    backgroundColor: colors.brand,
    marginTop: 22,
  },
  slogan: {
    fontSize: 17,
    fontWeight: '700',
    color: colors.ink,
    marginTop: 14,
    letterSpacing: 4,
    textAlign: 'center',
  },
  subSlogan: {
    fontSize: 12,
    color: colors.ink3,
    marginTop: 10,
    lineHeight: 19,
    letterSpacing: 0.5,
    textAlign: 'center',
  },
  featureRow: {
    flexDirection: 'row',
    gap: 18,
    marginTop: 28,
  },
  feature: { alignItems: 'center', width: 82 },
  featureIcon: {
    width: 48,
    height: 48,
    borderRadius: 16,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.line,
    alignItems: 'center',
    justifyContent: 'center',
    ...shadow,
  },
  featureLabel: { fontSize: 11, color: colors.ink2, marginTop: 8, fontWeight: '600' },

  heroDeco: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 10,
    marginTop: 26,
  },

  bottom: { width: '100%', alignItems: 'center', gap: 12 },
  primaryBtn: {
    alignSelf: 'stretch',
    backgroundColor: colors.brand,
    borderRadius: radius.pill,
    paddingVertical: 17,
    alignItems: 'center',
    shadowColor: '#5B4636',
    shadowOffset: { width: 0, height: 10 },
    shadowOpacity: 0.16,
    shadowRadius: 18,
    elevation: 5,
  },
  primaryText: { fontSize: 16, fontWeight: '800', color: '#FFFFFF', letterSpacing: 2 },
  secondaryText: { fontSize: 13, color: colors.ink3, paddingVertical: 4 },
  secondaryStrong: { color: colors.brandDeep, fontWeight: '700' },
  footer: { fontSize: 10, color: colors.ink3, letterSpacing: 1 },
  policyBox: {
    backgroundColor: '#fff',
    borderRadius: radius.lg,
    padding: 18,
    marginTop: 28,
    alignSelf: 'stretch',
    ...shadow,
  },
  policyText: { fontSize: 12, color: colors.ink2, lineHeight: 20 },
  policyDetail: { fontSize: 11, color: colors.ink3, lineHeight: 19, marginTop: 10 },
  policyLinks: { flexDirection: 'row', gap: 14, marginTop: 12 },
  policyLink: { fontSize: 13, color: colors.brandDeep, fontWeight: '700' },
});
