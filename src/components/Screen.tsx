/**
 * 屏幕外壳：顶部标题头 + 可滚动内容区，对应原型的 .appbar + .screen。
 */
import React from 'react';
import { ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors } from '../theme';
import { Icon, IconName } from './Icon';

export function TitleHeader({
  title,
  sub,
  action,
  onAction,
  brand,
}: {
  title: string;
  sub?: string;
  action?: IconName | (string & {}); // 右侧动作图标(具名或 emoji 字形)
  onAction?: () => void; // 点击动作图标的回调
  brand?: boolean;
}) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.appbar, brand && styles.brandbar, { paddingTop: insets.top + 8 }]}>
      <View style={styles.row}>
        <View>
          <Text style={styles.title}>{title}</Text>
          {sub ? <Text style={styles.sub}>{sub}</Text> : null}
        </View>
        {action ? (
          <TouchableOpacity style={styles.iconbtn} activeOpacity={0.7} onPress={onAction} disabled={!onAction}>
            <Icon name={action} size={19} color={colors.ink2} />
          </TouchableOpacity>
        ) : null}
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
    backgroundColor: colors.card,
    paddingHorizontal: 18,
    paddingTop: 6,
    paddingBottom: 12,
    borderBottomWidth: 1,
    borderBottomColor: colors.line,
  },
  brandbar: { backgroundColor: colors.brandSoft },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  title: { fontSize: 20, fontWeight: '800', color: colors.ink },
  sub: { fontSize: 12, color: colors.ink3, marginTop: 2 },
  iconbtn: {
    width: 38,
    height: 38,
    borderRadius: 12,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  screen: { flex: 1, backgroundColor: colors.bg },
  content: { padding: 16, paddingBottom: 28 },
});
