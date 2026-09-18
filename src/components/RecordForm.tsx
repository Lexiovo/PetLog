/**
 * 健康记录新增 / 编辑表单：按 kind 渲染结构化字段（体温/排便/驱虫/疫苗到期…）。
 * 从 RecordScreen 抽出，ModuleSheet 复用。沿用 seed-on-open 模式。
 */
import React, { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { HealthRecord, RecordKind } from '../mock/types';
import { colors } from '../theme';
import { Field, PrimaryButton, Segmented, SheetActions, GhostButton } from './Form';
import { Sheet } from './Sheet';

/** 今日 YYYY-MM-DD。 */
export function today(): string {
  const d = new Date();
  const p = (n: number) => n.toString().padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export const FOOD_STATUS_OPTS: { value: 'current' | 'past'; label: string }[] = [
  { value: 'current', label: '正在吃' },
  { value: 'past', label: '吃过' },
];

export const DEWORM_SCOPE_OPTS: { value: 'internal' | 'external' | 'both'; label: string }[] = [
  { value: 'internal', label: '体内' },
  { value: 'external', label: '体外' },
  { value: 'both', label: '内外' },
];

export const STOOL_OPTS: { value: '1' | '2' | '3' | '4' | '5'; label: string }[] = [
  { value: '1', label: '1 便秘' },
  { value: '2', label: '2 偏硬' },
  { value: '3', label: '3 正常' },
  { value: '4', label: '4 偏软' },
  { value: '5', label: '5 稀便' },
];

const KIND_TITLES: Record<RecordKind, string> = {
  vaccine: '疫苗',
  deworm: '驱虫',
  diet: '猫粮',
  exam: '体检',
  medical: '就医',
  temp: '体温',
  poop: '排便',
  note: '记录',
};

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

/** 列表行的结构化摘要，如「2025-09-10 · 38.6℃ · 便便 4/5」。 */
export function formatRecordMeta(r: HealthRecord): string {
  const parts: string[] = [r.date];
  if (r.kind === 'temp' && r.tempC != null) parts.push(`${r.tempC}℃`);
  if (r.kind === 'poop' && r.stoolScore != null) parts.push(`便便 ${r.stoolScore}/5`);
  if (r.kind === 'deworm' && r.dewormScope) {
    const scope =
      r.dewormScope === 'internal' ? '体内' : r.dewormScope === 'external' ? '体外' : '内外';
    parts.push(scope);
  }
  if (r.nextDueDate) parts.push(`下次 ${r.nextDueDate}`);
  if (r.kind !== 'temp' && r.kind !== 'poop' && r.note) parts.push(r.note);
  return parts.join(' · ');
}

/** 表单提交的数据（moduleId 由外层补）。 */
export type RecordDraft = Omit<HealthRecord, 'id' | 'moduleId'>;

export function RecordForm({
  visible,
  record,
  kind,
  onClose,
  onSubmit,
}: {
  visible: boolean;
  record: HealthRecord | null;
  kind: RecordKind;
  onClose: () => void;
  onSubmit: (data: RecordDraft) => void;
}) {
  const [title, setTitle] = useState('');
  const [date, setDate] = useState(today());
  const [note, setNote] = useState('');
  const [foodStatus, setFoodStatus] = useState<'current' | 'past'>('current');
  const [tempC, setTempC] = useState('');
  const [stoolScore, setStoolScore] = useState<'1' | '2' | '3' | '4' | '5'>('3');
  const [dewormScope, setDewormScope] = useState<'internal' | 'external' | 'both'>('both');
  const [nextDueDate, setNextDueDate] = useState('');
  const [seededId, setSeededId] = useState<string | 'new' | null>(null);

  const targetId = record?.id ?? 'new';
  if (visible && seededId !== targetId) {
    setTitle(record?.title ?? '');
    setDate(record?.date ?? today());
    setNote(record?.note ?? '');
    setFoodStatus(record?.foodStatus ?? 'current');
    setTempC(record?.tempC != null ? String(record.tempC) : '');
    setStoolScore(record?.stoolScore != null ? String(record.stoolScore) as '1'|'2'|'3'|'4'|'5' : '3');
    setDewormScope(record?.dewormScope ?? 'both');
    setNextDueDate(record?.nextDueDate ?? '');
    setSeededId(targetId);
  }
  if (!visible && seededId !== null) setSeededId(null);

  // —— 校验 ——
  const baseValid = title.trim().length > 0 && DATE_RE.test(date.trim());
  const tempNum = parseFloat(tempC);
  const tempValid =
    kind !== 'temp' || (!isNaN(tempNum) && tempNum >= 35 && tempNum <= 43);
  const dueValid =
    (kind !== 'vaccine' && kind !== 'deworm') ||
    nextDueDate.trim().length === 0 ||
    DATE_RE.test(nextDueDate.trim());
  const valid = baseValid && tempValid && dueValid;

  const typeLabel = KIND_TITLES[kind] ?? '记录';
  const editTitle = record ? `编辑${typeLabel}` : `添加${typeLabel}`;
  const titleLabel: string =
    kind === 'diet' ? '猫粮名称' : kind === 'vaccine' ? '疫苗名称' : kind === 'deworm' ? '驱虫药品' : '标题';
  const titlePlaceholder: string =
    kind === 'diet'
      ? '如 皇家 幼猫粮 K36'
      : kind === 'vaccine'
        ? '如 猫三联加强'
        : kind === 'deworm'
          ? '如 大宠爱'
          : kind === 'temp'
            ? '如 晨起体温'
            : kind === 'poop'
              ? '如 今日排便'
              : '如 猫三联加强';

  function buildDraft(): RecordDraft {
    return {
      kind,
      title: title.trim(),
      date: date.trim(),
      note: note.trim() || undefined,
      ...(kind === 'diet' ? { foodStatus } : {}),
      ...(kind === 'temp' && !isNaN(tempNum)
        ? { tempC: Math.round(tempNum * 10) / 10 }
        : {}),
      ...(kind === 'poop' ? { stoolScore: Number(stoolScore) as 1 | 2 | 3 | 4 | 5 } : {}),
      ...(kind === 'deworm' ? { dewormScope } : {}),
      ...((kind === 'vaccine' || kind === 'deworm') && nextDueDate.trim()
        ? { nextDueDate: nextDueDate.trim() }
        : {}),
    };
  }

  return (
    <Sheet visible={visible} onClose={onClose} title={editTitle}>
      {kind === 'diet' ? (
        <View style={styles.block}>
          <Text style={styles.pickLabel}>状态</Text>
          <Segmented value={foodStatus} options={FOOD_STATUS_OPTS} onChange={setFoodStatus} />
        </View>
      ) : null}

      <Field label={titleLabel} value={title} onChangeText={setTitle} placeholder={titlePlaceholder} autoFocus />

      <Field
        label={kind === 'diet' ? '开始日期' : '日期'}
        value={date}
        onChangeText={setDate}
        placeholder="YYYY-MM-DD"
      />

      {kind === 'temp' ? (
        <Field
          label="体温 (℃)"
          value={tempC}
          onChangeText={setTempC}
          keyboardType="decimal-pad"
          placeholder="如 38.5"
        />
      ) : null}

      {kind === 'poop' ? (
        <View style={styles.block}>
          <Text style={styles.pickLabel}>便便性状</Text>
          <Segmented value={stoolScore} options={STOOL_OPTS} onChange={setStoolScore} />
        </View>
      ) : null}

      {kind === 'deworm' ? (
        <View style={styles.block}>
          <Text style={styles.pickLabel}>驱虫范围</Text>
          <Segmented value={dewormScope} options={DEWORM_SCOPE_OPTS} onChange={setDewormScope} />
        </View>
      ) : null}

      {kind === 'vaccine' || kind === 'deworm' ? (
        <Field
          label="下次到期日（可选）"
          value={nextDueDate}
          onChangeText={setNextDueDate}
          placeholder="YYYY-MM-DD"
        />
      ) : null}

      <Field
        label={kind === 'diet' ? '喂食量 / 备注' : '备注'}
        value={note}
        onChangeText={setNote}
        placeholder={kind === 'diet' ? '如 40g/餐 · 一天两餐' : '可选'}
        multiline
      />

      {kind === 'temp' && tempC.length > 0 && !tempValid ? (
        <Text style={styles.err}>体温需在 35–43℃ 之间</Text>
      ) : null}
      {(kind === 'vaccine' || kind === 'deworm') && nextDueDate.trim().length > 0 && !dueValid ? (
        <Text style={styles.err}>日期格式应为 YYYY-MM-DD</Text>
      ) : null}

      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label={record ? '保存' : '添加'}
          disabled={!valid}
          onPress={() => onSubmit(buildDraft())}
        />
      </SheetActions>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  block: { marginBottom: 12 },
  pickLabel: { fontSize: 13, fontWeight: '700', color: colors.ink2, marginBottom: 8 },
  err: { fontSize: 12, color: colors.danger, marginTop: -4, marginBottom: 8 },
});
