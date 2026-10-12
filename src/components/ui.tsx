/**
 * 通用 UI 元素：米白卡片 / 编辑风章节标题 / 胶囊标签 / 骨架块。
 * 色板只有米白 + 白 + 陶土红（见 theme.ts）。
 */
import React from 'react';
import { StyleProp, StyleSheet, Text, TouchableOpacity, View, ViewStyle } from 'react-native';
import { colors, radius, shadow } from '../theme';
import { Squiggle } from './Deco';

export function Card({
  children,
  style,
  tone = 'paper',
}: {
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  /** paper=白卡片 / sand=米白底 / peach=陶土淡底 */
  tone?: 'paper' | 'sand' | 'peach';
}) {
  return <View style={[styles.card, TONES[tone], style]}>{children}</View>;
}

const TONES: Record<string, ViewStyle> = {
  paper: { backgroundColor: colors.card },
  sand: { backgroundColor: colors.neutralSoft },
  peach: { backgroundColor: colors.brandTint },
};

export function SectionTitle({
  title,
  more,
  onMore,
  doodle,
  style,
}: {
  title: string;
  more?: string;
  onMore?: () => void; // 点击右侧「更多」链接
  /** 标题旁的手绘波浪短线（参考图里章节标题旁那道笔触）。 */
  doodle?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View style={[styles.secTitle, style]}>
      <View style={styles.secTitleLeft}>
        <Text style={styles.secTitleText}>{title}</Text>
        {doodle ? (
          <Squiggle width={38} height={7} variant="wave" color={colors.ink3} strokeWidth={1.6} />
        ) : null}
      </View>
      {more ? (
        onMore ? (
          <TouchableOpacity onPress={onMore} activeOpacity={0.6} hitSlop={8}>
            <Text style={[styles.more, styles.moreLink]}>{more} ›</Text>
          </TouchableOpacity>
        ) : (
          <Text style={styles.more}>{more}</Text>
        )
      ) : null}
    </View>
  );
}

export function Chip({ label, tone = 'sand' }: { label: string; tone?: 'sand' | 'peach' | 'plain' }) {
  return (
    <View style={[styles.chip, CHIP_TONES[tone]]}>
      <Text style={[styles.chipText, tone === 'peach' && { color: colors.brandDeep }]}>{label}</Text>
    </View>
  );
}

/** 小开关：与看护页设备开关同款视觉，供设置行内联使用。 */
export function Toggle({
  value,
  onChange,
  disabled = false,
}: {
  value: boolean;
  onChange: (v: boolean) => void;
  /** 禁用时置灰且不可点（如「未配置飞书 Webhook」时的推送开关）。 */
  disabled?: boolean;
}) {
  return (
    <TouchableOpacity
      activeOpacity={0.8}
      onPress={() => !disabled && onChange(!value)}
      hitSlop={8}
      disabled={disabled}
    >
      <View
        style={[
          styles.toggle,
          value ? styles.toggleOn : styles.toggleOff,
          disabled && styles.toggleDisabled,
        ]}
      >
        <View style={[styles.knob, value ? styles.knobOn : styles.knobOff]} />
      </View>
    </TouchableOpacity>
  );
}

const CHIP_TONES: Record<string, ViewStyle> = {
  sand: { backgroundColor: colors.neutralSoft },
  peach: { backgroundColor: colors.brandSoft },
  plain: { backgroundColor: 'transparent', borderWidth: 1, borderColor: colors.line },
};

/** 骨架块：加载中占位。 */
export function Skeleton({ height = 16, style }: { height?: number; style?: StyleProp<ViewStyle> }) {
  return <View style={[styles.skeleton, { height }, style]} />;
}

const styles = StyleSheet.create({
  card: {
    borderRadius: radius.lg,
    padding: 16,
    marginBottom: 12,
    ...shadow,
  },
  // 章节标题贴着上一块内容，把「模块顶部空缺」收窄
  secTitle: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 4,
    marginBottom: 10,
    marginHorizontal: 2,
  },
  secTitleLeft: { flexDirection: 'row', alignItems: 'center', gap: 8, flexShrink: 1 },
  secTitleText: { fontSize: 18, fontWeight: '800', color: colors.ink, letterSpacing: -0.2 },
  more: { fontSize: 13, color: colors.ink3 },
  moreLink: { color: colors.brandDeep, fontWeight: '700' },
  chip: {
    borderRadius: radius.pill,
    paddingHorizontal: 11,
    paddingVertical: 5,
  },
  chipText: { fontSize: 11, fontWeight: '700', color: colors.ink2 },
  toggle: {
    width: 42,
    height: 24,
    borderRadius: 12,
    justifyContent: 'center',
    paddingHorizontal: 2,
  },
  toggleOn: { backgroundColor: colors.brand },
  toggleDisabled: { opacity: 0.4 },
  toggleOff: { backgroundColor: colors.ink3 },
  knob: { width: 20, height: 20, borderRadius: 10, backgroundColor: colors.card },
  knobOn: { alignSelf: 'flex-end' },
  knobOff: { alignSelf: 'flex-start' },
  skeleton: { backgroundColor: colors.neutralSoft, borderRadius: 10 },
});
