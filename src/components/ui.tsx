/**
 * 通用 UI 元件，对应原型的 .card / .sec-title / .prio / .chip 等。
 */
import React from 'react';
import { StyleProp, StyleSheet, Text, TouchableOpacity, View, ViewStyle } from 'react-native';
import { colors, radius, shadow } from '../theme';

export function Card({
  children,
  style,
}: {
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  return <View style={[styles.card, style]}>{children}</View>;
}

export function SectionTitle({
  title,
  priority,
  code,
  more,
  onMore,
  style,
}: {
  title: string;
  priority?: 'P0' | 'P1';
  code?: string; // 如 "6.1"
  more?: string;
  onMore?: () => void; // 点击右侧「更多」链接
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View style={[styles.secTitle, style]}>
      <View style={styles.secTitleLeft}>
        <Text style={styles.secTitleText}>{title}</Text>
        {priority ? <PriorityBadge priority={priority} code={code} /> : null}
      </View>
      {more ? (
        onMore ? (
          <TouchableOpacity onPress={onMore} activeOpacity={0.6} hitSlop={8}>
            <Text style={[styles.more, styles.moreLink]}>{more}</Text>
          </TouchableOpacity>
        ) : (
          <Text style={styles.more}>{more}</Text>
        )
      ) : null}
    </View>
  );
}

export function PriorityBadge({
  priority,
  code,
}: {
  priority: 'P0' | 'P1';
  code?: string;
}) {
  const isP0 = priority === 'P0';
  return (
    <View style={[styles.prio, isP0 ? styles.prioP0 : styles.prioP1]}>
      <Text style={[styles.prioText, isP0 ? styles.prioTextP0 : styles.prioTextP1]}>
        {priority}
        {code ? ` ${code}` : ''}
      </Text>
    </View>
  );
}

export function Chip({ label }: { label: string }) {
  return (
    <View style={styles.chip}>
      <Text style={styles.chipText}>{label}</Text>
    </View>
  );
}

/** 骨架块：加载中占位，对应原型的 .ph 渐变条。 */
export function Skeleton({ height = 16, style }: { height?: number; style?: StyleProp<ViewStyle> }) {
  return <View style={[styles.skeleton, { height }, style]} />;
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.card,
    borderRadius: radius.lg,
    padding: 16,
    marginBottom: 14,
    ...shadow,
  },
  secTitle: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: 4,
    marginBottom: 10,
    marginHorizontal: 2,
  },
  secTitleLeft: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  secTitleText: { fontSize: 15, fontWeight: '700', color: colors.ink },
  more: { fontSize: 12, color: colors.ink3 },
  moreLink: { color: colors.brandDeep, fontWeight: '600' },
  prio: { borderRadius: 6, paddingHorizontal: 7, paddingVertical: 2 },
  prioP0: { backgroundColor: colors.brandSoft },
  prioP1: { backgroundColor: colors.neutralSoft },
  prioText: { fontSize: 10, fontWeight: '700' },
  prioTextP0: { color: colors.brandDeep },
  prioTextP1: { color: colors.ink2 },
  chip: {
    backgroundColor: colors.bg,
    borderRadius: radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  chipText: { fontSize: 11, fontWeight: '600', color: colors.ink2 },
  skeleton: { backgroundColor: '#F0F1F4', borderRadius: 10 },
});
