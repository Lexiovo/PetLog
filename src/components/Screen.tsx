/**
 * 屏幕外壳：编辑风大标题页头 + 可滚动内容区。
 * 页头带手写便签与涂鸦下划线，对齐参考图的排版气质。
 */
import React from 'react';
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, fontSerif, radius } from '../theme';
import { Icon, IconName } from './Icon';
import { DoodleCat, HandNote, Squiggle } from './Deco';

export function TitleHeader({
  title,
  sub,
  action,
  actionLabel,
  onAction,
  brand,
  note,
  deco,
  mark,
  serif,
}: {
  title: string;
  sub?: string;
  action?: IconName | (string & {}); // 右侧动作图标(具名或 emoji 字形)
  /** 有则动作渲染成「图标 + 文字」胶囊（参考图的「一键导出」）。 */
  actionLabel?: string;
  onAction?: () => void; // 点击动作图标的回调
  brand?: boolean;
  /** 右上角手写便签（参考图里的那句短文案）。 */
  note?: string;
  /** 右上角改放一只小猫涂鸦（比手写便签矮，不会把页头撑出大留白）。 */
  deco?: boolean;
  /** 标题下方的装饰笔触。 */
  mark?: 'bar' | 'squiggle' | 'none';
  /** 编辑风衬线大标题（参考图「档案」页）。 */
  serif?: boolean;
}) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.appbar, brand && styles.brandbar, { paddingTop: insets.top + 10 }]}>
      <View style={styles.row}>
        <View style={styles.left}>
          <Text style={[styles.title, serif && styles.titleSerif]}>{title}</Text>
          {mark === 'bar' ? <View style={styles.bar} /> : null}
          {mark === 'squiggle' ? (
            <Squiggle width={64} height={9} variant="swoosh" color={colors.ink} strokeWidth={1.9} />
          ) : null}
          {sub ? <Text style={styles.sub}>{sub}</Text> : null}
        </View>
        <View style={styles.right}>
          {deco ? (
            <DoodleCat variant="peek" width={58} height={36} color={colors.ink3} strokeWidth={1.8} />
          ) : note ? (
            <HandNote text={note} align="right" size={13} color={colors.ink2} />
          ) : null}
          {action && actionLabel ? (
            <TouchableOpacity style={styles.pillBtn} activeOpacity={0.7} onPress={onAction} disabled={!onAction}>
              <Icon name={action} size={16} color={colors.ink} strokeWidth={1.9} />
              <Text style={styles.pillBtnText}>{actionLabel}</Text>
            </TouchableOpacity>
          ) : action ? (
            <TouchableOpacity style={styles.iconbtn} activeOpacity={0.7} onPress={onAction} disabled={!onAction}>
              <Icon name={action} size={20} color={colors.ink} strokeWidth={1.8} />
            </TouchableOpacity>
          ) : null}
        </View>
      </View>
    </View>
  );
}

export function ScreenBody({ children }: { children: React.ReactNode }) {
  return (
    <ScrollView
      style={styles.screen}
      contentContainerStyle={styles.content}
      showsVerticalScrollIndicator={false}
    >
      {children}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  appbar: {
    backgroundColor: colors.bg,
    paddingHorizontal: 20,
    paddingTop: 8,
    paddingBottom: 10,
  },
  brandbar: { backgroundColor: colors.brandTint },
  row: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 },
  left: { flexShrink: 1 },
  right: { alignItems: 'flex-end', gap: 10, paddingTop: 4 },
  title: { fontSize: 30, fontWeight: '800', color: colors.ink, letterSpacing: -0.6 },
  titleSerif: {
    fontFamily: fontSerif,
    fontSize: 31,
    fontWeight: '700',
    letterSpacing: -0.3,
  },
  bar: {
    width: 24,
    height: 3,
    borderRadius: 2,
    backgroundColor: colors.brand,
    marginTop: 7,
    marginBottom: 3,
  },
  sub: { fontSize: 14, color: colors.ink2, marginTop: 8, lineHeight: 20 },
  iconbtn: {
    width: 42,
    height: 42,
    borderRadius: radius.pill,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.line,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pillBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    height: 42,
    paddingHorizontal: 16,
    borderRadius: radius.pill,
    backgroundColor: colors.card,
    borderWidth: 1,
    borderColor: colors.line,
  },
  pillBtnText: { fontSize: 13, fontWeight: '700', color: colors.ink },
  screen: { flex: 1, backgroundColor: colors.bg },
  content: { padding: 18, paddingTop: 2, paddingBottom: 28 },
});
