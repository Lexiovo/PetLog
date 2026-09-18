/**
 * 宠物新增 / 编辑表单，装在 Sheet 里。档案页编辑、切换头里的「添加宠物」共用。
 * 只依赖 api（addPet / updatePet），不碰 store。
 */
import React, { useState } from 'react';
import { Pet } from '../mock/types';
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
  avatar: '🐱',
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

  // 每次打开 / 切换目标时，用当前 pet 初始化一次（visible 期间不覆盖用户输入）。
  const targetId = pet?.id ?? 'new';
  if (visible && seededId !== targetId) {
    setDraft(pet ? { ...EMPTY, ...pet } : EMPTY);
    setSeededId(targetId);
  }
  if (!visible && seededId !== null) setSeededId(null);

  const valid = draft.name.trim().length > 0 && draft.breed.trim().length > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title={pet ? '编辑资料' : '添加宠物'}>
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
        onChange={(v) =>
          setDraft((d) => ({
            ...d,
            species: v,
            // 头像未单独编辑：跟随种类给个合理默认（自定义 emoji 时不覆盖）
            avatar: d.avatar === '🐱' || d.avatar === '🐶' ? (v === 'cat' ? '🐱' : '🐶') : d.avatar,
          }))
        }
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
          { value: 'male', label: '公 ♂' },
          { value: 'female', label: '母 ♀' },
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
