/**
 * 宠物新增 / 编辑表单，装在 Sheet 里。档案页编辑、切换头里的「添加宠物」共用。
 * 只依赖 api（addPet / updatePet），不碰 store。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Pet } from '../mock/types';
import { api } from '../mock/api';
import { colors, radius } from '../theme';
import { Avatar, isImageSource, pickAvatarImage } from './Avatar';
import { Icon } from './Icon';
import { useToast } from './Toast';
import { Field, PrimaryButton, Segmented, SheetActions, Stepper, GhostButton } from './Form';
import { Sheet } from './Sheet';

type Draft = Omit<Pet, 'id'>;
/** 绝育三态：Segmented 单选，提交时映射 boolean | undefined。 */
type NeuteredChoice = 'unknown' | 'yes' | 'no';

const EMPTY: Draft = {
  name: '',
  species: 'cat',
  breed: '',
  sex: 'male',
  ageYears: 1,
  weightKg: 4,
  avatar: 'paw',
};

const NEUTERED_OPTS: { value: NeuteredChoice; label: string }[] = [
  { value: 'unknown', label: '未知' },
  { value: 'yes', label: '已绝育' },
  { value: 'no', label: '未绝育' },
];

function neuteredToChoice(v: boolean | undefined): NeuteredChoice {
  return v === true ? 'yes' : v === false ? 'no' : 'unknown';
}

export function PetForm({
  visible,
  onClose,
  pet,
  onSubmit,
  submitting,
}: {
  visible: boolean;
  onClose: () => void;
  pet?: Pet | null; // 有则编辑，无则新增
  onSubmit: (draft: Draft) => void;
  submitting?: boolean;
}) {
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [seededId, setSeededId] = useState<string | 'new' | null>(null);
  const [picking, setPicking] = useState(false);
  const toast = useToast();

  // 每次打开 / 切换目标时，用当前 pet 初始化一次（visible 期间不覆盖用户输入）。
  const targetId = pet?.id ?? 'new';
  if (visible && seededId !== targetId) {
    setDraft(pet ? { ...EMPTY, ...pet } : EMPTY);
    setSeededId(targetId);
  }
  if (!visible && seededId !== null) setSeededId(null);

  const valid = draft.name.trim().length > 0 && draft.breed.trim().length > 0;

  /** 相册选一张设为宠物头像：上传到文件存储后把取流地址写进 avatar 字段。 */
  async function onPickAvatar() {
    if (picking) return;
    setPicking(true);
    try {
      const picked = await pickAvatarImage();
      if (!picked) return;
      // 接后端：文件本体传 Blob，字段里只留地址；mock 模式由 api 回落 data URI
      const { avatar } = await api.uploadAvatar(picked);
      setDraft((d) => ({ ...d, avatar }));
      toast('头像已更新', 'check');
    } catch (e) {
      toast(e instanceof Error ? e.message : '选图失败，请重试');
    } finally {
      setPicking(false);
    }
  }

  return (
    <Sheet visible={visible} onClose={onClose} title={pet ? '编辑资料' : '添加宠物'}>
      {/* 头像：点一下换图；上传过的可一键恢复默认线性图标 */}
      <Text style={styles.avaLabel}>头像</Text>
      <View style={styles.avaRow}>
        <Avatar value={draft.avatar} size={68} rounded={radius.lg} />
        <View style={styles.avaBtns}>
          <TouchableOpacity
            style={[styles.avaBtn, styles.avaBtnPrimary, picking && { opacity: 0.6 }]}
            activeOpacity={0.75}
            disabled={picking}
            onPress={onPickAvatar}
          >
            <Icon name="image" size={15} color="#FFFFFF" strokeWidth={1.9} />
            <Text style={styles.avaBtnText}>{picking ? '选图中…' : '上传图片'}</Text>
          </TouchableOpacity>
          {isImageSource(draft.avatar) ? (
            <TouchableOpacity
              style={styles.avaBtn}
              activeOpacity={0.75}
              onPress={() => setDraft((d) => ({ ...d, avatar: 'paw' }))}
            >
              <Icon name="x" size={14} color={colors.brandDeep} strokeWidth={2} />
              <Text style={styles.avaBtnGhostText}>恢复默认</Text>
            </TouchableOpacity>
          ) : null}
        </View>
      </View>

      <Field
        label="名字"
        value={draft.name}
        onChangeText={(t) => setDraft((d) => ({ ...d, name: t }))}
        placeholder="给毛孩起个名字"
        autoFocus
      />
      <Segmented
        label="种类"
        value={draft.species}
        options={[
          { value: 'cat', label: '猫' },
          { value: 'dog', label: '狗' },
        ]}
        onChange={(v) => setDraft((d) => ({ ...d, species: v }))}
      />
      <Field
        label="品种"
        value={draft.breed}
        onChangeText={(t) => setDraft((d) => ({ ...d, breed: t }))}
        placeholder="如 英国短毛猫"
      />
      <Segmented
        label="性别"
        value={draft.sex}
        options={[
          { value: 'male', label: '公' },
          { value: 'female', label: '母' },
        ]}
        onChange={(v) => setDraft((d) => ({ ...d, sex: v }))}
      />
      <Segmented
        label="绝育"
        value={neuteredToChoice(draft.neutered)}
        options={NEUTERED_OPTS}
        onChange={(v) =>
          setDraft((d) => ({
            ...d,
            neutered: v === 'yes' ? true : v === 'no' ? false : undefined,
          }))
        }
      />
      <Stepper
        label="年龄"
        value={draft.ageYears}
        onChange={(v) => setDraft((d) => ({ ...d, ageYears: v }))}
        min={0}
        max={30}
        suffix=" 岁"
      />
      <Stepper
        label="体重"
        value={draft.weightKg}
        onChange={(v) => setDraft((d) => ({ ...d, weightKg: v }))}
        min={0.1}
        max={80}
        step={0.1}
        suffix=" kg"
      />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label={pet ? '保存' : '添加'}
          onPress={() => onSubmit({ ...draft, name: draft.name.trim(), breed: draft.breed.trim() })}
          disabled={!valid}
          loading={submitting}
        />
      </SheetActions>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  avaLabel: { fontSize: 13, fontWeight: '700', color: colors.ink2, marginBottom: 8 },
  avaRow: { flexDirection: 'row', alignItems: 'center', gap: 14, marginBottom: 16 },
  avaBtns: { flex: 1, gap: 8 },
  avaBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    height: 36,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.card,
  },
  avaBtnPrimary: { backgroundColor: colors.brand, borderColor: colors.brand },
  avaBtnText: { fontSize: 13, fontWeight: '700', color: '#FFFFFF' },
  avaBtnGhostText: { fontSize: 12, fontWeight: '700', color: colors.brandDeep },
});
