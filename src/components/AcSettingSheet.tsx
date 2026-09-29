/**
 * 空调设置弹层：温度（16-30℃）+ 模式（制冷/制热/自动/除湿/送风）。
 * 应用时调 api.toggleAc（米家云真实设定，不改变开关状态以外的逻辑）。
 */
import React, { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { api } from '../mock/api';
import { colors } from '../theme';
import { GhostButton, PrimaryButton, Segmented, SheetActions, Stepper } from './Form';
import { Sheet } from './Sheet';
import { useToast } from './Toast';

export type AcMode = 'cool' | 'heat' | 'auto' | 'dry' | 'fan';

const MODE_OPTS: { value: AcMode; label: string }[] = [
  { value: 'cool', label: '❄️ 制冷' },
  { value: 'heat', label: '🔥 制热' },
  { value: 'auto', label: '🌀 自动' },
  { value: 'dry', label: '💧 除湿' },
  { value: 'fan', label: '🍃 送风' },
];

export function AcSettingSheet({
  visible,
  acOn,
  defaultTemp,
  onClose,
  onApplied,
}: {
  visible: boolean;
  acOn: boolean;
  defaultTemp?: number;
  onClose: () => void;
  onApplied: () => void;
}) {
  const toast = useToast();
  const [temp, setTemp] = useState(defaultTemp ?? 26);
  const [mode, setMode] = useState<AcMode>('cool');
  const [busy, setBusy] = useState(false);
  const [seeded, setSeeded] = useState(false);

  if (visible && !seeded) {
    setTemp(defaultTemp ?? 26);
    setMode('cool');
    setSeeded(true);
  }
  if (!visible && seeded) setSeeded(false);

  async function apply() {
    if (busy) return;
    setBusy(true);
    try {
      // 空调开着就带设定下发（开→开：设温度模式）；关着则直接开并设定
      await api.toggleAc(true, { tempC: temp, mode });
      toast(`空调已${acOn ? '调整' : '开启'}：${temp}℃ · ${MODE_OPTS.find((m) => m.value === mode)?.label}`, 'check');
      onApplied();
      onClose();
    } catch {
      toast('空调设置失败，请检查米家云配置');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet visible={visible} onClose={onClose} title="空调设定">
      <Stepper
        label="设定温度"
        value={temp}
        onChange={setTemp}
        min={16}
        max={30}
        suffix=" ℃"
      />
      <View style={{ height: 12 }} />
      <Segmented label="模式" value={mode} options={MODE_OPTS} onChange={setMode} />
      <Text style={styles.hint}>通过米家云真实控制，米家 App 可同步查看 · 开机时生效</Text>
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton label={busy ? '下发中…' : '应用设置'} onPress={apply} loading={busy} />
      </SheetActions>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  hint: { fontSize: 10, color: colors.ink3, marginTop: 10, marginBottom: 6, textAlign: 'center' },
});
