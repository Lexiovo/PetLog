import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Card, Chip, SectionTitle, Skeleton } from '../components/ui';
import { ScreenBody, TitleHeader } from '../components/Screen';
import { Sheet } from '../components/Sheet';
import { ConfirmSheet } from '../components/ConfirmSheet';
import { PetForm } from '../components/PetForm';
import { LineChart, LinePoint } from '../components/LineChart';
import { Field, PrimaryButton, GhostButton, Segmented, SheetActions } from '../components/Form';
import { useToast } from '../components/Toast';
import { usePet } from '../context/PetContext';
import { useAsync } from '../hooks/useAsync';
import { api } from '../mock/api';
import { colors, radius, shadow } from '../theme';
import { HealthModule, HealthRecord, Pet, WeightEntry } from '../mock/types';

/** 今日 YYYY-MM-DD。 */
function today(): string {
  const d = new Date();
  const p = (n: number) => n.toString().padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

type Range = '3m' | '6m' | '12m';
const RANGE_MONTHS: Record<Range, number> = { '3m': 3, '6m': 6, '12m': 12 };
const RANGE_OPTS: { value: Range; label: string }[] = [
  { value: '3m', label: '近3月' },
  { value: '6m', label: '近6月' },
  { value: '12m', label: '近一年' },
];

/** 自定义模块可选图标。 */
const MODULE_EMOJIS = ['📁', '🧴', '🛁', '💊', '🦷', '🐾', '📏', '🎓', '✂️', '🩹'];

/** 按选中区间过滤体重历史，并映射为折线图数据点（相对最新记录回溯 N 个月）。 */
function toLinePoints(log: WeightEntry[], range: Range): LinePoint[] {
  if (log.length === 0) return [];
  const sorted = log.slice().sort((a, b) => a.date.localeCompare(b.date));
  const latest = new Date(sorted[sorted.length - 1].date);
  const cutoff = new Date(latest);
  cutoff.setMonth(cutoff.getMonth() - RANGE_MONTHS[range]);
  const p = (n: number) => n.toString().padStart(2, '0');
  const cutoffStr = `${cutoff.getFullYear()}-${p(cutoff.getMonth() + 1)}-${p(cutoff.getDate())}`;
  const inRange = sorted.filter((e) => e.date >= cutoffStr);
  const pts = inRange.length >= 2 ? inRange : sorted.slice(-2); // 至少给两点才成线
  return pts.map((e) => ({ label: `${parseInt(e.date.slice(5, 7), 10)}月`, value: e.kg }));
}

export function RecordScreen() {
  const { currentPet, currentPetId, dataVersion, refresh } = usePet();
  const toast = useToast();
  const health = useAsync(() => api.getHealthProfile(currentPetId!), [currentPetId, dataVersion]);

  const [editPet, setEditPet] = useState(false);
  const [savingPet, setSavingPet] = useState(false);
  const [activeModule, setActiveModule] = useState<HealthModule | null>(null);
  const [weightOpen, setWeightOpen] = useState(false);
  const [range, setRange] = useState<Range>('12m');
  const [newModuleOpen, setNewModuleOpen] = useState(false);

  const sexLabel = currentPet?.sex === 'male' ? '♂' : '♀';
  const records = health.data?.records ?? [];
  const weightLog = health.data?.weightLog ?? [];
  const points = toLinePoints(weightLog, range);
  const latestKg = weightLog[weightLog.length - 1]?.kg;
  const deltaKg =
    points.length >= 2 ? Math.round((points[points.length - 1].value - points[0].value) * 100) / 100 : 0;

  async function onSavePet(draft: Omit<Pet, 'id'>) {
    if (!currentPetId) return;
    setSavingPet(true);
    await api.updatePet(currentPetId, draft);
    setSavingPet(false);
    setEditPet(false);
    refresh();
    toast('资料已保存', 'check');
  }

  function onModulePress(m: HealthModule) {
    if (m.id === 'export') {
      toast('健康档案已导出（PDF）', 'share');
      return;
    }
    setActiveModule(m);
  }

  return (
    <>
      <TitleHeader
        title="健康档案"
        sub={`${currentPet?.name ?? ''}的一生数据资产`}
        action="⬆️"
        onAction={() => toast('健康档案已导出（PDF）', 'share')}
      />
      <ScreenBody>
        <TouchableOpacity activeOpacity={0.8} onPress={() => setEditPet(true)}>
          <Card style={styles.profileCard}>
            <View style={styles.ava}>
              <Text style={styles.avaText}>{currentPet?.avatar ?? '🐾'}</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.profileName}>{currentPet?.name ?? '—'}</Text>
              <View style={styles.chipRow}>
                {currentPet ? (
                  <>
                    <Chip label={currentPet.breed} />
                    <Chip label={`${sexLabel} ${currentPet.ageYears}岁`} />
                    <Chip label={`${currentPet.weightKg}kg`} />
                  </>
                ) : null}
              </View>
            </View>
            <Text style={styles.editHint}>编辑 ›</Text>
          </Card>
        </TouchableOpacity>

        <View style={styles.aiHint}>
          <Text style={styles.aiEm}>🤖</Text>
          <View style={{ flex: 1 }}>
            <View style={styles.aiTitleRow}>
              <Text style={styles.aiTitle}>AI 健康提示</Text>
              <View style={styles.prio}>
                <Text style={styles.prioText}>P0 6.4</Text>
              </View>
            </View>
            <Text style={styles.aiText}>{health.data?.aiHint ?? '正在分析健康数据…'}</Text>
          </View>
        </View>

        <SectionTitle title="体重趋势" more="记录体重" onMore={() => setWeightOpen(true)} />
        <Card>
          <Segmented value={range} options={RANGE_OPTS} onChange={setRange} />
          {health.loading && !health.data ? (
            <Skeleton height={150} style={{ marginTop: 12 }} />
          ) : points.length === 0 ? (
            <Text style={styles.empty}>还没有体重记录，点「记录体重」添加</Text>
          ) : (
            <View style={{ marginTop: 12 }}>
              <LineChart data={points} unit="kg" />
              <View style={styles.chartFoot}>
                <Text style={styles.chartFootText}>
                  最新 <Text style={styles.chartFootStrong}>{latestKg}kg</Text>
                </Text>
                <Text style={styles.chartFootText}>
                  区间变化{' '}
                  <Text style={[styles.chartFootStrong, { color: deltaKg > 0 ? colors.warn : colors.accent }]}>
                    {deltaKg > 0 ? '+' : ''}
                    {deltaKg}kg
                  </Text>
                </Text>
              </View>
            </View>
          )}
        </Card>

        <SectionTitle title="档案模块" more="自定义模块" onMore={() => setNewModuleOpen(true)} />
        <View style={styles.recGrid}>
          {(health.data?.modules ?? []).map((m) => (
            <TouchableOpacity
              key={m.id}
              style={styles.recCard}
              activeOpacity={0.75}
              onPress={() => onModulePress(m)}
            >
              <Text style={styles.recEm}>{m.emoji}</Text>
              <Text style={styles.recTitle}>{m.title}</Text>
              <Text style={styles.recDetail}>{m.detail}</Text>
            </TouchableOpacity>
          ))}
          <TouchableOpacity
            style={[styles.recCard, styles.recAdd]}
            activeOpacity={0.7}
            onPress={() => setNewModuleOpen(true)}
          >
            <Text style={styles.recAddEm}>＋</Text>
            <Text style={styles.recAddText}>自定义模块</Text>
          </TouchableOpacity>
        </View>
      </ScreenBody>

      {/* 编辑资料 */}
      <PetForm
        visible={editPet}
        onClose={() => setEditPet(false)}
        pet={currentPet}
        onSubmit={onSavePet}
        submitting={savingPet}
      />

      {/* 记录体重 */}
      <WeightSheet
        visible={weightOpen}
        onClose={() => setWeightOpen(false)}
        defaultKg={currentPet?.weightKg ?? 4}
        onSubmit={async (entry) => {
          if (!currentPetId) return;
          await api.addWeightEntry(currentPetId, entry);
          setWeightOpen(false);
          refresh();
          toast('体重已记录', 'weight');
        }}
      />

      {/* 模块记录 CRUD */}
      <ModuleSheet
        module={activeModule}
        petId={currentPetId}
        records={records.filter((r) => r.moduleId === activeModule?.id)}
        onClose={() => setActiveModule(null)}
        onChanged={refresh}
      />

      {/* 自定义模块 */}
      <NewModuleSheet
        visible={newModuleOpen}
        onClose={() => setNewModuleOpen(false)}
        onSubmit={async (input) => {
          if (!currentPetId) return;
          await api.addHealthModule(currentPetId, input);
          setNewModuleOpen(false);
          refresh();
          toast('已添加档案模块', 'check');
        }}
      />
    </>
  );
}

function NewModuleSheet({
  visible,
  onClose,
  onSubmit,
}: {
  visible: boolean;
  onClose: () => void;
  onSubmit: (input: { emoji: string; title: string }) => void;
}) {
  const [emoji, setEmoji] = useState(MODULE_EMOJIS[0]);
  const [title, setTitle] = useState('');
  const [seeded, setSeeded] = useState(false);

  if (visible && !seeded) {
    setEmoji(MODULE_EMOJIS[0]);
    setTitle('');
    setSeeded(true);
  }
  if (!visible && seeded) setSeeded(false);

  const valid = title.trim().length > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="自定义模块">
      <Text style={styles.pickLabel}>选择图标</Text>
      <View style={styles.emojiGrid}>
        {MODULE_EMOJIS.map((e) => (
          <TouchableOpacity
            key={e}
            style={[styles.emojiCell, e === emoji && styles.emojiCellOn]}
            activeOpacity={0.7}
            onPress={() => setEmoji(e)}
          >
            <Text style={styles.emojiCellText}>{e}</Text>
          </TouchableOpacity>
        ))}
      </View>
      <Field label="模块名称" value={title} onChangeText={setTitle} placeholder="如 洗护记录 / 训练打卡" autoFocus />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label="添加"
          disabled={!valid}
          onPress={() => onSubmit({ emoji, title: title.trim() })}
        />
      </SheetActions>
    </Sheet>
  );
}

function WeightSheet({
  visible,
  onClose,
  defaultKg,
  onSubmit,
}: {
  visible: boolean;
  onClose: () => void;
  defaultKg: number;
  onSubmit: (entry: WeightEntry) => void;
}) {
  const [date, setDate] = useState(today());
  const [kg, setKg] = useState(String(defaultKg));
  const [seeded, setSeeded] = useState(false);

  if (visible && !seeded) {
    setDate(today());
    setKg(String(defaultKg));
    setSeeded(true);
  }
  if (!visible && seeded) setSeeded(false);

  const num = parseFloat(kg);
  const valid = date.trim().length >= 8 && !isNaN(num) && num > 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="记录体重">
      <Field label="日期" value={date} onChangeText={setDate} placeholder="YYYY-MM-DD" />
      <Field label="体重 (kg)" value={kg} onChangeText={setKg} keyboardType="decimal-pad" placeholder="如 4.2" />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label="记录"
          disabled={!valid}
          onPress={() => onSubmit({ date: date.trim(), kg: Math.round(num * 100) / 100 })}
        />
      </SheetActions>
    </Sheet>
  );
}

function ModuleSheet({
  module,
  petId,
  records,
  onClose,
  onChanged,
}: {
  module: HealthModule | null;
  petId: string | null;
  records: HealthRecord[];
  onClose: () => void;
  onChanged: () => void;
}) {
  const toast = useToast();
  const [editing, setEditing] = useState<HealthRecord | 'new' | null>(null);
  const [confirmDel, setConfirmDel] = useState<HealthRecord | null>(null);
  const [confirmDelModule, setConfirmDelModule] = useState(false);
  const [busy, setBusy] = useState(false);

  const visible = module !== null;
  const isDiet = module?.id === 'diet';

  async function onDelete() {
    if (!petId || !confirmDel) return;
    setBusy(true);
    await api.deleteHealthRecord(petId, confirmDel.id);
    setBusy(false);
    setConfirmDel(null);
    onChanged();
    toast('记录已删除', 'trash');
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

  const sorted = records.slice().sort((a, b) => b.date.localeCompare(a.date));

  function renderRow(r: HealthRecord) {
    return (
      <View key={r.id} style={styles.recRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.recRowTitle}>{r.title}</Text>
          <Text style={styles.recRowMeta}>
            {r.date}
            {r.note ? ` · ${r.note}` : ''}
          </Text>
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

  const current = sorted.filter((r) => r.foodStatus === 'current');
  const past = sorted.filter((r) => r.foodStatus !== 'current');

  return (
    <>
      <Sheet visible={visible && !editing} onClose={onClose} title={module?.title ?? ''} tall>
        {records.length === 0 ? (
          <Text style={styles.empty}>
            {isDiet ? '还没有猫粮记录，点下方按钮添加' : '还没有记录，点下方按钮添加'}
          </Text>
        ) : isDiet ? (
          <View style={{ gap: 14 }}>
            <View style={{ gap: 10 }}>
              <Text style={styles.groupLabel}>🍚 正在吃</Text>
              {current.length === 0 ? (
                <Text style={styles.groupEmpty}>暂无在喂的猫粮</Text>
              ) : (
                current.map(renderRow)
              )}
            </View>
            <View style={{ gap: 10 }}>
              <Text style={styles.groupLabel}>📦 吃过的</Text>
              {past.length === 0 ? (
                <Text style={styles.groupEmpty}>暂无历史记录</Text>
              ) : (
                past.map(renderRow)
              )}
            </View>
          </View>
        ) : (
          <View style={{ gap: 10 }}>{sorted.map(renderRow)}</View>
        )}
        <PrimaryButton
          label={isDiet ? '＋ 添加猫粮' : '＋ 添加记录'}
          onPress={() => setEditing('new')}
          style={{ marginTop: 14 }}
        />
        {module?.custom ? (
          <GhostButton
            label="删除此模块"
            onPress={() => setConfirmDelModule(true)}
            style={{ marginTop: 10 }}
          />
        ) : null}
      </Sheet>

      {/* 新增 / 编辑记录 */}
      <RecordForm
        visible={!!editing && visible}
        record={editing === 'new' ? null : editing}
        isDiet={isDiet}
        onClose={() => setEditing(null)}
        onSubmit={async (data) => {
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
        }}
      />

      <ConfirmSheet
        visible={!!confirmDel}
        onClose={() => setConfirmDel(null)}
        onConfirm={onDelete}
        loading={busy}
        title="删除记录"
        message={confirmDel ? `确定删除「${confirmDel.title}」吗？` : undefined}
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

const FOOD_STATUS_OPTS: { value: 'current' | 'past'; label: string }[] = [
  { value: 'current', label: '正在吃' },
  { value: 'past', label: '吃过' },
];

function RecordForm({
  visible,
  record,
  isDiet = false,
  onClose,
  onSubmit,
}: {
  visible: boolean;
  record: HealthRecord | null;
  isDiet?: boolean;
  onClose: () => void;
  onSubmit: (data: {
    title: string;
    date: string;
    note?: string;
    foodStatus?: 'current' | 'past';
  }) => void;
}) {
  const [title, setTitle] = useState('');
  const [date, setDate] = useState(today());
  const [note, setNote] = useState('');
  const [foodStatus, setFoodStatus] = useState<'current' | 'past'>('current');
  const [seededId, setSeededId] = useState<string | 'new' | null>(null);

  const targetId = record?.id ?? 'new';
  if (visible && seededId !== targetId) {
    setTitle(record?.title ?? '');
    setDate(record?.date ?? today());
    setNote(record?.note ?? '');
    setFoodStatus(record?.foodStatus ?? 'current');
    setSeededId(targetId);
  }
  if (!visible && seededId !== null) setSeededId(null);

  const valid = title.trim().length > 0 && date.trim().length >= 8;
  const editTitle = isDiet ? (record ? '编辑猫粮' : '添加猫粮') : record ? '编辑记录' : '添加记录';

  return (
    <Sheet visible={visible} onClose={onClose} title={editTitle}>
      {isDiet ? (
        <View style={{ marginBottom: 12 }}>
          <Text style={styles.pickLabel}>状态</Text>
          <Segmented value={foodStatus} options={FOOD_STATUS_OPTS} onChange={setFoodStatus} />
        </View>
      ) : null}
      <Field
        label={isDiet ? '猫粮名称' : '标题'}
        value={title}
        onChangeText={setTitle}
        placeholder={isDiet ? '如 皇家 幼猫粮 K36' : '如 猫三联加强'}
        autoFocus
      />
      <Field label={isDiet ? '开始日期' : '日期'} value={date} onChangeText={setDate} placeholder="YYYY-MM-DD" />
      <Field
        label={isDiet ? '喂食量 / 备注' : '备注'}
        value={note}
        onChangeText={setNote}
        placeholder={isDiet ? '如 40g/餐 · 一天两餐' : '可选'}
        multiline
      />
      <SheetActions>
        <GhostButton label="取消" onPress={onClose} />
        <PrimaryButton
          label={record ? '保存' : '添加'}
          disabled={!valid}
          onPress={() =>
            onSubmit({
              title: title.trim(),
              date: date.trim(),
              note: note.trim() || undefined,
              ...(isDiet ? { foodStatus } : {}),
            })
          }
        />
      </SheetActions>
    </Sheet>
  );
}

const styles = StyleSheet.create({
  profileCard: { flexDirection: 'row', gap: 14, alignItems: 'center', backgroundColor: '#FFF7F2' },
  ava: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: '#FFE3D2',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 3,
    borderColor: '#fff',
    ...shadow,
  },
  avaText: { fontSize: 30 },
  profileName: { fontSize: 17, fontWeight: '800', color: colors.ink },
  chipRow: { flexDirection: 'row', gap: 8, marginTop: 6 },
  editHint: { fontSize: 12, color: colors.brandDeep, fontWeight: '600' },

  aiHint: {
    flexDirection: 'row',
    gap: 10,
    alignItems: 'flex-start',
    backgroundColor: colors.indigoSoft,
    borderWidth: 1,
    borderColor: colors.indigoBorder,
    borderRadius: radius.md,
    padding: 12,
    marginBottom: 14,
  },
  aiEm: { fontSize: 20 },
  aiTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  aiTitle: { fontSize: 13, fontWeight: '700', color: '#4A55C9' },
  prio: { backgroundColor: colors.brandSoft, borderRadius: 6, paddingHorizontal: 7, paddingVertical: 2 },
  prioText: { fontSize: 10, fontWeight: '700', color: colors.brandDeep },
  aiText: { fontSize: 12, color: colors.ink2, marginTop: 3 },

  chartFoot: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 10 },
  chartFootText: { fontSize: 12, color: colors.ink3 },
  chartFootStrong: { fontWeight: '800', color: colors.ink },

  recGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12 },
  recCard: {
    width: '47%',
    flexGrow: 1,
    backgroundColor: colors.card,
    borderRadius: radius.md,
    padding: 14,
    ...shadow,
  },
  recEm: { fontSize: 22 },
  recTitle: { fontSize: 13, fontWeight: '700', color: colors.ink, marginTop: 6 },
  recDetail: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  recAdd: {
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'transparent',
    borderWidth: 1.5,
    borderColor: colors.line,
    borderStyle: 'dashed',
    shadowOpacity: 0,
    elevation: 0,
  },
  recAddEm: { fontSize: 22, color: colors.brandDeep, fontWeight: '700' },
  recAddText: { fontSize: 13, fontWeight: '700', color: colors.brandDeep, marginTop: 4 },

  pickLabel: { fontSize: 13, fontWeight: '700', color: colors.ink2, marginBottom: 8 },
  emojiGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginBottom: 16 },
  emojiCell: {
    width: 46,
    height: 46,
    borderRadius: radius.md,
    backgroundColor: colors.bg,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: 'transparent',
  },
  emojiCellOn: { borderColor: colors.brandDeep, backgroundColor: colors.brandSoft },
  emojiCellText: { fontSize: 24 },

  groupLabel: { fontSize: 13, fontWeight: '800', color: colors.ink2 },
  groupEmpty: { fontSize: 12, color: colors.ink3, paddingVertical: 4 },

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
  recRowTitle: { fontSize: 14, fontWeight: '700', color: colors.ink },
  recRowMeta: { fontSize: 11, color: colors.ink3, marginTop: 2 },
  recRowBtn: { paddingHorizontal: 4, paddingVertical: 2 },
  recRowBtnText: { fontSize: 12, fontWeight: '700', color: colors.brandDeep },
});
