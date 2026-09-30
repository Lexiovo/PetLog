/**
 * 空宠物引导：新注册/无宠物时的友好引导（替代无尽转圈）。
 * 居中品牌感插画文案 + 「添加宠物」主按钮（打开 PetForm）。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { api } from '../mock/api';
import { Pet } from '../mock/types';
import { colors, radius, shadow } from '../theme';
import { PetForm } from './PetForm';
import { PrimaryButton } from './Form';
import { useToast } from './Toast';

export function EmptyPetGuide({ onAdded }: { onAdded: () => void }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);

  async function onSave(draft: Omit<Pet, 'id'>) {
    setSaving(true);
    await api.addPet(draft);
    setSaving(false);
    setOpen(false);
    toast('毛孩子已添加，欢迎回家 🐾', 'check');
    onAdded();
  }

  return (
    <View style={styles.wrap}>
      <View style={styles.art}>
        <Text style={styles.artEm}>🐾</Text>
      </View>
      <Text style={styles.title}>先添加一只毛孩子吧</Text>
      <Text style={styles.desc}>
        添加宠物后，就能使用健康档案、AI 分析{'\n'}和实时看护的全部功能
      </Text>
      <PrimaryButton
        label="＋ 添加宠物"
        onPress={() => setOpen(true)}
        style={styles.btn}
      />

      <PetForm visible={open} onClose={() => setOpen(false)} onSubmit={onSave} submitting={saving} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 40,
    backgroundColor: '#FFFBF8',
  },
  art: {
    width: 96,
    height: 96,
    borderRadius: 32,
    backgroundColor: '#FFEDE2',
    alignItems: 'center',
    justifyContent: 'center',
    ...shadow,
  },
  artEm: { fontSize: 48 },
  title: { fontSize: 19, fontWeight: '800', color: colors.ink, marginTop: 22 },
  desc: { fontSize: 13, color: colors.ink3, marginTop: 10, textAlign: 'center', lineHeight: 21 },
  btn: { alignSelf: 'stretch', marginTop: 28 },
});
