/**
 * 设计变量：从原型 index.html 的 CSS :root 变量迁移而来。
 * 颜色 / 圆角 / 阴影集中管理，改一处全局生效。
 */
import { Platform, ViewStyle } from 'react-native';

export const colors = {
  brand: '#FF7A45',
  brandSoft: '#FFF1EA',
  brandDeep: '#E8622A',
  brandLight: '#FF9E6D',
  accent: '#2BB6A3',
  accentSoft: '#E5F6F3',
  accentLight: '#5FD4C4',
  ink: '#1F2430',
  ink2: '#5A6172',
  ink3: '#98A0B0',
  neutralSoft: '#EFF1F5',
  line: '#ECEEF3',
  bg: '#F5F6F8',
  card: '#FFFFFF',
  warn: '#F5A524',
  warnSoft: '#FFF6E5',
  warnBorder: '#FCE3B0',
  danger: '#F04438',
  dangerSoft: '#FEECEB',
  dangerBorder: '#F8C9C5',
  ok: '#2BB6A3',
  indigo: '#5B67E8',
  indigoSoft: '#EEF0FF',
  indigoBorder: '#DDE1FF',
};

export const radius = {
  lg: 18,
  md: 12,
  pill: 999,
};

export const spacing = {
  screenH: 16,
  cardPad: 16,
  gap: 14,
};

/** 卡片阴影：iOS 用 shadow*，Android 用 elevation，Web 用 boxShadow。 */
export const shadow: ViewStyle =
  Platform.select({
    ios: {
      shadowColor: '#1F2430',
      shadowOffset: { width: 0, height: 6 },
      shadowOpacity: 0.06,
      shadowRadius: 12,
    },
    android: { elevation: 3 },
    default: {
      boxShadow: '0 6px 24px rgba(31,36,48,.06)',
    },
  }) ?? {};

export const shadowLg: ViewStyle =
  Platform.select({
    ios: {
      shadowColor: '#1F2430',
      shadowOffset: { width: 0, height: 12 },
      shadowOpacity: 0.12,
      shadowRadius: 20,
    },
    android: { elevation: 8 },
    default: {
      boxShadow: '0 12px 40px rgba(31,36,48,.12)',
    },
  }) ?? {};

export const font = Platform.select({
  ios: 'System',
  android: 'sans-serif',
  default: 'system-ui',
});
