/**
 * 破坏性操作确认弹窗。不用 Alert.alert：RNW 上它退化成 window.alert，
 * 丢按钮与 destructive 回调。删除类操作统一走这里。
 */
import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { colors } from '../theme';
import { GhostButton, PrimaryButton, SheetActions } from './Form';
import { Sheet } from './Sheet';

export function ConfirmSheet({
  visible,
  onClose,
  onConfirm,
  title,
  message,
  confirmLabel = '删除',
  destructive = true,
  loading,
}: {
  visible: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  message?: string;
  confirmLabel?: string;
  destructive?: boolean;
  loading?: boolean;
}) {
  return (
    <Sheet visible={visible} onClose={onClose} title={title} scroll={false}>
      {message ? <Text style={styles.message}>{message}</Text> : null}
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        {destructive ? (
          <GhostButton label={loading ? '处理中…' : confirmLabel} tone="danger" onPress={onConfirm} />
        ) : (
          <PrimaryButton label={confirmLabel} onPress={onConfirm} loading={loading} />
        )}
      </SheetActions>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  message: { fontSize: 14, color: colors.ink2, lineHeight: 21, marginBottom: 4 },
});
