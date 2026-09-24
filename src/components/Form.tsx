/**
 * 表单原子：供各弹窗内的编辑表单复用，统一样式与交互。
 * Field(带标签输入) / Segmented(单选) / Stepper(数字步进) / 按钮 / 底部动作行。
 */
import React from 'react';
import {
  KeyboardTypeOptions,
  StyleProp,
  StyleSheet,
  Text,
  TextInput,
  TextInputProps,
  TouchableOpacity,
  View,
  ViewStyle,
} from 'react-native';
import { colors, radius } from '../theme';

export function Field({
  label,
  value,
  onChangeText,
  placeholder,
  keyboardType,
  multiline,
  autoFocus,
  secureTextEntry,
  autoCapitalize,
  autoCorrect,
  textContentType,
}: {
  label: string;
  value: string;
  onChangeText: (t: string) => void;
  placeholder?: string;
  keyboardType?: KeyboardTypeOptions;
  multiline?: boolean;
  autoFocus?: boolean;
  /** 密码框用。 */
  secureTextEntry?: boolean;
  /** 邮箱/密码等需关掉自动大写。 */
  autoCapitalize?: TextInputProps['autoCapitalize'];
  autoCorrect?: boolean;
  /** iOS 自动填充（邮箱 / 密码 / 昵称）。 */
  textContentType?: TextInputProps['textContentType'];
}) {
  return (
    <View style={styles.fieldWrap}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        style={[styles.input, multiline && styles.inputMultiline]}
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.ink3}
        keyboardType={keyboardType}
        multiline={multiline}
        autoFocus={autoFocus}
        secureTextEntry={secureTextEntry}
        autoCapitalize={autoCapitalize}
        autoCorrect={autoCorrect}
        textContentType={textContentType}
      />
    </View>
  );
}

export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label?: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <View style={label ? styles.fieldWrap : undefined}>
      {label ? <Text style={styles.label}>{label}</Text> : null}
      <View style={styles.segment}>
        {options.map((o) => {
          const on = o.value === value;
          return (
            <TouchableOpacity
              key={o.value}
              style={[styles.segmentItem, on && styles.segmentItemOn]}
              activeOpacity={0.8}
              onPress={() => onChange(o.value)}
            >
              <Text style={[styles.segmentText, on && styles.segmentTextOn]}>{o.label}</Text>
            </TouchableOpacity>
          );
        })}
      </View>
    </View>
  );
}

export function Stepper({
  label,
  value,
  onChange,
  min = 0,
  max = 99,
  step = 1,
  suffix,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min?: number;
  max?: number;
  step?: number;
  suffix?: string;
}) {
  const clamp = (v: number) => Math.min(max, Math.max(min, Math.round(v * 100) / 100));
  return (
    <View style={[styles.fieldWrap, styles.stepperRow]}>
      <Text style={styles.label}>{label}</Text>
      <View style={styles.stepper}>
        <TouchableOpacity
          style={styles.stepBtn}
          activeOpacity={0.7}
          onPress={() => onChange(clamp(value - step))}
        >
          <Text style={styles.stepSign}>−</Text>
        </TouchableOpacity>
        <Text style={styles.stepValue}>
          {value}
          {suffix ?? ''}
        </Text>
        <TouchableOpacity
          style={styles.stepBtn}
          activeOpacity={0.7}
          onPress={() => onChange(clamp(value + step))}
        >
          <Text style={styles.stepSign}>+</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

export function PrimaryButton({
  label,
  onPress,
  disabled,
  loading,
  style,
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  loading?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <TouchableOpacity
      style={[styles.primaryBtn, (disabled || loading) && styles.btnDisabled, style]}
      activeOpacity={0.85}
      onPress={onPress}
      disabled={disabled || loading}
    >
      <Text style={styles.primaryBtnText}>{loading ? '处理中…' : label}</Text>
    </TouchableOpacity>
  );
}

export function GhostButton({
  label,
  onPress,
  tone = 'neutral',
  style,
}: {
  label: string;
  onPress: () => void;
  tone?: 'neutral' | 'danger';
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <TouchableOpacity
      style={[styles.ghostBtn, tone === 'danger' && styles.ghostBtnDanger, style]}
      activeOpacity={0.8}
      onPress={onPress}
    >
      <Text style={[styles.ghostBtnText, tone === 'danger' && styles.ghostBtnTextDanger]}>
        {label}
      </Text>
    </TouchableOpacity>
  );
}

/** 底部按钮行：等宽排列。 */
export function SheetActions({ children }: { children: React.ReactNode }) {
  return <View style={styles.actions}>{children}</View>;
}

const styles = StyleSheet.create({
  fieldWrap: { gap: 6 },
  label: { fontSize: 12, fontWeight: '600', color: colors.ink2 },
  input: {
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: colors.ink,
    borderWidth: 1,
    borderColor: colors.line,
  },
  inputMultiline: { minHeight: 72, textAlignVertical: 'top' },

  segment: {
    flexDirection: 'row',
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    padding: 3,
    gap: 3,
  },
  segmentItem: {
    flex: 1,
    paddingVertical: 9,
    borderRadius: radius.md - 2,
    alignItems: 'center',
  },
  segmentItemOn: { backgroundColor: colors.card },
  segmentText: { fontSize: 13, fontWeight: '600', color: colors.ink2 },
  segmentTextOn: { color: colors.brandDeep, fontWeight: '700' },

  stepperRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  stepper: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingHorizontal: 6,
    paddingVertical: 4,
  },
  stepBtn: {
    width: 34,
    height: 34,
    borderRadius: 9,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepSign: { fontSize: 20, fontWeight: '700', color: colors.brandDeep, lineHeight: 22 },
  stepValue: { fontSize: 15, fontWeight: '700', color: colors.ink, minWidth: 44, textAlign: 'center' },

  primaryBtn: {
    flex: 1,
    backgroundColor: colors.brand,
    borderRadius: radius.md,
    paddingVertical: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  primaryBtnText: { fontSize: 15, fontWeight: '700', color: '#fff' },
  btnDisabled: { opacity: 0.5 },

  ghostBtn: {
    flex: 1,
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingVertical: 14,
    alignItems: 'center',
    justifyContent: 'center',
  },
  ghostBtnText: { fontSize: 15, fontWeight: '700', color: colors.ink2 },
  ghostBtnDanger: { backgroundColor: colors.dangerSoft },
  ghostBtnTextDanger: { color: colors.danger },

  actions: { flexDirection: 'row', gap: 10, marginTop: 4 },
});
