/**
 * 档案模块记录弹层：按模块类型分发渲染与表单。
 * - weight：数据在 weightLog（与趋势图/档案体重同源），支持增删改
 * - temp / poop / vaccine / deworm：kind 感知表单 + 结构化摘要
 * - diet：正在吃 / 吃过分组（沿用原逻辑）
 * - exam / medical / 自定义模块：通用 title+date+note
 */
import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { api } from '../mock/api';
import { HealthModule, HealthProfile, HealthRecord, RecordKind, WeightEntry } from '../mock/types';
import { colors, radius } from '../theme';
import { ConfirmSheet } from './ConfirmSheet';
import { GhostButton, PrimaryButton, Field, SheetActions } from './Form';
import { formatRecordMeta, RecordDraft, RecordForm } from './RecordForm';
import { Sheet } from './Sheet';
import { useToast } from './Toast';

/** 预设模块 id → 记录 kind（自定义模块走 note）。 */
const KIND_BY_MODULE: Record<string, RecordKind> = {
  temp: 'temp',
  poop: 'poop',
  vaccine: 'vaccine',
  deworm: 'deworm',
  diet: 'diet',
  exam: 'exam',
  medical: 'medical',
};

function moduleKind(moduleId: string): RecordKind {
  return KIND_BY_MODULE[moduleId] ?? 'note';
}

/** 今日 YYYY-MM-DD。 */
function todayStr(): string {
  const d = new Date();
  const p = (n: number) => n.toString().padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function ModuleSheet({
  module,
  petId,
  profile,
  onClose,
  onChanged,
}: {
  module: HealthModule | null;
  petId: string | null;
  profile: HealthProfile | null;
  onClose: () => void;
  onChanged: () => void;
}) {
  const toast = useToast();
  const [editing, setEditing] = useState<HealthRecord | 'new' | null>(null);
  const [editingWeight, setEditingWeight] = useState<WeightEntry | 'new' | null>(null);
  const [confirmDel, setConfirmDel] = useState<HealthRecord | null>(null);
  const [confirmDelWeight, setConfirmDelWeight] = useState<WeightEntry | null>(null);
  const [confirmDelModule, setConfirmDelModule] = useState(false);
  const [busy, setBusy] = useState(false);

  const visible = module !== null;
  const kind = module ? moduleKind(module.id) : 'note';
  const isWeight = module?.id === 'weight';
  const isDiet = kind === 'diet';

  async function onDeleteRecord() {
    if (!petId || !confirmDel) return;
    setBusy(true);
    await api.deleteHealthRecord(petId, confirmDel.id);
    setBusy(false);
    setConfirmDel(null);
    onChanged();
    toast('记录已删除', 'trash');
  }

  async function onDeleteWeight() {
    if (!petId || !confirmDelWeight) return;
    setBusy(true);
    await api.deleteWeightEntry(petId, confirmDelWeight.date);
    setBusy(false);
    setConfirmDelWeight(null);
    onChanged();
    toast('体重记录已删除', 'trash');
  }

  async function onDeleteModule() {
    if (!petId || !module) return;
    setBusy(true);
    await api.deleteHealthModule(petId, module.id);
    setBusy(false);
    setConfirmDelModule(false);
    onClose();
    onChanged();
    toast('模块已删除', 'trash');
  }

  async function onSubmitRecord(data: RecordDraft) {
    if (!petId || !module) return;
    if (editing === 'new') {
      await api.addHealthRecord(petId, { moduleId: module.id, ...data });
      toast('记录已添加', 'check');
    } else if (editing) {
      await api.updateHealthRecord(petId, editing.id, data);
      toast('记录已更新', 'check');
    }
    setEditing(null);
    onChanged();
  }

  async function onSubmitWeight(entry: WeightEntry) {
    if (!petId) return;
    if (editingWeight === 'new') {
      await api.addWeightEntry(petId, entry);
      toast('体重已记录', 'weight');
    } else if (editingWeight) {
      await api.updateWeightEntry(petId, editingWeight.date, entry);
      toast('体重已更新', 'check');
    }
    setEditingWeight(null);
    onChanged();
  }

  // ---------------- 列表行 ----------------
  function renderRecordRow(r: HealthRecord) {
    const overdue =
      r.nextDueDate != null &&
      (r.kind === 'vaccine' || r.kind === 'deworm') &&
      r.nextDueDate < todayStr();
    return (
      <View key={r.id} style={styles.recRow}>
        <View style={{ flex: 1 }}>
          <View style={styles.recTitleRow}>
            <Text style={styles.recRowTitle}>{r.title}</Text>
            {overdue ? <Text style={styles.overdueTag}>已过期</Text> : null}
          </View>
          <Text style={styles.recRowMeta}>{formatRecordMeta(r)}</Text>
        </View>
        <TouchableOpacity hitSlop={6} onPress={() => setEditing(r)} style={styles.recRowBtn}>
          <Text style={styles.recRowBtnText}>编辑</Text>
        </TouchableOpacity>
        <TouchableOpacity hitSlop={6} onPress={() => setConfirmDel(r)} style={styles.recRowBtn}>
          <Text style={[styles.recRowBtnText, { color: colors.danger }]}>删除</Text>
        </TouchableOpacity>
      </View>
    );
  }

  function renderWeightRow(e: WeightEntry) {
    return (
      <View key={e.date} style={styles.recRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.recRowTitle}>{e.kg}kg</Text>
          <Text style={styles.recRowMeta}>{e.date}</Text>
        </View>
        <TouchableOpacity hitSlop={6} onPress={() => setEditingWeight(e)} style={styles.recRowBtn}>
          <Text style={styles.recRowBtnText}>编辑</Text>
        </TouchableOpacity>
        <TouchableOpacity hitSlop={6} onPress={() => setConfirmDelWeight(e)} style={styles.recRowBtn}>
          <Text style={[styles.recRowBtnText, { color: colors.danger }]}>删除</Text>
        </TouchableOpacity>
      </View>
    );
  }

  // ---------------- 列表内容 ----------------
  let body: React.ReactNode = null;
  if (isWeight) {
    const log = [...(profile?.weightLog ?? [])].sort((a, b) => b.date.localeCompare(a.date));
    body =
      log.length === 0 ? (
        <Text style={styles.empty}>还没有体重记录，点下方按钮添加</Text>
      ) : (
        <View style={{ gap: 10 }}>{log.map(renderWeightRow)}</View>
      );
  } else {
    const records = profile?.records.filter((r) => r.moduleId === module?.id) ?? [];
    const sorted = records.slice().sort((a, b) => b.date.localeCompare(a.date));
    if (sorted.length === 0) {
      body = (
        <Text style={styles.empty}>
          {isDiet ? '还没有猫粮记录，点下方按钮添加' : '还没有记录，点下方按钮添加'}
        </Text>
      );
    } else if (isDiet) {
      const current = sorted.filter((r) => r.foodStatus === 'current');
      const past = sorted.filter((r) => r.foodStatus !== 'current');
      body = (
        <View style={{ gap: 14 }}>
          <View style={{ gap: 10 }}>
            <Text style={styles.groupLabel}>🍚 正在吃</Text>
            {current.length === 0 ? <Text style={styles.groupEmpty}>暂无在喂的猫粮</Text> : current.map(renderRecordRow)}
          </View>
          <View style={{ gap: 10 }}>
            <Text style={styles.groupLabel}>📦 吃过的</Text>
            {past.length === 0 ? <Text style={styles.groupEmpty}>暂无历史记录</Text> : past.map(renderRecordRow)}
          </View>
        </View>
      );
    } else {
      body = <View style={{ gap: 10 }}>{sorted.map(renderRecordRow)}</View>;
    }
  }

  const addLabel = isWeight ? '＋ 记录体重' : isDiet ? '＋ 添加猫粮' : '＋ 添加记录';

  return (
    <>
      <Sheet visible={visible && !editing && !editingWeight} onClose={onClose} title={module?.title ?? ''} tall>
        {body}
        <PrimaryButton
          label={addLabel}
          onPress={() => (isWeight ? setEditingWeight('new') : setEditing('new'))}
          style={{ marginTop: 14 }}
        />
        {module?.custom ? (
          <GhostButton label="删除此模块" onPress={() => setConfirmDelModule(true)} style={{ marginTop: 10 }} />
        ) : null}
      </Sheet>

      {/* 通用 / 类型感知记录表单 */}
      {module && !isWeight ? (
        <RecordForm
          visible={!!editing && visible}
          record={editing === 'new' ? null : editing}
          kind={kind}
          onClose={() => setEditing(null)}
          onSubmit={onSubmitRecord}
        />
      ) : null}

      {/* 体重记录表单 */}
      {isWeight ? (
        <WeightForm
          visible={!!editingWeight && visible}
          entry={editingWeight === 'new' ? null : editingWeight}
          defaultKg={profile?.weightLog[profile.weightLog.length - 1]?.kg ?? 4}
          onClose={() => setEditingWeight(null)}
          onSubmit={onSubmitWeight}
        />
      ) : null}

      <ConfirmSheet
        visible={!!confirmDel}
        onClose={() => setConfirmDel(null)}
        onConfirm={onDeleteRecord}
        loading={busy}
        title="删除记录"
        message={confirmDel ? `确定删除「${confirmDel.title}」吗？` : undefined}
      />

      <ConfirmSheet
        visible={!!confirmDelWeight}
        onClose={() => setConfirmDelWeight(null)}
        onConfirm={onDeleteWeight}
        loading={busy}
        title="删除体重记录"
        message={confirmDelWeight ? `确定删除 ${confirmDelWeight.date} 的 ${confirmDelWeight.kg}kg 吗？` : undefined}
      />

      <ConfirmSheet
        visible={confirmDelModule}
        onClose={() => setConfirmDelModule(false)}
        onConfirm={onDeleteModule}
        loading={busy}
        title="删除模块"
        message={module ? `删除「${module.title}」及其全部记录？此操作不可撤销。` : undefined}
      />
    </>
  );
}

/** 体重录入 / 编辑（结构与原 WeightSheet 一致，支持编辑已有条目）。 */
function WeightForm({
  visible,
  entry,
  defaultKg,
  onClose,
  onSubmit,
}: {
  visible: boolean;
  entry: WeightEntry | null;
  defaultKg: number;
  onClose: () => void;
  onSubmit: (entry: WeightEntry) => void;
}) {
  const [date, setDate] = useState(todayStr());
  const [kg, setKg] = useState(String(defaultKg));
  const [seededId, setSeededId] = useState<string | 'new' | null>(null);

  const targetId = entry?.date ?? 'new';
  if (visible && seededId !== targetId) {
    setDate(entry?.date ?? todayStr());
    setKg(String(entry?.kg ?? defaultKg));
    setSeededId(targetId);
  }
  if (!visible && seededId !== null) setSeededId(null);

  const num = parseFloat(kg);
  const valid = /^\d{4}-\d{2}-\d{2}$/.test(date.trim()) && !isNaN(num) && num > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title={entry ? '编辑体重' : '记录体重'}>
      <Field label="日期" value={date} onChangeText={setDate} placeholder="YYYY-MM-DD" />
      <Field label="体重 (kg)" value={kg} onChangeText={setKg} keyboardType="decimal-pad" placeholder="如 4.2" />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label={entry ? '保存' : '记录'}
          disabled={!valid}
          onPress={() => onSubmit({ date: date.trim(), kg: Math.round(num * 100) / 100 })}
        />
      </SheetActions>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  empty: { fontSize: 13, color: colors.ink3, textAlign: 'center', paddingVertical: 16 },
  recRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: colors.bg,
    borderRadius: radius.md,
    paddingVertical: 12,
    paddingHorizontal: 14,
  },
  recTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  recRowTitle: { fontSize: 14, fontWeight: '700', color: colors.ink },
  overdueTag: {
    fontSize: 10,
    fontWeight: '700',
    color: colors.danger,
    backgroundColor: colors.dangerSoft,
    borderRadius: 4,
    paddingHorizontal: 5,
    paddingVertical: 1,
  },
  recRowMeta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  recRowBtn: { paddingHorizontal: 4, paddingVertical: 2 },
  recRowBtnText: { fontSize: 12, fontWeight: '700', color: colors.brandDeep },
  groupLabel: { fontSize: 13, fontWeight: '800', color: colors.ink2 },
  groupEmpty: { fontSize: 12, color: colors.ink3, paddingVertical: 4 },
});
