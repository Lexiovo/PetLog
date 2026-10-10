/**
 * AI 健康助手卡：问诊 + 视觉识别合并入口（两个 tab）。
 * 两者目标一致——「猫这样正常吗 / 要不要就医」，只是输入模态不同。
 * 主体逻辑在 AiConsultBody / AiVisionBody，这里只做外壳与 tab 切换。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { colors } from '../theme';
import { AiConsultBody } from './AiConsultCard';
import { AiVisionBody } from './AiVisionCard';
import { Segmented } from './Form';
import { Icon } from './Icon';
import { Card } from './ui';

type Tab = 'consult' | 'vision';

const TAB_OPTS: { value: Tab; label: string }[] = [
  { value: 'consult', label: '文字问诊' },
  { value: 'vision', label: '拍照识别' },
];

export function AiHealthAssistantCard({
  petId,
  onRecordPoop,
}: {
  petId: string | null;
  /** 便便识别后一键记录回调（score → 排便记录） */
  onRecordPoop?: (score: number) => void;
}) {
  const [tab, setTab] = useState<Tab>('consult');

  return (
    <Card>
      <View style={styles.headRow}>
        <Icon name="message" size={18} color={colors.brandDeep} strokeWidth={1.8} />
        <Text style={styles.headTitle}>AI 健康助手</Text>
      </View>

      <Segmented value={tab} options={TAB_OPTS} onChange={setTab} />

      <View style={styles.body}>
        {tab === 'consult' ? (
          <AiConsultBody petId={petId} />
        ) : (
          <AiVisionBody petId={petId} onRecordPoop={onRecordPoop} />
        )}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  headRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 12 },
  headTitle: { fontSize: 15, fontWeight: '800', color: colors.ink },
  body: { marginTop: 12 },
});
