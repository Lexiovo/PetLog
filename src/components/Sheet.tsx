/**
 * 通用底部弹窗：Modal 透明 + Pressable 背板(点空白关闭)，内容区可滚动。
 * 抽自 PetSwitchHeader 的弹窗模式，供各模块的详情 / 表单 / 动作单复用。
 * 用 animationType="fade"(RNW 的 slide 有毛病)；点内容不冒泡到背板。
 */
import React from 'react';
import {
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { colors, radius, shadowLg } from '../theme';
import { Icon } from './Icon';

export function Sheet({
  visible,
  onClose,
  title,
  children,
  tall,
  scroll = true,
}: {
  visible: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  tall?: boolean; // 记录列表等较高内容
  scroll?: boolean;
}) {
  return (
    <Modal transparent visible={visible} animationType="fade" onRequestClose={onClose}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <Pressable style={styles.backdrop} onPress={onClose}>
          {/* 内层 Pressable 吞掉点击，避免冒泡到背板导致误关 */}
          <Pressable style={[styles.sheet, tall && styles.sheetTall]} onPress={() => {}}>
            <View style={styles.handle} />
            <View style={styles.header}>
              <Text style={styles.title}>{title}</Text>
              <TouchableOpacity style={styles.closeBtn} onPress={onClose} hitSlop={10} activeOpacity={0.7}>
                <Icon name="x" size={18} color={colors.ink2} strokeWidth={2.2} />
              </TouchableOpacity>
            </View>
            {scroll ? (
              <ScrollView
                style={tall ? styles.scrollTall : undefined}
                contentContainerStyle={styles.scrollContent}
                showsVerticalScrollIndicator={false}
                keyboardShouldPersistTaps="handled"
              >
                {children}
              </ScrollView>
            ) : (
              <View style={styles.scrollContent}>{children}</View>
            )}
          </Pressable>
        </Pressable>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  backdrop: { flex: 1, backgroundColor: 'rgba(16,19,26,.4)', justifyContent: 'flex-end' },
  sheet: {
    backgroundColor: colors.card,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    paddingHorizontal: 18,
    paddingTop: 10,
    paddingBottom: 30,
    maxHeight: '86%',
    ...shadowLg,
  },
  sheetTall: { minHeight: '62%' },
  handle: {
    alignSelf: 'center',
    width: 40,
    height: 4,
    borderRadius: 2,
    backgroundColor: colors.line,
    marginBottom: 12,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 12,
  },
  title: { fontSize: 17, fontWeight: '800', color: colors.ink },
  closeBtn: {
    width: 32,
    height: 32,
    borderRadius: 10,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
  },
  scrollTall: { flexGrow: 0 },
  scrollContent: { gap: 12, paddingBottom: 4 },
});
